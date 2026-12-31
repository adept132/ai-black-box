"""Compare fixed and optional search trials. Emit aggregated measurements only."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from lab_acceptance import unique

MODES = "ABCDFG"


def check(ok):
    if not ok:
        raise ValueError("Invalid search trial")


def counts(row, *keys):
    for key in keys:
        check(type(row[key]) is int and row[key] >= 0)
    return Counter({key: row[key] for key in keys})


def compare(rows):
    check(isinstance(rows, list) and rows)
    groups = defaultdict(dict)
    seen = set()
    for row in rows:
        check(isinstance(row, dict))
        for k in (
            "task",
            "session",
            "model",
            "settings",
            "snapshot",
            "grader",
            "repeat",
        ):
            check(isinstance(row[k], str) and row[k].strip())
        check(row["session"] not in seen)
        seen.add(row["session"])
        mode = row["mode"]
        policy = row["policy"]
        check(mode in set(MODES) and policy in ("fixed", "optional"))
        check(row["source"] in ("api", "subscription", "synthetic"))
        group = groups[row["source"], policy, row["task"], row["repeat"]]
        check(mode not in group)
        check(row["status"] in ("graded", "infra", "invalid_edit"))
        stats = counts(row, "calls", "chars", "ms", "errors")
        check(stats["chars"] <= 8000 and stats["errors"] <= stats["calls"])
        if policy == "fixed":
            check(not stats["calls"])
        else:
            check(stats["calls"] or not stats["chars"])
            stats["used"] = int(stats["calls"] > 0)
        if row["status"] != "infra" and not stats["errors"]:
            stats.update(counts(row, "input", "cached", "output", "passed", "tests"))
            check(
                stats["input"] >= stats["cached"]
                and stats["input"] + stats["output"] > 0
            )
            check(0 < stats["tests"] and stats["passed"] <= stats["tests"])
            stats["uncached"] = stats["input"] - stats["cached"]
            stats["invalid_edit"] = int(row["status"] == "invalid_edit")
            stats["accepted"] = int(
                not stats["invalid_edit"] and stats["passed"] == stats["tests"]
            )
        else:
            stats["infra"] = 1
        control = tuple(row[k] for k in ("model", "settings", "snapshot", "grader"))
        group[mode] = (control, stats)
    report = {}
    for (source, policy, _, _), group in groups.items():
        bucket = report.setdefault(
            source + "_" + policy,
            dict(
                complete=0,
                excluded=0,
                attempts=0,
                infra=0,
                totals=defaultdict(Counter),
                paired=defaultdict(Counter),
            ),
        )
        bucket["attempts"] += len(group)
        bucket["infra"] += sum(stats["infra"] for _, stats in group.values())
        check(len({c for c, _ in group.values()}) == 1)
        check(len({s["tests"] for _, s in group.values() if not s["infra"]}) <= 1)
        if set(group) != set(MODES) or any(s["infra"] for _, s in group.values()):
            bucket["excluded"] += 1
            continue
        bucket["complete"] += 1
        for mode, (_, s) in group.items():
            bucket["totals"][mode].update(s)
        for left, right in ("AB", "AC", "AF", "BD", "BG", "CD", "FG", "CF", "DG"):
            a, b = group[left][1], group[right][1]
            pair = bucket["paired"][left + right]
            pair.update(
                gained=int(b["accepted"] > a["accepted"]),
                lost=int(b["accepted"] < a["accepted"]),
            )
            for k in ("input", "uncached", "output", "ms"):
                pair[k] += b[k] - a[k]
    return report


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
        parser.error("Invalid search trials")
