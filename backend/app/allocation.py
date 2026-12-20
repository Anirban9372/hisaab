"""Allocate receipt items to people using integer paise."""

from decimal import Decimal

from .schemas import Receipt


def _paise(amount: Decimal) -> int:
    """Convert a two-decimal amount to paise without float arithmetic."""
    return int(amount * 100)


def format_paise(paise: int) -> str:
    """Format integer paise as a JSON-safe money string."""
    return f"{paise // 100}.{paise % 100:02d}"


def _split(amount: int, names: list[str]) -> dict[str, int]:
    """Give remainder paise to earlier people in the requested order."""
    if not names:
        raise ValueError("At least one person must share each item")
    base, extra = divmod(amount, len(names))
    return {name: base + (index < extra) for index, name in enumerate(names)}


def allocate(
    receipt: Receipt,
    people: list[str],
    assignments: dict[int, list[str]],
) -> list[dict[str, str | int]]:
    """Return per-person pre-tax, tax, and total amounts as integer paise."""
    if not people or len(set(people)) != len(people):
        raise ValueError("People must be a non-empty list of unique names")
    known = set(people)
    for item_index, names in assignments.items():
        if item_index < 0 or item_index >= len(receipt.items):
            raise ValueError(f"Item index {item_index} is out of range")
        if not names or len(set(names)) != len(names) or not set(names) <= known:
            raise ValueError(f"Invalid people assignment for item {item_index}")

    pre_tax = {person: 0 for person in people}
    for index, item in enumerate(receipt.items):
        # Unmentioned items are shared by everyone in people order.
        names = assignments.get(index, people)
        for person, share in _split(_paise(item.amount), names).items():
            pre_tax[person] += share

    tax_total = sum(_paise(tax) for tax in receipt.taxes)
    pre_tax_total = sum(pre_tax.values())
    if pre_tax_total == 0:
        tax_shares = {person: 0 for person in people}
    else:
        # Proportional floor shares are followed by largest remainders.
        floors = {
            person: tax_total * pre_tax[person] // pre_tax_total
            for person in people
        }
        remainder = tax_total - sum(floors.values())
        order = sorted(
            people,
            key=lambda person: (-(tax_total * pre_tax[person] % pre_tax_total), people.index(person)),
        )
        tax_shares = floors
        for person in order[:remainder]:
            tax_shares[person] += 1

    rows = []
    for person in people:
        before_tax = pre_tax[person]
        tax = tax_shares[person]
        rows.append(
            {
                "person": person,
                "pre_tax": before_tax,
                "tax": tax,
                "total": before_tax + tax,
            }
        )

    # A valid receipt's item and tax amounts add to its printed total.
    if pre_tax_total + tax_total != _paise(receipt.printed_total):
        raise ValueError("Receipt items and taxes do not match the printed total")
    return rows
