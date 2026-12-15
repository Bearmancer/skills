_cache = {}


def get_rate(currency, table):
    if currency not in _cache:
        _cache[currency] = table[currency]
    return _cache[currency]
