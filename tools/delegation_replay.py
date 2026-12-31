"""Compare matched subagent trials locally. Report aggregate counters only."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from lab_acceptance import unique


def check(condition):
    if not condition:
        raise ValueError("Invalid delegation trial")


def number(n):
    check(type(n) is int and n >= 0)
    return n


def label(value):
    check(isinstance(value, str) and value.strip())
    return value


def measure(row):
    nodes = row["nodes"]
    check(isinstance(nodes, list) and nodes)
    ids = [label(x["id"]) for x in nodes]
    check(len(set(ids)) == len(ids))
    parents = dict(zip(ids, (x["parent"] for x in nodes), strict=True))
    roots = [i for i in ids if parents[i] is None]
    check(len(roots) == 1)
    root = roots[0]
    visited = {root}
    for i in ids:
        path = set()
        while i not in visited:
            check(i in parents and i not in path)
            path.add(i)
            i = parents[i]
        visited.update(path)
    check(number(row["sessions"]) == len(nodes))
    check((row["mode"] == "A") == (len(nodes) == 1))
    stats = Counter(runs=1, sessions=len(nodes), ms=number(row["ms"]))
    seen = defaultdict(set)
    pairs = set()
    for x in nodes:
        check(x["complete"] is True)
        total, cached, output = (number(x[k]) for k in ("input", "cached", "output"))
        check(total >= cached and total + output > 0)
        stats.update(input=total, cached=cached, uncached=total - cached, output=output)
        if x["id"] != root:
            stats.update(
                child_uncached=total - cached, report_chars=number(x["report_chars"])
            )
        check(isinstance(x["calls"], list))
        for call in x["calls"]:
            check(isinstance(call, list) and len(call) == 2)
            cmd, body = map(label, call)
            for key, signature in (
                ("command", cmd),
                ("result", body),
                ("both", (cmd, body)),
            ):
                seen[key, signature].add(x["id"])
            pairs.add((cmd, body))
            stats["calls"] += 1
    for (key, _), owners in seen.items():
        stats["cross_" + key] += len(owners) - 1
    stats["repeated_pairs"] = stats["calls"] - len(pairs)
    failed = number(row["failed"])
    check(number(row["passed"]) + failed == number(row["tests"]) > 0)
    check(type(row["accepted"]) is bool and not (failed and row["accepted"]))
    stats.update(accepted=int(row["accepted"]), failed=failed, tests=row["tests"])
    return stats


def compare(rows):
    check(isinstance(rows, list) and rows)
    groups = defaultdict(dict)
    sessions = set()
    sources = set()
    for row in rows:
        mode = label(row["mode"])
        check(mode in set("ABCDE"))
        sources.add(label(row["source"]))
        key = label(row["task"]), number(row["repeat"])
        group = groups[key]
        check(mode not in group)
        totals = measure(row)
        for node in row["nodes"]:
            check(node["id"] not in sessions)
            sessions.add(node["id"])
        control = tuple(
            label(row[k]) for k in ("snapshot", "model", "settings", "grader")
        ) + (row["tests"],)
        group[mode] = control, totals
    check(len(sources) == 1 and sources <= {"subscription", "api", "synthetic"})
    modes = set(next(iter(groups.values())))
    check(modes in (set("ABCD"), set("ABCDE")))
    sums = defaultdict(Counter)
    paired = defaultdict(Counter)
    contrasts = defaultdict(Counter)
    for group in groups.values():
        check(set(group) == modes and len({v[0] for v in group.values()}) == 1)
        base = group["A"][1]
        steps = ["BC", "CE", "ED"] if "E" in modes else ["BC", "CD"]
        for step in steps:
            before, after = (group[m][1] for m in step)
            change = contrasts[step]
            change.update(
                lost=int(before["accepted"] > after["accepted"]),
                gained=int(before["accepted"] < after["accepted"]),
                both_accepted=int(before["accepted"] and after["accepted"]),
            )
            for metric in (
                "uncached",
                "cached",
                "output",
                "ms",
                "cross_both",
                "report_chars",
                "failed",
            ):
                change[metric] += after[metric] - before[metric]
        for mode, (_, stats) in group.items():
            sums[mode].update(stats)
            if mode != "A":
                paired[mode].update(
                    lost=int(base["accepted"] > stats["accepted"]),
                    gained=int(base["accepted"] < stats["accepted"]),
                    both_accepted=int(base["accepted"] and stats["accepted"]),
                    less_uncached=int(stats["uncached"] < base["uncached"]),
                )
    return dict(
        source=sources.pop(),
        groups=len(groups),
        totals=dict(sums),
        vs_solo=dict(paired),
        changes=dict(contrasts),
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
        parser.error("Invalid or incomplete delegation trials")
