from app.rates import get_rate


def test_usd_rate_after_update():
    assert get_rate("USD", {"USD": 1.25}) == 1.25
