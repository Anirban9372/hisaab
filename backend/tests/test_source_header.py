import logging

from fastapi.testclient import TestClient

from app import llm, main
from app.llm import UnderstandResult


def test_understand_header_demo_mode(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    with main._RATE_LOCK:
        main._REQUEST_LOG.clear()

    resp = TestClient(main.app).post(
        "/understand",
        files=[("images", ("r.jpg", b"img", "image/jpeg"))],
        data={"transcript": "Claim dinner"},
        headers={"Origin": "http://localhost:5173"},
    )
    assert resp.status_code == 200
    assert resp.headers.get("X-Hisaab-Source") == "demo"
    assert "X-Hisaab-Source" in resp.headers.get("access-control-expose-headers", "")
    assert set(resp.json().keys()) == {"receipts", "people", "payer"}


def test_understand_header_live_and_cache_and_fallback_log(monkeypatch, caplog):
    monkeypatch.setenv("DEMO_MODE", "0")
    with main._RATE_LOCK:
        main._REQUEST_LOG.clear()

    sample = llm.demo_result()

    monkeypatch.setattr(
        main,
        "extract_with_source",
        lambda imgs, tr: (sample, "live"),
    )
    resp_live = TestClient(main.app).post(
        "/understand",
        files=[("images", ("r.jpg", b"img", "image/jpeg"))],
        data={"transcript": "Claim dinner"},
    )
    assert resp_live.status_code == 200
    assert resp_live.headers.get("X-Hisaab-Source") == "live"

    monkeypatch.setattr(
        main,
        "extract_with_source",
        lambda imgs, tr: (sample, "cache"),
    )
    resp_cache = TestClient(main.app).post(
        "/understand",
        files=[("images", ("r.jpg", b"img", "image/jpeg"))],
        data={"transcript": "Claim dinner"},
    )
    assert resp_cache.status_code == 200
    assert resp_cache.headers.get("X-Hisaab-Source") == "cache"

    # Also verify llm.extract_with_source logs a single fallback line without secrets or image bytes.
    monkeypatch.setenv("GEMINI_API_KEY", "secret-test-key-123")
    monkeypatch.setenv("GEMINI_MODEL", "fake-model")
    with caplog.at_level(logging.WARNING, logger="app.llm"):
        class FailingClient:
            class models:
                @staticmethod
                def generate_content(**kwargs):
                    raise TimeoutError("timed out")

        res, source = llm.extract_with_source(
            [b"secret-image-bytes"],
            "Claim dinner",
            client=FailingClient(),
        )
        assert isinstance(res, UnderstandResult)
        assert source in {"cache", "demo"}

    fallback_lines = [r.message for r in caplog.records if "Falling back to" in r.message]
    assert len(fallback_lines) == 1
    assert "TimeoutError" in fallback_lines[0]
    assert "secret-test-key-123" not in caplog.text
    assert "secret-image-bytes" not in caplog.text
