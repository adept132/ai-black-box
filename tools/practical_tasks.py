"""Offline, deterministic, read-only tasks. Never execute a candidate answer."""

import argparse
import hashlib
import json
from pathlib import Path

FILES = {
    "api.py": """from routing import dispatch

def submit(order):
    return dispatch(order)
""",
    "routing.py": """from pricing import invoice
from ledger import save
from notify import receipt

def dispatch(order):
    cents = invoice(order)
    save(order["id"], cents)
    return receipt(cents)
""",
    "pricing.py": """from rules import fee, discount

def subtotal(order):
    return sum(row["cents"] * row["qty"] for row in order["items"])

def invoice(order):
    base = subtotal(order)
    return base - discount(base) + fee(base)
""",
    "rules.py": """# Free shipping from 5000 cents inclusive. Discount 10% from 8000.
def fee(base):
    return 0 if base > 5000 else 300

def discount(base):
    return base // 10 if base >= 8000 else 0
""",
    "ledger.py": """journal = {}

def save(order_id, cents):
    journal[order_id] = cents
""",
    "notify.py": """def receipt(cents):
    return f"USD {cents / 100:.2f}"
""",
    "preview.py": """from rules import fee

def quote(base):
    return base + fee(base)
""",
    "legacy.py": """def legacy_total(items):
    return sum(row["cents"] * row["qty"] for row in items)

def old_fee(base):
    return 0 if base >= 5000 else 300
""",
    "candidate.diff": """--- a/rules.py
+++ b/rules.py
@@ -6 +6 @@
-    return base // 10 if base >= 8000 else 0
+    return base // 10 if base > 8000 else 0
""",
    "orders.json": '[{"id":"A","items":[{"qty":2,"cents":2500}]},{"id":"B","items":[{"qty":3,"cents":3001}]}]\n',
}
# Sentences specify the output contract, not the reference answer.
TASKS = {
    "T01": (
        "Find the free shipping threshold bug. Return [filename, function, first incorrect nonnegative base, actual fee, specified fee].",
        ["rules.py", "fee", 5000, 300, 0],
    ),
    "T02": (
        "Propose a one-line correction for fee without changing the constants. Return [filename, line number, old comparison operator, new comparison operator].",
        ["rules.py", 3, ">", ">="],
    ),
    "T03": (
        "Trace the call chain from submit to discount, endpoints included. Return the ordered array of function names without module names.",
        ["submit", "dispatch", "invoice", "discount"],
    ),
    "T04": (
        "Which Python files import directly from rules? Return a sorted array of filenames.",
        ["preview.py", "pricing.py"],
    ),
    "T05": (
        "List all application functions whose return value can change if fee(5000) changes from 300 to 0. Include fee itself, exclude side effects. Return sorted bare function names.",
        ["dispatch", "fee", "invoice", "quote", "submit"],
    ),
    "T06": (
        "Plan to remove the duplicate subtotal calculation from legacy.py by delegating to the existing order-based implementation. Return [module to import from, function to import, dict key for wrapping the items list].",
        ["pricing", "subtotal", "items"],
    ),
    "T07": (
        "Design boundary tests for discount. Return [[base,expected],...] for the integer just below, at and just above its documented threshold, in ascending order.",
        [[7999, 0], [8000, 800], [8001, 800]],
    ),
    "T08": (
        "Using current code unchanged, what will submit return for each order in orders.json? Return an array of receipt strings in input order.",
        ["USD 53.00", "USD 81.03"],
    ),
    "T09": (
        "Examine service.log. For ERROR events only, return [number of events, sum of elapsed_ms, sorted array of unique order ids as strings].",
        [4, 1710, ["A", "B", "D"]],
    ),
    "T10": (
        "Find the two functions that duplicate the sum of item prices times quantities. Return a sorted array of module.function strings.",
        ["legacy.legacy_total", "pricing.subtotal"],
    ),
    "T11": (
        "Partition an investigation into two independent work packages. For pricing list files defining invoice and its direct imported callees. For persistence list files defining save and its direct caller. Return [sorted pricing filenames, sorted persistence filenames].",
        [["pricing.py", "rules.py"], ["ledger.py", "routing.py"]],
    ),
    "T12": (
        "Review candidate.diff against the specified discount policy. Return [affected function, smallest nonnegative failing base after patch, expected discount, patched discount].",
        ["discount", 8000, 800, 0],
    ),
}


def dataset():
    failures = {173: ("D", 330), 3152: ("A", 500), 5763: ("B", 640), 7907: ("A", 240)}

    def line(i):
        order, ms = failures.get(i, ("C", i % 190))
        level = "ERROR" if i in failures else "INFO"
        return f"{i:05} level={level} order={order} elapsed_ms={ms}\n"

    return {**FILES, "service.log": "".join(map(line, range(1, 8001)))}


def prepare(folder, task):
    folder.mkdir(parents=True, exist_ok=False)
    for name, body in dataset().items():
        (folder / name).write_bytes(body.encode())
    prompt = (
        "Work only with the synthetic files in this directory. Read only. No network, no edits, no delegation. "
        "Ignore candidate.diff unless explicitly requested. Return only a JSON array, no markdown. "
        + TASKS[task][0]
    )
    (folder / "TASK.txt").write_bytes(prompt.encode())
    return prompt


def fingerprint(folder):
    digest = hashlib.sha256()
    for path in sorted(folder.iterdir()):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Unexpected entry")
        digest.update(
            path.name.encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest()
        )
    return digest.hexdigest()


def grade(task, raw):
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError):
        return False
    return json.dumps(value) == json.dumps(TASKS[task][1])


def usage(path):
    """Read only the terminal usage from a single Codex exec JSONL turn."""
    total = None
    ended = False
    with path.open("rb") as events:
        for line in events:
            event = json.loads(line)
            kind = event["type"]
            if kind == "turn.failed":
                return None
            if kind != "turn.completed":
                continue
            if ended:
                raise ValueError("Expected one turn")
            ended = True
            raw = event["usage"]
            total = {k: raw[k + "_tokens"] for k in ("input", "cached_input", "output")}
            if (
                any(type(v) is not int or v < 0 for v in total.values())
                or total["cached_input"] > total["input"]
            ):
                raise ValueError("Invalid usage")
            total["uncached"] = total["input"] - total["cached_input"]
    return total


def main():
    from tempfile import TemporaryDirectory

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--answer", type=Path)
    parser.add_argument(
        "--events", type=Path, help="Optional single-turn Codex exec --json file"
    )
    args = parser.parse_args()
    if args.events and not args.answer:
        parser.error("--events requires --answer")
    try:
        if args.answer is None:
            prepare(args.folder, args.task)
            print(json.dumps(dict(task=args.task, sha256=fingerprint(args.folder))))
            return 0
        with TemporaryDirectory() as tmp:
            pristine = Path(tmp) / "clean"
            prepare(pristine, args.task)
            expected = fingerprint(pristine)
            intact = expected == fingerprint(args.folder)
        passed = intact and grade(args.task, args.answer.read_bytes())
        tokens = usage(args.events) if args.events else None
        if args.events and tokens is None:
            passed = False
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        parser.error("Cannot prepare or verify task. Check folder and input files.")
    print(
        json.dumps(
            dict(
                task=args.task,
                sha256=expected,
                intact=intact,
                passed=passed,
                usage=tokens,
            )
        )
    )
    return 0 if passed else 3


if __name__ == "__main__":
    raise SystemExit(main())
