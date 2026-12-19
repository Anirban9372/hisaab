from decimal import Decimal

from .schemas import Claim


def _fmt(amount: Decimal) -> str:
    """Format Decimal money as a two-decimal string so JSON never uses floats."""
    return f"{amount.quantize(Decimal('0.01'))}"


def plan_cards(claim: Claim) -> list[dict]:
    """Turn a computed Claim into the ordered list of UI card specs."""
    cards: list[dict] = []

    # 1. One warning banner per arithmetic gate failure.
    for failure in claim.gate_failures:
        cards.append(
            {
                "component": "status_banner",
                "props": {"level": "warning", "text": failure},
            }
        )

    # 2. Ask the human how to handle excess only when meals exceed the cap.
    if claim.excess > 0:
        excess_str = _fmt(claim.excess)
        cards.append(
            {
                "component": "confirm_card",
                "props": {
                    "field": "meals_cap",
                    "message": f"Meals are Rs {excess_str} over the cap. Split the excess?",
                    "actions": ["split", "claim_all"],
                },
            }
        )

    # 3. Always show the claim summary.
    cards.append(
        {
            "component": "claim_summary",
            "props": {
                "reimbursable": _fmt(claim.reimbursable),
                "excess": _fmt(claim.excess),
            },
        }
    )

    # 4. Show the settlement list only if someone owes someone else.
    if claim.transfers:
        cards.append(
            {
                "component": "settlement_list",
                "props": {
                    "transfers": [
                        {
                            "from": t.from_person,
                            "to": t.to_person,
                            "amount": _fmt(t.amount),
                        }
                        for t in claim.transfers
                    ]
                },
            }
        )

    return cards
