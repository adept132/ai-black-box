"""Aggregate preregistered holdout comparisons without printing trial data."""

import argparse
import json
from collections import Counter
from pathlib import Path

from contract_trials import measure, require, summarize
from lab_acceptance import unique


def score(data):
    tasks = data["trials"]
    plan = data["plan"]
    require(isinstance(tasks, list) and isinstance(plan, list) and plan)
    expected = {}
    exclusions = Counter()
    retrieval = Counter()
    for item in plan:
        key = item["task"]
        require(isinstance(key, str) and key.strip() and key not in expected)
        require(item["split"] == "holdout" and item["order"] in ("ABBA", "BAAB"))
        expected[key] = item
        reason = item["status"]
        require(
            reason
            in ("eligible", "unsafe", "infrastructure", "no_contrast", "incomplete")
        )
        if reason != "eligible":
            exclusions[reason] += 1
        for k in ("single", "multiple"):
            require(type(item[k]) is bool)
            retrieval[k] += int(item[k])
        retrieval["gained"] += int(item["multiple"] and not item["single"])
        retrieval["lost"] += int(item["single"] and not item["multiple"])
    require(type(data["budget"]) is int and 4 * len(tasks) <= data["budget"])
    require(
        {t["task"] for t in tasks}
        == {k for k, v in expected.items() if v["status"] == "eligible"}
    )
    result = dict(
        screened=len(plan),
        excluded=exclusions,
        retrieval=retrieval,
        attempts=4 * len(tasks),
    )
    if not tasks:
        return result
    require(all(t["origin"] == "prior_source" for t in tasks))
    summary = summarize(tasks)["prior_source"]
    shared = ("model", "settings", "contract")
    require(len({tuple(t[k] for k in shared) for t in tasks}) == 1)
    matched = dict(A=Counter(), B=Counter())
    changes = []
    incomplete = 0
    for t in tasks:
        p = expected[t["task"]]
        require(all(t[k] == p[k] for k in ("brief", "snapshot", "search", *shared)))
        rows = t["runs"]
        require("".join(r["mode"] for r in rows) == p["order"])
        delta = 0
        complete = True
        for i in (0, 2):
            pair = {
                r["mode"]: measure(r, t["base"], t["reference"])
                for r in rows[i : i + 2]
            }
            if any(a["infra"] for a in pair.values()):
                complete = False
            delta += pair["B"]["accepted"] - pair["A"]["accepted"]
            if all(a["accepted"] for a in pair.values()):
                for mode, a in pair.items():
                    matched[mode].update(
                        {
                            k: a[k]
                            for k in ("input", "cached", "uncached", "output", "ms")
                        }
                    )
        if complete:
            changes.append(delta)
        else:
            incomplete += 1
    # Treat the task as the unit. Enumerate sign flips by convolution, not by session.
    dist = Counter({0: 1})
    for change in changes:
        new = Counter()
        for value, count in dist.items():
            new[value + change] += count
            new[value - change] += count
        dist = new
    tail = sum(n for x, n in dist.items() if abs(x) >= abs(sum(changes)))
    result.update(
        summary,
        matched=matched if summary["pairs"]["both_pass"] else None,
        complete_tasks=len(changes),
        incomplete_tasks=incomplete,
        task_deltas=sorted(changes),
        sign_flip_p=tail / sum(dist.values()) if changes else None,
    )
    return result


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
        parser.error("Invalid holdout comparison")
