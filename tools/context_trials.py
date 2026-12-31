"""Score instruction, tool and handoff experiments without printing task data."""

import argparse
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from lab_acceptance import unique

MODES = {"A", "B", "M", "F", "K", "N"}
METRICS = (
    "input",
    "cached",
    "uncached",
    "output",
    "ms",
    "passed",
    "accepted",
    "marker",
    "evidence",
    "calls",
    "chars",
    "retained",
)


def require(ok):
    if not ok:
        raise ValueError("Invalid context trial")


def checkpoint(excerpts, terms, limit=700):
    """Keep the first source header and relevant lines, bound the body only."""
    require(isinstance(excerpts, str) and isinstance(terms, list) and terms)
    require(all(isinstance(t, str) and t.strip() for t in terms))
    require(type(limit) is int and limit > 0)
    lines = excerpts.strip().splitlines()
    require(lines and " L" in lines[0])
    body = "\n".join(
        line for line in lines[1:] if any(t.lower() in line.lower() for t in terms)
    )
    return dict(
        snapshot=sha256(excerpts.encode()).hexdigest(),
        header=lines[0],
        body=body[:limit],
        truncated=len(body) > limit,
    )


def restore(record, excerpts):
    """Reject a checkpoint from an outdated excerpt bundle."""
    require(isinstance(record, dict) and isinstance(excerpts, str))
    require(record["snapshot"] == sha256(excerpts.encode()).hexdigest())
    return record["header"] + "\n" + record["body"]


def measure(row):
    mode = row["mode"]
    require(mode in MODES)
    require(type(row["repeat"]) is int and row["repeat"] in (1, 2))
    require(mode in ("A", "B") or row["repeat"] == 1)
    require(row["status"] in ("graded", "invalid_edit", "infra"))
    require(row["mcp"] is (mode in ("A", "B")))
    require(row["instruction"] is (mode != "A"))
    for k in ("calls", "errors", "chars", "ms"):
        require(type(row[k]) is int and row[k] >= 0)
    require(row["errors"] <= row["calls"])
    if not row["mcp"]:
        require(not row["calls"])
    if mode in ("M", "N") or (row["mcp"] and not row["calls"]):
        require(not row["chars"])
    if row["status"] == "infra" or row["errors"]:
        return None
    for k in ("input", "cached", "output", "passed", "tests"):
        require(type(row[k]) is int and row[k] >= 0)
    require(row["input"] >= row["cached"] and row["input"] + row["output"] > 0)
    require(0 < row["tests"] and row["passed"] <= row["tests"])
    for k in ("marker", "evidence", "retained"):
        require(type(row[k]) is bool)
    require(not row["retained"] or mode in ("F", "K", "N"))
    return Counter(
        {k: int(row[k]) for k in METRICS if k not in ("accepted", "uncached")},
        runs=1,
        tests=row["tests"],
        uncached=row["input"] - row["cached"],
        accepted=int(row["status"] == "graded" and row["passed"] == row["tests"]),
        used=int(row["calls"] > 0),
        invalid_edit=int(row["status"] == "invalid_edit"),
    )


def contrast(pairs):
    left = Counter()
    right = Counter()
    outcomes = Counter(pairs=0, excluded=0, gained=0, lost=0, both_pass=0, both_fail=0)
    for a, b in pairs:
        if a is None or b is None:
            outcomes["excluded"] += 1
            continue
        left.update(a)
        right.update(b)
        outcomes["pairs"] += 1
        outcomes[
            ("both_fail", "gained", "lost", "both_pass")[
                2 * a["accepted"] + b["accepted"]
            ]
        ] += 1
    return dict(
        outcomes=outcomes,
        left=left,
        right=right,
        delta={k: right[k] - left[k] for k in METRICS},
    )


def compare(rows):
    require(isinstance(rows, list) and rows)
    groups = defaultdict(dict)
    sessions = set()
    sources = set()
    totals = defaultdict(Counter)
    controls = {}
    order = defaultdict(dict)
    failures = Counter()
    for row in rows:
        require(isinstance(row, dict))
        for k in (
            "session",
            "task",
            "snapshot",
            "grader",
            "model",
            "settings",
            "source",
            "rules",
            "search",
            "handoff",
        ):
            require(isinstance(row[k], str) and row[k].strip())
        sources.add(row["source"])
        require(row["session"] not in sessions)
        sessions.add(row["session"])
        stats = measure(row)
        task = row["task"]
        control = tuple(
            row[k]
            for k in (
                "snapshot",
                "grader",
                "model",
                "settings",
                "rules",
                "search",
                "handoff",
            )
        )
        require(controls.setdefault(task, control) == control)
        mode = row["mode"]
        key = mode + str(row["repeat"])
        require(key not in groups[task])
        if mode in ("A", "B"):
            require(type(row["position"]) is int and row["position"] in (1, 2))
            order[task][key] = row["position"]
        groups[task][key] = stats
        if stats is None:
            failures[mode] += 1
        else:
            totals[mode].update(stats)
    require(len(sources) == 1 and sources <= {"subscription", "api", "synthetic"})
    comparisons = defaultdict(list)
    paired = {}
    for task, g in groups.items():
        require(len({v["tests"] for v in g.values() if v is not None}) <= 1)
        for i in ("1", "2"):
            a, b = "A" + i, "B" + i
            if a in g and b in g:
                require(order[task][a] != order[task][b])
            if a in g or b in g:
                comparisons["instruction"].append((g.get(a), g.get(b)))
        if "M1" in g:
            comparisons["mcp"].append((g["M1"], g.get("B1")))
        if set(g) & {"N1", "K1", "F1"}:
            for name, a, b in (
                ("checkpoint", "N1", "K1"),
                ("compression", "F1", "K1"),
                ("full", "N1", "F1"),
            ):
                comparisons[name].append((g.get(a), g.get(b)))
        if any(k in g for k in ("A1", "B1", "A2", "B2")):
            if all(g.get(k) is not None for k in ("A1", "B1", "A2", "B2")):
                require(order[task]["A1"] != order[task]["A2"])
                paired[task] = tuple(
                    g["B" + i]["accepted"] - g["A" + i]["accepted"] for i in ("1", "2")
                )
            else:
                paired[task] = None
    repeatability = Counter()
    for changes in paired.values():
        if changes is None:
            repeatability["incomplete"] += 1
        elif changes == (1, 1):
            repeatability["repeated_gain"] += 1
        elif changes == (-1, -1):
            repeatability["repeated_loss"] += 1
        elif changes == (0, 0):
            repeatability["ties"] += 1
        else:
            repeatability["mixed"] += 1
    return dict(
        source=sources.pop(),
        attempts=len(rows),
        infra=failures,
        totals=totals,
        contrasts={k: contrast(v) for k, v in comparisons.items()},
        repeatability=repeatability,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                compare(
                    json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)
                ),
                sort_keys=True,
            )
        )
    except (OSError, TypeError, ValueError, KeyError, RecursionError):
        parser.error("Invalid context trials")
