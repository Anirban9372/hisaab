import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import llm, main


class FakeModels:
    def __init__(self, outcomes):
        self._outcomes = list(outcomes)
        self.calls = 0

    def generate_content(self, **kwargs):
        outcome = self._outcomes[self.calls]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)


class FakeClient:
    def __init__(self, outcomes):
        self.models = FakeModels(outcomes)


SAMPLE_JSON = json.dumps(
    {
        "receipts": [
            {
                "vendor": "Test Cafe",
                "category": "meals",
                "items": [{"name": "Coffee", "amount": "120.00"}],
                "taxes": ["6.00"],
                "printed_total": "126.00",
            }
        ],
        "people": ["me", "Asha"],
        "payer": "me",
    }
)


def test_demo_mode_skips_client_and_returns_fixtures(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    fake = FakeClient([RuntimeError("should not be called")])
    result = llm.extract([b"img"], "Claim dinner", client=fake)
    assert fake.models.calls == 0
    assert [r.vendor for r in result.receipts] == ["Dinner", "Auto"]
    assert result.people == ["me", "Sayan", "Rishan"]
    assert result.payer == "me"


def test_retry_then_cache_write(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("GEMINI_MODEL", "fake-model")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)

    fake = FakeClient([TimeoutError("slow"), SAMPLE_JSON])
    result = llm.extract([b"receipt-bytes"],
                         "Split coffee with Asha", client=fake)
    assert fake.models.calls == 2
    assert result.receipts[0].vendor == "Test Cafe"
    assert str(result.receipts[0].printed_total) == "126.00"
    assert len(list(tmp_path.glob("*.json"))) == 1


def test_cache_hit_when_model_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("GEMINI_MODEL", "fake-model")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)

    # First call populates disk cache.
    ok_client = FakeClient([SAMPLE_JSON])
    first = llm.extract(
        [b"same-img"], "Split coffee with Asha", client=ok_client)
    assert first.receipts[0].vendor == "Test Cafe"

    # Second call fails both attempts and serves from cache.
    failing_client = FakeClient(
        [RuntimeError("down"), RuntimeError("still down")])
    second = llm.extract(
        [b"same-img"], "Split coffee with Asha", client=failing_client)
    assert failing_client.models.calls == 2
    assert second.receipts[0].vendor == "Test Cafe"
    assert second.people == ["me", "Asha"]


def test_invalid_json_falls_back_to_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("GEMINI_MODEL", "fake-model")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)

    fake = FakeClient(["not json", "{bad json"])
    result = llm.extract([b"other-img"], "Claim dinner", client=fake)
    assert fake.models.calls == 2
    assert [r.vendor for r in result.receipts] == ["Dinner", "Auto"]


def test_understand_endpoint_demo_mode(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    client = TestClient(main.app)

    meta = client.get("/meta")
    assert meta.status_code == 200
    assert meta.json() == {"ok": True, "demo": True}

    resp = client.post(
        "/understand",
        files=[("images", ("receipt.jpg", b"fake-jpeg", "image/jpeg"))],
        data={"transcript": "Claim the fest dinner"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert [r["vendor"] for r in data["receipts"]] == ["Dinner", "Auto"]
    assert data["receipts"][0]["printed_total"] == "1452.00"
    assert data["people"] == ["me", "Sayan", "Rishan"]
    assert data["payer"] == "me"
