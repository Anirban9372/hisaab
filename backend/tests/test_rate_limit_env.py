from fastapi.testclient import TestClient

from app import main


def test_rate_limit_per_min_env_override(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.setenv("RATE_LIMIT_PER_MIN", "2")
    with main._RATE_LOCK:
        main._REQUEST_LOG.clear()

    client = TestClient(main.app)
    for _ in range(2):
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

    with main._RATE_LOCK:
        main._REQUEST_LOG.clear()
