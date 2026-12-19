from app.policy import meals_excess


def test_over_cap():
    assert meals_excess(145200, 3, 40000) == 25200


def test_under_or_at_cap():
    assert meals_excess(100000, 3, 40000) == 0
    assert meals_excess(120000, 3, 40000) == 0
