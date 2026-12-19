import random
from decimal import Decimal

import pytest

from app.money import from_paise, net_settlements, split_equal, to_paise


def test_to_paise():
    assert to_paise("100.00") == 10000
    assert to_paise("0.07") == 7
    assert to_paise(Decimal("252")) == 25200


def test_to_paise_rejects_sub_paisa():
    with pytest.raises(ValueError):
        to_paise("10.005")


def test_from_paise_has_two_places():
    assert str(from_paise(10000)) == "100.00"
    assert str(from_paise(7)) == "0.07"


def test_split_equal_basic():
    assert split_equal(10000, 3) == [3334, 3333, 3333]


def test_split_equal_always_preserves_total():
    for total in range(0, 200):
        for n in range(1, 8):
            shares = split_equal(total, n)
            assert sum(shares) == total
            assert max(shares) - min(shares) <= 1


def test_net_simple():
    t = net_settlements({"A": 10000, "B": -4000, "C": -6000})
    assert sorted(t) == [("B", "A", 4000), ("C", "A", 6000)]


def test_net_rejects_unbalanced():
    with pytest.raises(ValueError):
        net_settlements({"A": 100, "B": -50})


def test_net_random_zero_sum():
    rng = random.Random(7)
    for _ in range(300):
        n = rng.randint(2, 8)
        vals = [rng.randint(-5000, 5000) for _ in range(n - 1)]
        vals.append(-sum(vals))
        bal = {f"p{i}": v for i, v in enumerate(vals)}
        transfers = net_settlements(bal)
        assert len(transfers) <= n - 1
        after = dict(bal)
        for frm, to, amt in transfers:
            assert amt > 0
            after[frm] += amt
            after[to] -= amt
        assert all(v == 0 for v in after.values())
