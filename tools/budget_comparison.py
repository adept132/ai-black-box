"""Compare search traces only after retrieval, reporting aggregate results."""

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from lab_acceptance import unique
from search_budget import CAPS, MODES, sweep
from search_misses import require


def timing(value):
    require(type(value) in (int, float) and math.isfinite(value) and value >= 0)
    return value


def distribution(values):
    return dict(
        median=round(median(values), 3),
        p95=round(sorted(values)[math.ceil(len(values) * 0.95) - 1], 3),
    )


def changes(left, right):
    return dict(gained=len(right - left), lost=len(left - right))


def choose(rows):
    candidates = []
    for cap in CAPS:
        best = min(
            (rows[cap, m] for m in MODES[:2]), key=lambda r: (-r["hits"], r["chars"])
        )
        for mode in MODES[2:]:
            r = rows[cap, mode]
            if r["hits"] > best["hits"]:
                candidates.append((-r["hits"], cap, r["chars"], mode, best["mode"]))
    if not candidates:
        return None
    _, cap, _, mode, control = min(candidates)
    return dict(cap=cap, mode=mode, control=control)


def compare(cases):
    """Input traces must come from sweep on the same allowed snapshot per task."""
    require(isinstance(cases, list) and cases)
    keys = [(c, m) for c in CAPS for m in MODES]
    tasks = set()
    hits = defaultdict(set)
    regions = defaultdict(set)
    latencies = defaultdict(list)
    costs = defaultdict(list)
    steps = defaultdict(list)
    files = Counter()
    total_regions = 0
    for case in cases:
        task = case["task"]
        require(isinstance(task, str) and task.strip() and task not in tasks)
        tasks.add(task)
        targets = set()
        for x in case["targets"]:
            p = x["path"]
            a, b = x["change"]
            require(
                isinstance(p, str)
                and p.strip()
                and type(a) is int
                and type(b) is int
                and 0 <= a <= b
            )
            targets.add((p, a, b))
        require(targets and len(targets) == len(case["targets"]))
        total_regions += len(targets)
        seen = set()
        for r in case["traces"]:
            c, m = r["cap"], r["mode"]
            k = c, m
            require(type(c) is int and k in keys and k not in seen)
            seen.add(k)
            require(type(r["repeats"]) is int and r["repeats"] == 0)
            require(type(r["chars"]) is int and 0 <= r["chars"] <= c)
            limit = {"single": 1, "five": 5}.get(m) or int(m[-1])
            require(isinstance(r["steps"], list) and len(r["steps"]) <= limit)
            latencies[k].append(timing(r["ms"]))
            costs[k].append(r["chars"])
            used = 0
            ranges = defaultdict(list)
            for i, s in enumerate(r["steps"]):
                p, lo, h = s["path"], s["start"], s["end"]
                require(
                    isinstance(p, str)
                    and p.strip()
                    and type(lo) is int
                    and type(h) is int
                    and 0 <= lo < h
                )
                require(all(h <= start or lo >= end for start, end in ranges[p]))
                ranges[p].append((lo, h))
                require(type(s["chars"]) is int and s["chars"] >= h - lo)
                used += s["chars"]
                before = task in hits[k]
                old = len(regions[k])
                for path, a, b in targets:
                    if p == path and lo < max(a + 1, b) and h > a:
                        hits[k].add(task)
                        regions[k].add((task, path, a, b))
                steps[k, i].append(
                    (
                        s["chars"],
                        timing(s["ms"]),
                        int(not before and task in hits[k]),
                        len(regions[k]) - old,
                    )
                )
            require(used == r["chars"])
            files[k] += int(any(p in ranges for p, _, _ in targets))
        require(seen == set(keys))
    rows = {}
    for c, m in keys:
        k = c, m
        detail = []
        for i in range(5):
            block = steps[k, i]
            if not block:
                break
            chars, ms, first, new = zip(*block, strict=True)
            detail.append(
                dict(
                    count=len(block),
                    chars=sum(chars),
                    ms=distribution(ms),
                    first_hits=sum(first),
                    new_regions=sum(new),
                )
            )
        rows[k] = dict(
            cap=c,
            mode=m,
            hits=len(hits[k]),
            regions=len(regions[k]),
            files=files[k],
            chars=sum(costs[k]),
            max_chars=max(costs[k]),
            ms=distribution(latencies[k]),
            repeats=0,
            steps=detail,
            versus={
                base: dict(
                    tasks=changes(hits[c, base], hits[k]),
                    regions=changes(regions[c, base], regions[k]),
                )
                for base in MODES[:2]
            },
        )
    return dict(
        tasks=len(tasks),
        regions=total_regions,
        choice=choose(rows),
        rows=list(rows.values()),
    )


def experiment(items):
    require(isinstance(items, list) and items)
    traces = [
        sweep(item["documents"], item["terms"], i) for i, item in enumerate(items)
    ]
    return compare(
        [
            dict(task=item["task"], traces=t, targets=item["targets"])
            for item, t in zip(items, traces, strict=True)
        ]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                experiment(
                    json.loads(args.input.read_bytes(), object_pairs_hook=unique)
                ),
                sort_keys=True,
            )
        )
    except (OSError, TypeError, ValueError, KeyError, RecursionError, OverflowError):
        parser.error("Invalid search comparison")
