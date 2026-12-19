import json
import threading
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app import main
from app.schemas import Claim


@pytest.fixture(autouse=True)
def reset_rate_limit():
    with main._RATE_LOCK:
        main._REQUEST_LOG.clear()
    yield
    with main._RATE_LOCK:
        main._REQUEST_LOG.clear()


def test_understand_rejects_too_many_images(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    files = [("images", (f"r{i}.jpg", b"jpeg-bytes", "image/jpeg")) for i in range(6)]
    resp = TestClient(main.app).post("/understand", files=files, data={"transcript": "test"})
    assert resp.status_code == 413


def test_understand_rejects_unsupported_content_type(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    files = [("images", ("notes.txt", b"hello", "text/plain"))]
    resp = TestClient(main.app).post("/understand", files=files, data={"transcript": "test"})
    assert resp.status_code == 415


def test_understand_rejects_oversized_image(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    oversized = b"\x00" * (main.MAX_IMAGE_BYTES + 1)
    files = [("images", ("huge.png", oversized, "image/png"))]
    resp = TestClient(main.app).post("/understand", files=files, data={"transcript": "test"})
    assert resp.status_code == 413


def test_understand_rate_limits_after_ten_requests(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    client = TestClient(main.app)
    for _ in range(10):
        resp = client.post(
            "/understand",
            files=[("images", ("r.jpg", b"ok", "image/jpeg"))],
            data={"transcript": "Claim dinner"},
        )
        assert resp.status_code == 200

    blocked = client.post(
        "/understand",
        files=[("images", ("r.jpg", b"ok", "image/jpeg"))],
        data={"transcript": "Claim dinner"},
    )
    assert blocked.status_code == 429


def test_cors_origins_env_parsing(monkeypatch):
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    assert main._cors_origins() == ["http://localhost:5173"]

    monkeypatch.setenv("CORS_ORIGINS", "https://a.example.com, https://b.example.com ")
    assert main._cors_origins() == ["https://a.example.com", "https://b.example.com"]


def test_save_claim_is_thread_safe(tmp_path):
    target = tmp_path / "claims.json"
    payload = main.ConfirmRequest(
        claim=Claim(
            reimbursable=Decimal("100.00"),
            excess=Decimal("0.00"),
            transfers=[],
            gate_failures=[],
        ),
        excess_handling="split",
    )

    threads = [
        threading.Thread(target=main._save_claim, args=(payload, target))
        for _ in range(12)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    saved = json.loads(target.read_text(encoding="utf-8"))
    assert len(saved) == 12
    assert len({entry["id"] for entry in saved}) == 12
