"""Evaluate a frozen panel of fresh tasks. Read local receipts, emit aggregates only."""

import argparse
import json
from collections import Counter
from pathlib import Path

from contract_trials import measure
from history_quality import require, validate
from lab_acceptance import unique


def sign_flip(changes):
    """Exact paired test. Both repetitions of a task flip together."""
    if not changes:
        return None
    dist = Counter({0: 1})
    for change in changes:
        updated = Counter()
        for value, n in dist.items():
            updated[value + change] += n
            updated[value - change] += n
        dist = updated
    tail = sum(n for value, n in dist.items() if abs(value) >= abs(sum(changes)))
    return tail / sum(dist.values())


def totals():
    return dict(A=Counter(), B=Counter())


def cheaper(pair):
    a, b = pair["A"], pair["B"]
    return b["uncached"] < a["uncached"] and b["output"] <= a["output"]


def observation(t, r):
    m = r["mode"]
    for key in ("model", "settings", "snapshot", "brief", "log", "query"):
        require(t[key] == r[key])
    require(r["source"] == t["sources"][m])
    require(type(r["chars"]) is int and 0 <= r["chars"] <= 4000)
    require(type(r["cap"]) is int and r["cap"] == 4000)
    status = r["status"]
    require(status in ("graded", "empty", "infra", "invalid_edit"))
    require(r["chars"] or status != "graded")
    stats = measure(
        dict(r, status="invalid_edit" if status == "empty" else status),
        t["base"],
        t["reference"],
    )
    if status == "empty":
        stats["invalid"] = 0
    stats.update(
        empty=int(status == "empty"),
        chars=r["chars"],
        regressions=int(stats["regressed"] > 0),
    )
    return stats


def score(receipt):
    plan = receipt["plan"]
    trials = receipt["trials"]
    prior = receipt["prior"]
    require(isinstance(plan, list) and plan and isinstance(trials, list))
    require(
        isinstance(prior, list)
        and prior
        and all(isinstance(x, str) and x.strip() for x in prior)
    )
    require(type(receipt["limit"]) is int and receipt["limit"] == 80)
    seen = set(prior)
    selected = []
    screened = Counter()
    for row in plan:
        key = row["task"]
        require(isinstance(key, str) and key.strip() and key not in seen)
        seen.add(key)
        reason = row["status"]
        require(
            reason
            in ("eligible", "unsafe", "incomplete", "no_contrast", "infrastructure")
        )
        screened[reason] += 1
        if reason == "eligible" and len(selected) < 20:
            selected.append(row)
    require(len(selected) == len(trials))
    all_runs, paired, matched = totals(), totals(), totals()
    orders = {k: totals() for k in ("AB", "BA")}
    wins = Counter(gained=0, lost=0, both_pass=0, both_fail=0, excluded=0)
    sessions = set()
    deltas = []
    matches = 0
    no_harm = True
    for i, (t, p) in enumerate(zip(trials, selected, strict=True)):
        for k in ("task", "model", "settings", "brief", "snapshot", "query", "log"):
            require(isinstance(t[k], str) and t[k].strip() and t[k] == p[k])
        require(
            t["model"] == trials[0]["model"] and t["settings"] == trials[0]["settings"]
        )
        require(
            t["sources"] == p["sources"]
            and all(
                isinstance(t["sources"][m], str) and t["sources"][m].strip()
                for m in "AB"
            )
        )
        base, ref = t["base"], t["reference"]
        require(validate(base) == "fail" and validate(ref) == "pass")
        require(
            base["cases"] == ref["cases"]
            and base["passed"] + len(base["failed"]) == ref["passed"]
        )
        rows = t["runs"]
        order = "BAAB" if i % 2 else "ABBA"
        require(isinstance(rows, list) and [r["mode"] for r in rows] == list(order))
        changes = []
        both = False
        reg = 0
        for j in (0, 2):
            pair = {}
            for r in rows[j : j + 2]:
                sid = r["session"]
                require(isinstance(sid, str) and sid.strip() and sid not in sessions)
                sessions.add(sid)
                m = r["mode"]
                require(r["chars"] == p["chars"][m] and type(p["chars"][m]) is int)
                pair[m] = observation(t, r)
                all_runs[m].update(pair[m])
            a, b = pair["A"], pair["B"]
            if a["infra"] or b["infra"]:
                wins["excluded"] += 1
                continue
            delta = b["accepted"] - a["accepted"]
            changes.append(delta)
            reg += b["regressions"] - a["regressions"]
            result = {
                1: "gained",
                -1: "lost",
                0: "both_pass" if a["accepted"] else "both_fail",
            }[delta]
            wins[result] += 1
            for m in "AB":
                paired[m].update(pair[m])
                orders[order[j : j + 2]][m].update(pair[m])
                if result == "both_pass":
                    matched[m].update(pair[m])
                    both = True
        matches += int(both)
        if len(changes) == 2:
            deltas.append(sum(changes))
            no_harm &= sum(changes) >= 0 and reg <= 0
    complete = len(deltas) == 20
    probability = sign_flip(deltas)
    quality = (
        complete
        and probability <= 0.05
        and all(o["B"]["accepted"] > o["A"]["accepted"] for o in orders.values())
        and paired["B"]["regressions"] <= paired["A"]["regressions"]
    )
    savings = (
        complete
        and no_harm
        and matches >= 5
        and all(cheaper(x) for x in [all_runs, matched, *orders.values()])
    )
    return dict(
        screened=screened,
        attempts=len(sessions),
        tasks=len(trials),
        complete_tasks=len(deltas),
        pairs=wins,
        task_deltas=sorted(deltas),
        sign_flip_p=probability,
        all_runs=all_runs,
        paired=paired,
        matched=matched if matches else None,
        matched_tasks=matches,
        by_order=orders,
        quality_signal=quality,
        savings_signal=savings,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                score(json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)),
                sort_keys=True,
            )
        )
    except (OSError, TypeError, ValueError, KeyError, RecursionError):
        parser.error("Invalid independent comparison")
