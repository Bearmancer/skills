from app.rates import load_rates


def convert(amount, currency, rates):
    return amount * rates.get(currency, 1.0)


def invoice_total(items, rates_path, base="USD"):
    rates = load_rates(rates_path)
    total = 0.0
    for amount, currency in items:
        total += amount if currency == base else convert(amount, currency, rates)
    return round(total, 2)
