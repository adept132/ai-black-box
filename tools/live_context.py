"""Score a fixed, counterbalanced three-arm context pilot. Emit aggregates only."""

import argparse
import itertools
import json
from collections import Counter
from pathlib import Path

from context_request import read
from fresh_trials import sign_flip
from history_quality import require, validate
from trial_outcomes import trial

MODES = "ABC"
N = 12


def number(value):
    require(type(value) is int and value >= 0)
    return value


def observe(run, task, seen, *, single_call=False):
    mode = run["mode"]
    steps = run["steps"]
    require(isinstance(steps, list) and 1 <= len(steps) <= 1 + int(mode == "C"))
    size = number(run["initial"])
    extra = number(run["extra"])
    require(size <= (6000 if single_call or mode == "B" else 4000))
    require(extra <= 2000 and bool(extra) == (len(steps) == 2))
    require(number(run["fragments"]) <= 2 and bool(run["fragments"]) == bool(extra))
    stats = Counter(
        attempts=1,
        calls=len(steps),
        initial_chars=size,
        extra_chars=extra,
        delivery_chars=size * len(steps) + extra,
        follow=int(bool(extra)),
        repeated_chars=size if extra else 0,
        search_ms=number(run["search_ms"]),
    )
    stats["ms"] = stats["search_ms"]
    stats["fragments"] = run["fragments"]
    for index, row in enumerate(steps):
        sid = row["session"]
        require(isinstance(sid, str) and sid.strip() and sid not in seen)
        seen.add(sid)
        result = trial(row, task["base"], task["reference"])
        if index == 0:
            stats["requested"] = result["response_need_context"]
        if index == 0 and extra:
            require(result["response_need_context"] == 1)
        for k in ("ms", "input", "cached", "uncached", "output", "missing_usage"):
            stats[k] += result[k]
            if index:
                stats["second_" + k] += result[k]
    for k in ("accepted", "infra", "invalid", "empty", "graded", "regressed"):
        stats[k] = result[k]
    stats["regressions"] = int(stats["regressed"] > 0)
    stats["failed_tests"] = result["graded"] - result["accepted"]
    if task["control"]:
        stats["control_attempts"] = 1
        stats["control_accepted"] = stats["accepted"]
    if extra:
        for k in ("accepted", "failed_tests", "invalid", "empty", "infra"):
            stats["follow_" + k] = stats[k]
    return stats


def compare(pairs, totals, *, expected_tasks=N):
    wins = Counter()
    orders = {
        name: dict(base=Counter(), variant=Counter()) for name in ("first", "last")
    }
    matched = dict(base=Counter(), variant=Counter())
    changes = Counter()
    solved = set()
    control_losses = 0
    for task, control, first, a, b in pairs:
        if a["infra"] or b["infra"]:
            wins["excluded"] += 1
            continue
        order = orders["first" if first else "last"]
        order["base"].update(a)
        order["variant"].update(b)
        delta = b["accepted"] - a["accepted"]
        changes[task] += delta
        if delta < 0 and control:
            control_losses += 1
        if a["accepted"] and b["accepted"]:
            wins["both_pass"] += 1
            solved.add(task)
            matched["base"].update(a)
            matched["variant"].update(b)
        elif delta:
            wins["gain" if delta > 0 else "loss"] += 1
        else:
            wins["both_fail"] += 1
        if a["empty"] and (b["failed_tests"] or b["invalid"]):
            wins["empty_to_error"] += 1

    def cheaper(group):
        a, b = group["base"], group["variant"]
        return b["uncached"] < a["uncached"] and b["output"] <= a["output"]

    complete = not wins["excluded"] and len(pairs) == 2 * expected_tasks
    p = sign_flip(list(changes.values())) if complete else None
    clean = (
        complete
        and not control_losses
        and totals["variant"]["regressions"] <= totals["base"]["regressions"]
    )
    quality = (
        clean
        and sum(changes.values()) >= 3
        and sum(x > 0 for x in changes.values()) >= 2
        and all(
            g["variant"]["accepted"] > g["base"]["accepted"] for g in orders.values()
        )
        and p <= 0.05
    )
    savings = (
        clean
        and len(solved) >= 5
        and min(changes.values()) >= 0
        and all(cheaper(g) for g in (totals, matched, *orders.values()))
    )
    return dict(
        outcomes=wins,
        matched=matched,
        matched_tasks=len(solved),
        orders=orders,
        control_losses=control_losses,
        p=p,
        quality=quality,
        savings=savings,
    )


def score(tasks):
    require(isinstance(tasks, list) and len(tasks) == N)
    seen = set()
    names = set()
    orders = Counter()
    controls = 0
    totals = {m: Counter() for m in MODES}
    pairs = {m: [] for m in "AB"}
    solved = {m: 0 for m in MODES}
    for t in tasks:
        name = t["task"]
        require(isinstance(name, str) and name.strip() and name not in names)
        names.add(name)
        require(type(t["control"]) is bool)
        controls += t["control"]
        base, ref = t["base"], t["reference"]
        require(validate(base) == "fail" and validate(ref) == "pass")
        require(
            base["cases"] == ref["cases"]
            and base["passed"] + len(base["failed"]) == ref["passed"]
        )
        runs = t["runs"]
        require(isinstance(runs, list) and len(runs) == 6)
        sequence = [r["mode"] for r in runs]
        require(
            sorted(sequence[:3]) == list(MODES) and sequence[:3] == sequence[3:][::-1]
        )
        orders["".join(sequence[:3])] += 1
        sources = {}
        passed = set()
        for start in (0, 3):
            group = {}
            for r in runs[start : start + 3]:
                m = r["mode"]
                require(isinstance(r["source"], str) and r["source"])
                source = (r["source"], r["initial"])
                require(sources.setdefault(m, source) == source)
                group[m] = observe(r, t, seen)
                totals[m].update(group[m])
                if group[m]["accepted"]:
                    passed.add(m)
            require(sources["A"] == sources["C"])
            for m in "AB":
                seq = sequence[start : start + 3]
                pairs[m].append(
                    (
                        name,
                        t["control"],
                        seq.index("C") < seq.index(m),
                        group[m],
                        group["C"],
                    )
                )
        for mode in passed:
            solved[mode] += 1
    require(
        controls == 2
        and all(orders["".join(p)] == 2 for p in itertools.permutations(MODES))
    )
    contrasts = {
        m: compare(pairs[m], dict(base=totals[m], variant=totals["C"])) for m in "AB"
    }
    return dict(
        tasks=N,
        solved_tasks=solved,
        calls=len(seen),
        totals=totals,
        comparisons=contrasts,
        quality=all(c["quality"] for c in contrasts.values()),
        savings=all(c["savings"] for c in contrasts.values()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(score(read(args.receipt)), sort_keys=True))
    except (TypeError, KeyError, ValueError, OSError, RecursionError, AttributeError):
        parser.error("Invalid live context comparison")
