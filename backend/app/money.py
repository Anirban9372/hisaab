from decimal import Decimal


def to_paise(amount) -> int:
    """'100.00' or Decimal -> 10000. Raise ValueError if more than 2 decimal places."""
    # Convert via string so floats never sneak binary rounding noise into Decimal.
    scaled = Decimal(str(amount)) * 100
    if scaled != int(scaled):
        raise ValueError(f"Amount has more than 2 decimal places: {amount}")
    return int(scaled)


def from_paise(p: int) -> Decimal:
    """10000 -> Decimal('100.00'), always exactly two decimal places."""
    return (Decimal(p) / Decimal(100)).quantize(Decimal("0.01"))


def split_equal(total: int, n: int) -> list[int]:
    """Split whole paise among n people. Shares differ by at most 1 and sum to total."""
    if n <= 0:
        raise ValueError("Number of people must be positive")
    # Give every person the base quotient, then hand the leftover paise one each
    # to the first `extra` people (largest-remainder method for equal splits).
    base, extra = divmod(total, n)
    return [base + (1 if i < extra else 0) for i in range(n)]


def net_settlements(balances: dict[str, int]) -> list[tuple[str, str, int]]:
    """balances: +ve means is owed, -ve means owes. Return (from, to, paise) transfers,
    at most n-1 of them. Raise ValueError if balances do not sum to zero."""
    if sum(balances.values()) != 0:
        raise ValueError("Balances must sum to zero")

    # Separate debtors (negative balance) and creditors (positive balance).
    debtors = [[person, -amt] for person, amt in balances.items() if amt < 0]
    creditors = [[person, amt] for person, amt in balances.items() if amt > 0]
    transfers: list[tuple[str, str, int]] = []

    while debtors and creditors:
        # Greedily match the biggest debtor with the biggest creditor to clear
        # at least one person per transfer (guarantees at most n-1 transfers).
        debtors.sort(key=lambda x: x[1], reverse=True)
        creditors.sort(key=lambda x: x[1], reverse=True)

        debtor, owed = debtors[0]
        creditor, due = creditors[0]
        pay = min(owed, due)
        transfers.append((debtor, creditor, pay))

        debtors[0][1] -= pay
        creditors[0][1] -= pay
        if debtors[0][1] == 0:
            debtors.pop(0)
        if creditors[0][1] == 0:
            creditors.pop(0)

    return transfers
