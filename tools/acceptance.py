"""Project pytest results onto T01–T22 without exporting test data or paths."""

import argparse
import json
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

MATRIX = Path(__file__).resolve().parents[1] / "docs/ACCEPTANCE-1.0.md"


def cases():
    rows = {}
    for line in MATRIX.read_text(encoding="utf-8-sig").splitlines():
        if not line.startswith("| T"):
            continue
        key, mode, _, names = [field.strip() for field in line.split("|")[1:-1]]
        tests = [] if names == "-" else names.split()
        if (
            key in rows
            or mode not in {"auto", "mixed", "snapshot", "live"}
            or bool(tests) != (mode in {"auto", "mixed"})
        ):
            raise ValueError("Invalid acceptance row")
        rows[key] = (mode, tests)
    if set(rows) != {f"T{i:02}" for i in range(1, 23)}:
        raise ValueError("Incomplete acceptance matrix")
    return rows


def evaluate(root):
    results = defaultdict(set)
    counts = Counter()
    for entry in root.iter("testcase"):
        module = entry.get("classname", "").split(".")[-1].removeprefix("test_")
        name = entry.get("name", "").split("[")[0].removeprefix("test_")
        status = next(
            (s for s in ("error", "failure", "skipped") if entry.find(s) is not None),
            "passed",
        )
        results[module + "." + name].add(status)
        counts[status] += 1
    verdicts = {}
    for key, (mode, tests) in cases().items():
        states = {state for t in tests for state in results.get(t, {"missing"})}
        verdicts[key] = next(
            (s for s in ("error", "failure", "missing", "skipped") if s in states),
            "passed" if mode == "auto" else "pending_" + mode,
        )
    return dict(
        tests=dict(counts),
        cases=verdicts,
        all_cases_passed=all(s == "passed" for s in verdicts.values()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("junit", type=Path)
    args = parser.parse_args()
    result = evaluate(ET.parse(args.junit).getroot())
    print(json.dumps(result, indent=2))
    if (
        any(result["tests"].get(s) for s in ("failure", "error"))
        or "missing" in result["cases"].values()
    ):
        raise SystemExit(1)
    if not result["all_cases_passed"]:
        raise SystemExit(3)
