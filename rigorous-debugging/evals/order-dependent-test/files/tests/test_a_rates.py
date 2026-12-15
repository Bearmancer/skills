from app.rates import get_rate


def test_usd_rate():
    assert get_rate("USD", {"USD": 1.0}) == 1.0
