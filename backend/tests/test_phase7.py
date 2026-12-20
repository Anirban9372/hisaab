from fastapi.testclient import TestClient

from app import main


def test_understand_allows_zero_images_in_demo_mode(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    with main._RATE_LOCK:
        main._REQUEST_LOG.clear()

    resp = TestClient(main.app).post(
        "/understand",
        data={"transcript": "Claim the fest dinner"},
    )
    assert resp.status_code == 200
    assert resp.headers.get("X-Hisaab-Source") == "demo"
    data = resp.json()
    assert [r["vendor"] for r in data["receipts"]] == ["Dinner", "Auto"]


def test_understand_requires_image_when_not_demo(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "0")
    with main._RATE_LOCK:
        main._REQUEST_LOG.clear()

    resp = TestClient(main.app).post(
        "/understand",
        data={"transcript": "Claim the fest dinner"},
    )
    assert resp.status_code == 400
