from rules import fee, discount

def subtotal(order):
    return sum(row["cents"] * row["qty"] for row in order["items"])

def invoice(order):
    base = subtotal(order)
    return base - discount(base) + fee(base)
