def load_rates(path):
    rates = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            code, value = line.split(",", 1)
            try:
                rates[code] = float(value)
            except ValueError:
                continue
    return rates
