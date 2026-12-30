# Free shipping from 5000 cents inclusive. Discount 10% from 8000.
def fee(base):
    return 0 if base > 5000 else 300

def discount(base):
    return base // 10 if base >= 8000 else 0
