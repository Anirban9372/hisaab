import json
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from app import main
from app.pipeline import build_claim
from app.schemas import Receipt
from app.ui_planner import plan_cards

FX = Path(__file__).parent.parent / "fixtures"
PEOPLE = ["me", "Sayan", "Rishan"]


def load(name: str) -> Receipt:
    return Receipt.model_validate(json.loads((FX / name).read_text(encoding="utf-8")))


def test_plan_cards_normal_dinner_and_auto():
    claim = build_claim([load("dinner.json"), load("auto.json")], PEOPLE, "me", Decimal("400"))
    cards = plan_cards(claim)
    assert [c["component"] for c in cards] == [
        "confirm_card",
        "claim_summary",
        "settlement_list",
    ]
    assert cards[0]["props"]["field"] == "meals_cap"
    assert "252.00" in cards[0]["props"]["message"]
    assert cards[1]["props"] == {"reimbursable": "1380.00", "excess": "252.00"}
    assert cards[2]["props"]["transfers"] == [
        {"from": "Rishan", "to": "me", "amount": "84.00"},
        {"from": "Sayan", "to": "me", "amount": "84.00"},
    ]


def test_plan_cards_bad_receipt_puts_banner_first():
    bad = load("dinner.json")
    bad.printed_total = Decimal("1460.00")
    claim = build_claim([bad], PEOPLE, "me", Decimal("400"))
    cards = plan_cards(claim)
    assert cards[0]["component"] == "status_banner"
    assert cards[0]["props"]["level"] == "warning"
    assert "Dinner" in cards[0]["props"]["text"]


def test_plan_cards_zero_excess_has_no_confirm_card():
    claim = build_claim([load("auto.json")], PEOPLE, "me", Decimal("400"))
    cards = plan_cards(claim)
    assert [c["component"] for c in cards] == ["claim_summary"]
    assert cards[0]["props"] == {"reimbursable": "180.00", "excess": "0.00"}


def test_claim_ui_endpoint():
    body = {
        "receipts": [
            json.loads((FX / "dinner.json").read_text(encoding="utf-8")),
            json.loads((FX / "auto.json").read_text(encoding="utf-8")),
        ],
        "people": PEOPLE,
        "payer": "me",
        "cap_per_head": "400",
    }
    resp = TestClient(main.app).post("/claim/ui", json=body)
    assert resp.status_code == 200
    data = resp.json()
    assert data["claim"]["reimbursable"] == "1380.00"
    assert [c["component"] for c in data["cards"]] == [
        "confirm_card",
        "claim_summary",
        "settlement_list",
    ]


def test_claim_confirm_saves_to_temp_path(tmp_path, monkeypatch):
    target = tmp_path / "data" / "claims.json"
    monkeypatch.setattr(main, "CLAIMS_PATH", target)

    claim = build_claim([load("dinner.json"), load("auto.json")], PEOPLE, "me", Decimal("400"))
    resp = TestClient(main.app).post(
        "/claim/confirm",
        json={"claim": claim.model_dump(mode="json"), "excess_handling": "split"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["saved"] is True
    assert isinstance(data["id"], str) and len(data["id"]) > 0

    saved = json.loads(target.read_text(encoding="utf-8"))
    assert len(saved) == 1
    assert saved[0]["id"] == data["id"]
    assert saved[0]["excess_handling"] == "split"
    assert saved[0]["claim"]["reimbursable"] == "1380.00"
