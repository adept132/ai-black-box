from rules import fee

def quote(base):
    return base + fee(base)
