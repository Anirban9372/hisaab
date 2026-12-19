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
                "vendor": "Cached Cafe",
                "category": "meals",
                "items": [{"name": "Tea", "amount": "50.00"}],
                "taxes": ["2.50"],
                "printed_total": "52.50",
            }
        ],
        "people": ["me", "Sayan"],
        "payer": "me",
    }
)


def test_cache_first_skips_client(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("CACHE_FIRST", "0")
    monkeypatch.setenv("GEMINI_MODEL", "fake-model")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)

    # Populate cache first.
    first_client = FakeClient([SAMPLE_JSON])
    first = llm.extract([b"cached-img"], "Split tea with Sayan", client=first_client)
    assert first_client.models.calls == 1
    assert first.receipts[0].vendor == "Cached Cafe"

    # With CACHE_FIRST=1, cache is served immediately with zero model calls.
    monkeypatch.setenv("CACHE_FIRST", "1")
    second_client = FakeClient([RuntimeError("must not call Gemini")])
    second = llm.extract([b"cached-img"], "Split tea with Sayan", client=second_client)
    assert second_client.models.calls == 0
    assert second.receipts[0].vendor == "Cached Cafe"
    assert str(second.receipts[0].printed_total) == "52.50"


def test_demo_scenario_bad_flags_gate_banner_first(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    monkeypatch.setenv("DEMO_SCENARIO", "bad")
    client = TestClient(main.app)

    understood = client.post(
        "/understand",
        files=[("images", ("dinner.jpg", b"fake-jpeg", "image/jpeg"))],
        data={"transcript": "Claim the fest dinner"},
    )
    assert understood.status_code == 200
    data = understood.json()
    assert data["receipts"][0]["vendor"] == "Dinner"
    assert data["receipts"][0]["printed_total"] == "1460.00"
    assert data["receipts"][1]["vendor"] == "Auto"

    ui_resp = client.post(
        "/claim/ui",
        json={
            "receipts": data["receipts"],
            "people": data["people"],
            "payer": data["payer"],
            "cap_per_head": "400",
        },
    )
    assert ui_resp.status_code == 200
    ui_data = ui_resp.json()
    assert ui_data["cards"][0]["component"] == "status_banner"
    assert ui_data["cards"][0]["props"]["level"] == "warning"
    assert "Dinner" in ui_data["cards"][0]["props"]["text"]
