from app.gate import check_total

ITEMS = [32000, 38000, 24000, 20000, 18000]
TAXES = [6600, 6600]


def test_gate_passes_when_it_adds_up():
    r = check_total(ITEMS, TAXES, 145200)
    assert r.ok and r.computed == 145200 and r.diff == 0


def test_gate_fails_by_one_paisa():
    r = check_total(ITEMS, TAXES, 145201)
    assert not r.ok and r.diff == 1


def test_gate_tolerance_for_round_off():
    assert check_total(ITEMS, TAXES, 145250, tolerance_paise=100).ok
