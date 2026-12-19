from decimal import Decimal

from .schemas import Claim, Receipt


def build_claim(receipts: list[Receipt], people: list[str], payer: str, cap_per_head: Decimal) -> Claim:
    """Gate each receipt (flag failures, never crash), apply the meals cap, split the excess
    equally, and net it into transfers to the payer. Use paise internally. Sort transfers."""
    raise NotImplementedError
