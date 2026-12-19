from decimal import Decimal

from .gate import check_total
from .money import from_paise, net_settlements, split_equal, to_paise
from .policy import meals_excess
from .schemas import Claim, Receipt, Transfer


def build_claim(receipts: list[Receipt], people: list[str], payer: str, cap_per_head: Decimal) -> Claim:
    """Gate each receipt (flag failures, never crash), apply the meals cap, split the excess
    equally, and net it into transfers to the payer. Use paise internally. Sort transfers."""
    gate_failures: list[str] = []
    meals_paise = 0
    non_meals_paise = 0

    for receipt in receipts:
        # Convert all receipt amounts to integer paise before doing any arithmetic.
        item_paise = [to_paise(item.amount) for item in receipt.items]
        tax_paise = [to_paise(tax) for tax in receipt.taxes]
        printed_paise = to_paise(receipt.printed_total)

        gate = check_total(item_paise, tax_paise, printed_paise)
        if not gate.ok:
            gate_failures.append(
                f"{receipt.vendor}: printed Rs {from_paise(gate.printed)} does not match "
                f"computed Rs {from_paise(gate.computed)} (diff Rs {from_paise(gate.diff)})"
            )

        if receipt.category == "meals":
            meals_paise += printed_paise
        else:
            non_meals_paise += printed_paise

    cap_paise = to_paise(cap_per_head)
    excess_paise = meals_excess(meals_paise, len(people), cap_paise)
    reimbursable_paise = (meals_paise - excess_paise) + non_meals_paise

    # Split excess equally; everyone except the payer owes their share to the payer.
    balances = {person: 0 for person in people}
    if excess_paise > 0 and len(people) > 0:
        shares = split_equal(excess_paise, len(people))
        for person, share in zip(people, shares):
            if person != payer:
                balances[person] -= share
                balances[payer] += share

    raw_transfers = sorted(net_settlements(balances))
    transfers = [
        Transfer(from_person=frm, to_person=to, amount=from_paise(amt))
        for frm, to, amt in raw_transfers
    ]

    return Claim(
        reimbursable=from_paise(reimbursable_paise),
        excess=from_paise(excess_paise),
        transfers=transfers,
        gate_failures=gate_failures,
    )
