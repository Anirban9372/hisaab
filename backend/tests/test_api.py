import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app

FX = Path(__file__).parent.parent / "fixtures"


def test_health():
    assert TestClient(app).get("/health").json() == {"ok": True}


def test_preview_returns_money_as_strings():
    body = {
        "receipts": [json.loads((FX / "dinner.json").read_text()), json.loads((FX / "auto.json").read_text())],
        "people": ["me", "Sayan", "Rishan"],
        "payer": "me",
        "cap_per_head": "400",
    }
    data = TestClient(app).post("/claim/preview", json=body).json()
    assert data["reimbursable"] == "1380.00"
    assert data["transfers"][0]["amount"] == "84.00"
