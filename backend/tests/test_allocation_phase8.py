import random
from decimal import Decimal

import pytest
from app.allocation import allocate
from app.assignments import AssignmentResult, parse_assignments
from app.main import AllocationRequest, allocate_receipt
from app.schemas import Receipt


def make_receipt(amounts: list[int], taxes: list[int] | None = None) -> Receipt:
    taxes = taxes or []
    return Receipt(
        vendor="Synthetic",
        category="other",
        items=[{"name": f"item {i}", "amount": Decimal(amount) / 100} for i, amount in enumerate(amounts)],
        taxes=[Decimal(amount) / 100 for amount in taxes],
        printed_total=Decimal(sum(amounts + taxes)) / 100,
    )


def test_allocation_preserves_printed_total_and_excludes_person():
    receipt = make_receipt([101, 50], [17])
    rows = allocate(receipt, ["me", "Sayan", "Rishan"], {0: ["Sayan"], 1: ["me", "Rishan"]})
    assert rows[0] == {"person": "me", "pre_tax": 25, "tax": 3, "total": 28}
    assert rows[1]["pre_tax"] == 101
    assert sum(row["total"] for row in rows) == int(receipt.printed_total * 100)


def test_random_allocations_always_sum_exactly():
    rng = random.Random(8)
    for _ in range(100):
        people = [f"p{i}" for i in range(rng.randint(1, 6))]
        amounts = [rng.randint(1, 100_000) for _ in range(rng.randint(1, 8))]
        taxes = [rng.randint(0, 10_000) for _ in range(rng.randint(0, 3))]
        receipt = make_receipt(amounts, taxes)
        assignments = {
            index: rng.sample(people, rng.randint(1, len(people)))
            for index in range(len(amounts))
            if rng.choice([True, False])
        }
        rows = allocate(receipt, people, assignments)
        assert sum(row["total"] for row in rows) == int(receipt.printed_total * 100)


def test_allocation_rejects_unknown_names_and_indexes():
    receipt = make_receipt([100])
    with pytest.raises(ValueError, match="Invalid people"):
        allocate(receipt, ["me"], {0: ["Sayan"]})
    with pytest.raises(ValueError, match="out of range"):
        allocate(receipt, ["me"], {1: ["me"]})


class FakeModels:
    def generate_content(self, **kwargs):
        assert kwargs["config"].response_mime_type == "application/json"
        return type("Response", (), {"text": AssignmentResult(assignments=[{"item_index": 0, "people": ["Sayan"]}]).model_dump_json()})()


class FakeClient:
    models = FakeModels()


def test_parse_assignments_uses_structured_output_and_checks_names(monkeypatch):
    monkeypatch.delenv("DEMO_MODE", raising=False)
    receipt = make_receipt([100])
    assert parse_assignments(receipt, ["me", "Sayan"], "Sayan got item", FakeClient()) == {0: ["Sayan"]}


def test_allocate_endpoint_returns_registered_card():
    receipt = make_receipt([100], [10])
    response = allocate_receipt(
        AllocationRequest(receipt=receipt, people=["me", "Sayan"], assignments={0: ["me"]})
    )
    assert response["cards"][0]["component"] == "allocation_table"
    assert response["cards"][0]["props"]["rows"][1]["total"] == "0.00"
