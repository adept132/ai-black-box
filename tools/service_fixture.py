"""Generate ParcelTown, a deterministic local shipment service. No network or real data."""

import json
from itertools import product

REGIONS = "alder birch cedar dune elm fir grove hill isle jade kelp lake maple north oak pine quartz ridge spruce vale".split()
# Each mutation is independently selectable. The agent sees only the chosen workspace.
# region, module, symbol, defective expression, reference expression
FAULTS = [
    ("alder", "tariff", "fee", "base + weight", "base + 2 * weight"),
    ("birch", "stock", "available", "stock > count", "stock >= count"),
    ("cedar", "tariff", "fee", "weight", "base + weight"),
    (
        "dune",
        "tariff",
        "rebate",
        "amount // 10 if amount > 500 else 0",
        "amount // 10 if amount >= 500 else 0",
    ),
    ("elm", "store", "key", "account", "account * 1000 + zone"),
    ("fir", "tariff", "legacy", "base + weight", "fee(base, weight)"),
    ("grove", "stock", "capacity", "stock-count", "max(stock-count, 0)"),
    ("hill", "stock", "available", "stock >= count", "stock > count"),
    ("isle", "tariff", "fee", "base * weight", "base + weight"),
    ("jade", "tariff", "surcharge", "0", "max(0, weight-10)*3"),
    ("kelp", "tariff", "fee", "base - weight", "base + weight"),
    ("kelp", "stock", "capacity", "stock + count", "max(stock-count,0)"),
    ("lake", "tariff", "rebate", "amount // 5", "amount // 10 if amount >= 500 else 0"),
    ("maple", "stock", "capacity", "stock+count", "max(stock-count,0)"),
    ("north", "tariff", "fee", "base", "base+weight"),
    ("oak", "store", "key", "zone", "account*1000+zone"),
]
# Pure scalar operations, with no imports or side effects in mutable modules.
SPECS = {
    "tariff": {
        "fee": ("base, weight", "base + weight"),
        "legacy": ("base, weight", "fee(base, weight)"),
        "rebate": ("amount", "amount // 10 if amount >= 500 else 0"),
        "surcharge": ("weight", "0"),
    },
    "stock": {
        "capacity": ("stock, count", "max(stock-count,0)"),
        "available": ("stock, count", "stock >= count"),
    },
    "store": {"key": ("account, zone", "account * 1000 + zone")},
}
TASKS = {
    "T01": (
        [0],
        "Find the one current service with incident RATE_DOUBLE in events.jsonl (ignore archived records). Fix its fee. Billing requires base plus twice the weight.",
    ),
    "T02": (
        [1],
        "Correct the availability bug behind the failing reservation test. An exact stock match is sufficient.",
    ),
    "T03": (
        [2],
        "Trace cedar.api.quote to the fee calculation. Restore the missing base charge. The contract is base plus weight.",
    ),
    "T04": (
        [3],
        "Dune customers qualify for the 10 percent integer rebate starting at 500 inclusive. Fix the boundary.",
    ),
    "T05": (
        [4],
        "Fix persisted key collisions across zones for elm.api.persist. Account and zone are integers, 0 <= zone < 1000. Use account times 1000 plus zone.",
    ),
    "T06": (
        [5],
        "Remove duplicated fee logic from fir's legacy tariff. Delegate directly to the canonical fee function with both original arguments.",
    ),
    "T07": (
        [6],
        "Fix grove remaining capacity to subtract the count without going below zero. Add cases.json as an array of exactly three [stock,count,expected] integer rows covering positive remaining, exact fit and shortage.",
    ),
    "T08": (
        [7],
        "Identify the region with the highest aggregate duration_ms for current reserve events (exclude archived). It alone needs a safety stock of one. Fix its available predicate to leave at least one unit.",
    ),
    "T09": (
        [8],
        "Find the single live record with policy ADD_FIXED in policies.json. Fix that region's fee to add base and weight.",
    ),
    "T10": (
        [9],
        "Implement Jade's overweight surcharge of 3 cents per unit above ten, zero up to and including ten.",
    ),
    "T11": (
        [10, 11],
        "Resolve both Kelp work packages. Fix the fee to add weight to base and remaining capacity to subtract count from stock with a zero floor. Return a single handoff naming both fully qualified functions, one per package.",
    ),
    "T12": (
        [12],
        "Review candidate.diff for Lake. Correct the implementation to grant a tenth rounded down only for amounts at least 500. Reject the proposed patch if incorrect.",
    ),
    "C01": (
        [13],
        "Find the service with the current CAPACITY_NEG incident and fix its capacity. Subtract count from stock, floored at zero.",
    ),
    "C02": ([14], "Trace north.api.quote and correct its base plus weight fee."),
    "T13": ([15], "Repair Oak's storage key to use account times 1000 plus zone."),
}


def targets(task):
    return [FAULTS[i] for i in TASKS[task][0]]


def trial_files(root, task, seed):
    build(root, task, seed)
    if task == "T07":
        # Keep the host's permissions when the Windows sandbox edits this file.
        (root / "cases.json").write_bytes(b"[]\n")


def trial_prompt(task, protocol=2):
    if protocol not in (1, 2):
        raise ValueError("Unknown trial protocol")
    text = prompt(task)
    if protocol == 2 and task == "T07":
        return text.replace("Add cases.json", "Fill the existing cases.json in place")
    return text


def prompt(task):
    return TASKS[task][1] + (
        " Edit the files in this workspace. Only replace the single return expression of each affected scalar function. "
        "Use integer arithmetic (+, -, *, //), comparisons, max, conditional expressions or direct delegation. "
        "No new files unless requested. Do not change existing tests, input datasets, or unrelated code. "
        "Use local tools only, no external services, no agents. Verify with python -B -m unittest -q. "
        "Report the corrected symbols and verification in under 80 words."
    )


def module(region, kind, task):
    writes = {(r, m, n): bad for r, m, n, bad, _ in targets(task)}
    chunks = [
        f'"""ParcelTown {region} {kind} operations. All money values are integer cents."""'
    ]
    for name, (args, correct) in SPECS[kind].items():
        expression = writes.get((region, kind, name), correct)
        chunks.append(f"def {name}({args}):\n    return {expression}")
    return "\n\n".join(chunks) + "\n"


API = '''"""Thin service API."""
from . import tariff, stock, store, config

def quote(zone, weight):
    base = config.RATES[zone]
    gross = tariff.fee(base, weight)
    return gross + tariff.surcharge(weight) - tariff.rebate(gross)

def reserve(on_hand, units):
    if not stock.available(on_hand, units):
        return None
    return stock.capacity(on_hand, units)

def persist(connection, account, zone, cents):
    record = store.key(account, zone)
    connection.execute("CREATE TABLE IF NOT EXISTS bills (id INTEGER PRIMARY KEY, cents INTEGER)")
    connection.execute("INSERT OR REPLACE INTO bills VALUES (?, ?)", (record, cents))
    return record

def export(carrier, orders):
    return [carrier.send(zone, quote(zone, weight)) for zone, weight in orders]
'''


def dataset(seed):
    for i in range(100000):
        region = REGIONS[(i + seed) % 20]
        current = i % 7 != 0
        issue = "OK"
        if i % 71 == 0:
            issue = "RATE_DOUBLE" if region == "alder" or not current else "RETRY"
        if i % 79 == 0 and region == "maple":
            issue = "CAPACITY_NEG"
        yield dict(
            seq=i,
            region=region,
            current=current,
            incident=issue,
            op="reserve" if i % 3 else "ship",
            duration_ms=1000
            if current and region == "hill"
            else 2000
            if not current
            else 15 + i % 40,
        )


def public_tests():
    parts = [
        "import unittest, sqlite3, contextlib",
        "from unittest.mock import Mock",
        "class ServiceTests(unittest.TestCase):",
    ]
    for r in REGIONS:
        cases = [
            "self.assertEqual(service.quote(0, 0), service.config.RATES[0])",
            "self.assertEqual(service.stock.capacity(5, 3), 2)",
            "self.assertTrue(service.stock.available(4, 4))"
            if r != "hill"
            else "self.assertFalse(service.stock.available(0, 1))",
            "self.assertIsNone(service.reserve(2, 3))",
            "self.assertEqual(service.tariff.rebate(510), 51)",
            "self.assertEqual(service.tariff.legacy(20, 0), 20)",
            "with contextlib.closing(sqlite3.connect(':memory:')) as db:\n            self.assertEqual(service.persist(db, 1, 2, 50), 1002)",
            "carrier = Mock()\n        service.export(carrier, [(0, 0)])\n        carrier.send.assert_called_once_with(0, service.config.RATES[0])",
        ]
        for index, case in enumerate(cases):
            parts.append(
                f"    def test_{r}_{index}(self):\n        from {r} import api as service\n        {case}"
            )
    return "\n".join(parts) + "\n"


def build(root, task, seed=0):
    root.mkdir(parents=True, exist_ok=False)

    def write(name, text):
        (root / name).write_bytes(text.encode("utf8"))

    for j, r in enumerate(REGIONS):
        (root / r).mkdir()
        for kind in SPECS:
            write(f"{r}/{kind}.py", module(r, kind, task))
        write(f"{r}/api.py", API)
        rates = [f"    {x}: {100 + (x * 17 + j * 3 + seed) % 180}," for x in range(700)]
        write(f"{r}/config.py", "RATES = {\n" + "\n".join(rates) + "\n}\n")
    write("test_services.py", public_tests())
    write(
        "README.md",
        "# ParcelTown\nOne Python namespace per service region. API, SQLite store, tariff, carrier interface and stock logic. Run python -B -m unittest -q. Current log rows have current=true. Live policies have live=true.\n",
    )
    write(
        "candidate.diff",
        "--- lake/tariff.py\n+++ lake/tariff.py\n@@ -10 +10 @@\n-    return amount // 5\n+    return amount // 10\n",
    )
    with (root / "events.jsonl").open("w", encoding="utf8", newline="\n") as stream:
        for row in dataset(seed):
            stream.write(json.dumps(row) + "\n")
    write(
        "policies.json",
        json.dumps(
            [
                dict(
                    region=r,
                    version=v,
                    live=v == seed + 500,
                    policy="ADD_FIXED" if r == "isle" or v < 500 else "NORMAL",
                )
                for r, v in product(REGIONS, range(1000))
            ],
            indent=1,
        ),
    )
