from pricing import invoice
from ledger import save
from notify import receipt

def dispatch(order):
    cents = invoice(order)
    save(order["id"], cents)
    return receipt(cents)
