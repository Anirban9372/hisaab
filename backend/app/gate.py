from dataclasses import dataclass


@dataclass
class GateResult:
    ok: bool
    computed: int   # items + taxes, in paise
    printed: int    # the receipt's printed total, in paise
    diff: int       # printed - computed


def check_total(item_paise, tax_paise, printed_total_paise, tolerance_paise=0) -> GateResult:
    """Items + taxes must equal the printed total (within tolerance for round-off)."""
    # Add up every line item and tax in integer paise so there is no float error.
    computed = sum(item_paise) + sum(tax_paise)
    diff = printed_total_paise - computed
    ok = abs(diff) <= tolerance_paise
    return GateResult(ok=ok, computed=computed, printed=printed_total_paise, diff=diff)
