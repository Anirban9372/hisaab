import json
from decimal import Decimal
from pathlib import Path

from app.pipeline import build_claim
from app.schemas import Receipt, Transfer

FX = Path(__file__).parent.parent / "fixtures"
PEOPLE = ["me", "Sayan", "Rishan"]


def load(name):
    return Receipt.model_validate(json.loads((FX / name).read_text()))


def test_dinner_and_auto_claim():
    claim = build_claim([load("dinner.json"), load("auto.json")], PEOPLE, "me", Decimal("400"))
    assert claim.reimbursable == Decimal("1380.00")
    assert claim.excess == Decimal("252.00")
    assert claim.transfers == [
        Transfer(from_person="Rishan", to_person="me", amount=Decimal("84.00")),
        Transfer(from_person="Sayan", to_person="me", amount=Decimal("84.00")),
    ]
    assert claim.gate_failures == []


def test_bad_receipt_is_flagged_not_crashed():
    bad = load("dinner.json")
    bad.printed_total = Decimal("1460.00")
    claim = build_claim([bad], PEOPLE, "me", Decimal("400"))
    assert len(claim.gate_failures) == 1
