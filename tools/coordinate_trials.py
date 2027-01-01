"""Score one frozen panel of single-call diagnostic retrieval trials."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

from context_request import read
from history_quality import require, validate
from live_context import compare, observe


def score(panel):
    tasks = panel["tasks"]
    pilot = panel["stage"] == "pilot"
    require(pilot or panel["stage"] == "reserve")
    require(isinstance(tasks, list))
    require(len(tasks) == 12 if pilot else len(tasks) <= 16)
    expected = panel["eligible"]
    require(isinstance(expected, list) and expected == [t["task"] for t in tasks])
    require(all(isinstance(k, str) and k.strip() for k in expected))
    require(expected == sorted(set(expected)))
    excluded = panel["excluded"]
    require(type(excluded) is int and excluded == (0 if pilot else 16 - len(tasks)))
    if not tasks:
        return dict(tasks=0, excluded=excluded, calls=0, quality=False, savings=False)
    seen = set()
    totals = {m: Counter() for m in "AB"}
    times = {m: [] for m in "AB"}
    pairs = []
    solved = Counter()
    controls = additions = 0
    by_delivery = {"window": Counter(), "fallback": Counter()}
    for i, t in enumerate(tasks):
        require(type(t["control"]) is bool)
        controls += t["control"]
        a, b = t["base"], t["reference"]
        require(validate(a) == "fail" and validate(b) == "pass")
        require(
            a["cases"] == b["cases"] and a["passed"] + len(a["failed"]) == b["passed"]
        )
        runs = t["runs"]
        require(isinstance(runs, list) and len(runs) == 4)
        require([r["mode"] for r in runs] == list("BAAB" if i % 2 else "ABBA"))
        sources = {}
        passed = set()
        for offset in (0, 2):
            group = {}
            for r in runs[offset : offset + 2]:
                m = r["mode"]
                require(type(r["added"]) is bool and (m == "B" or not r["added"]))
                require(isinstance(r["source"], str) and r["source"].strip())
                source = (r["source"], r["initial"], r["added"])
                require(sources.setdefault(m, source) == source)
                # Both arms deliver their entire budget in the first call.
                stats = observe(r, t, seen, single_call=True)
                require(stats["calls"] == 1 and not stats["requested"])
                group[m] = stats
                totals[m].update(stats)
                times[m].append(stats["ms"])
                if stats["accepted"]:
                    passed.add(m)
            pairs.append(
                (
                    t["task"],
                    t["control"],
                    runs[offset]["mode"] == "B",
                    group["A"],
                    group["B"],
                )
            )
        if sources["B"][2]:
            additions += 1
        else:
            require(sources["A"] == sources["B"])
        # Identical prompts can still produce discordant answers.
        strata = by_delivery["window" if sources["B"][2] else "fallback"]
        for _, _, _, base, variant in pairs[-2:]:
            if base["infra"] or variant["infra"]:
                strata["excluded"] += 1
            else:
                delta = variant["accepted"] - base["accepted"]
                strata[{1: "gain", 0: "tie", -1: "loss"}[delta]] += 1
        solved.update(passed)
    require(controls == (2 if pilot else 0))
    comparison = compare(
        pairs, dict(base=totals["A"], variant=totals["B"]), expected_tasks=len(tasks)
    )
    return dict(
        tasks=len(tasks),
        excluded=excluded,
        calls=len(seen),
        with_window=additions,
        by_delivery=by_delivery,
        totals=totals,
        solved_tasks=solved,
        median_ms={m: median(v) for m, v in times.items()},
        **comparison,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("panel")
    try:
        print(json.dumps(score(read(Path(parser.parse_args().panel))), sort_keys=True))
    except (TypeError, KeyError, ValueError, OSError, RecursionError, AttributeError):
        parser.error("Invalid single-call panel")
