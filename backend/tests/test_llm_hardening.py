import json
import logging
from decimal import Decimal
from types import SimpleNamespace

from app import llm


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


def test_normalizes_amounts_people_category_and_payer(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("GEMINI_MODEL", "fake-model")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)

    raw_json = json.dumps(
        {
            "receipts": [
                {
                    "vendor": "Grand Hotel",
                    "category": "lodging",
                    "items": [
                        {"name": "Thali", "amount": "Rs 1,452.00"},
                        {"name": "Water", "amount": 20},
                    ],
                    "taxes": ["INR 66", 33.5],
                    "printed_total": 1452,
                }
            ],
            "people": [" sayan ", "Rishan", "Sayan"],
            "payer": "someone",
        }
    )

    fake = FakeClient([raw_json])
    result, source = llm.extract_with_source(
        [b"img-bytes"],
        "Sayan paid, split with Rishan",
        client=fake,
    )
    assert source == "live"
    assert result.receipts[0].category == "other"
    assert result.receipts[0].items[0].amount == Decimal("1452.00")
    assert result.receipts[0].items[1].amount == Decimal("20.00")
    assert result.receipts[0].taxes == [Decimal("66.00"), Decimal("33.50")]
    assert result.receipts[0].printed_total == Decimal("1452.00")
    assert result.people == ["me", "sayan", "Rishan"]
    assert result.payer == "sayan"


def test_empty_receipts_fails_and_falls_back_with_log(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("GEMINI_MODEL", "fake-model")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)

    empty_receipts = json.dumps({"receipts": [], "people": ["me"], "payer": "me"})
    fake = FakeClient([empty_receipts, empty_receipts])

    with caplog.at_level(logging.WARNING, logger="app.llm"):
        result, source = llm.extract_with_source([b"empty-img"], "Claim dinner", client=fake)

    assert fake.models.calls == 2
    assert source == "demo"
    assert [r.vendor for r in result.receipts] == ["Dinner", "Auto"]
    assert any("ValueError" in r.message for r in caplog.records)


def test_receipt_with_no_items_fails_and_falls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "0")
    monkeypatch.setenv("GEMINI_MODEL", "fake-model")
    monkeypatch.setattr(llm, "CACHE_DIR", tmp_path)

    no_items = json.dumps(
        {
            "receipts": [
                {
                    "vendor": "Empty Cafe",
                    "category": "meals",
                    "items": [],
                    "taxes": [],
                    "printed_total": "100.00",
                }
            ],
            "people": ["me"],
            "payer": "me",
        }
    )
    fake = FakeClient([no_items, no_items])
    result, source = llm.extract_with_source([b"no-items-img"], "Claim cafe", client=fake)
    assert fake.models.calls == 2
    assert source == "demo"
    assert [r.vendor for r in result.receipts] == ["Dinner", "Auto"]
