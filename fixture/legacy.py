def legacy_total(items):
    return sum(row["cents"] * row["qty"] for row in items)

def old_fee(base):
    return 0 if base >= 5000 else 300
