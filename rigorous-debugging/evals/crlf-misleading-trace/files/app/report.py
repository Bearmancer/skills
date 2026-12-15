from app.parser import load_orders


def total_qty(orders):
    return sum(o.qty for o in orders)


def summarise(path):
    orders = load_orders(path)
    return {"lines": len(orders), "units": total_qty(orders)}
