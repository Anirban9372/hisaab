from decimal import Decimal  # noqa: F401  (you will need it)


def to_paise(amount) -> int:
    """'100.00' or Decimal -> 10000. Raise ValueError if more than 2 decimal places."""
    raise NotImplementedError


def from_paise(p: int) -> Decimal:
    """10000 -> Decimal('100.00'), always exactly two decimal places."""
    raise NotImplementedError


def split_equal(total: int, n: int) -> list[int]:
    """Split whole paise among n people. Shares differ by at most 1 and sum to total."""
    raise NotImplementedError


def net_settlements(balances: dict[str, int]) -> list[tuple[str, str, int]]:
    """balances: +ve means is owed, -ve means owes. Return (from, to, paise) transfers,
    at most n-1 of them. Raise ValueError if balances do not sum to zero."""
    raise NotImplementedError
