import re
from collections import namedtuple

Order = namedtuple("Order", "sku qty")

LINE = re.compile(r"^([A-Z0-9-]+),(\d+)$")


def parse_line(line):
    m = LINE.match(line)
    if not m:
        return None
    return Order(m.group(1), int(m.group(2)))


def load_orders(path):
    with open(path, newline="") as f:
        return [parse_line(line) for line in f.read().split("\n") if line]
