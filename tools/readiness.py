"""Offline consistency audit of the published ParcelTown trial and §10 measurements."""

import argparse
import json
import math
from pathlib import Path
from statistics import median

from service_report import aggregate
from service_trials import schedule

LIMITS = dict(
    scan_render_s=90, rss_mib=512, html_mib=15, load_ms=3000, half=300, full=300
)
SIZES = (100000, 250000, 500000)


def require(ok):
    if not ok:
        raise ValueError("Incomplete or inconsistent audit input")


def count(x):
    return type(x) is int and x >= 0


def trial(report):
    """Rebuild the 0.9.8 release summary without using private run files."""
    data = []
    attempts = report["per_attempt"]
    plan = schedule("main")
    require(len(attempts) == len(plan))
    for i, (x, (task, rep, arm)) in enumerate(zip(attempts, plan, strict=True), 1):
        require((x["order"], x["task"], x["round"], x["arm"]) == (i, task, rep, arm))
        status = x["status"]
        require(status in ("passed", "scope", "timeout"))
        timeout = status == "timeout"
        usage = x["usage"]
        require(all(count(x[k]) for k in ("ms", "commands", "errors", "chars")))
        if usage is not None:
            require(all(count(n) for n in usage.values()))
            require(usage["input"] == usage["uncached"] + usage["cached_input"])
        else:
            require(timeout)
        if status == "passed":
            require(
                x["public"] == 160
                and x["expected"] == x["hidden"]
                and x["hidden"] in (10, 11, 20, 21, 22)
            )
        elif timeout:
            require(
                x["ms"] >= 420000
                and all(x[k] is None for k in ("public", "expected", "hidden"))
            )
        else:
            require(all(x[k] == 0 for k in ("public", "expected", "hidden")))
        data.append(
            dict(
                x,
                repeat=rep,
                settings=None,
                seed=None,
                inputs=None,
                passed=status == "passed",
                scope=status != "scope",
                infrastructure=timeout,
                exit=124 if timeout else 0,
            )
        )
    rebuilt = aggregate(data, "main")
    require(
        json.dumps(report, sort_keys=True, allow_nan=False)
        == json.dumps(rebuilt, sort_keys=True, allow_nan=False)
    )
    return dict(
        accepted_pairs=rebuilt["usable"],
        missing_usage=sum(x["usage"] is None for x in attempts),
        ungraded=sum(x["status"] == "scope" for x in attempts),
        medians_pct={k: v.get("median") for k, v in rebuilt["changes_pct"].items()},
        criteria=rebuilt["criteria"],
        full_target_proven=all(v is True for v in rebuilt["criteria"].values()),
    )


def budgets(runs):
    require(len(runs) == 3)
    for run in runs:
        require(tuple(row["calls"] for row in run) == SIZES)
    limits = LIMITS.copy()
    filters = {"half", "full"}
    rows_all = [r for run in runs for r in run]
    if any("ready_ms" in r for r in rows_all):
        limits["ready_ms"] = 3000
    if any(
        "closed_half" in r or "closed_full" in r or "half_samples" in r
        for r in rows_all
    ):
        require("ready_ms" in limits)
        filters.update(("closed_half", "closed_full"))
        limits.update(closed_half=300, closed_full=300)
    output = {}
    for size, rows in zip(SIZES, zip(*runs, strict=True), strict=True):
        require(len({r["edge"] for r in rows}) == 1)
        require(
            len({r["u"] for r in rows}) == 1
            and count(rows[0]["u"])
            and rows[0]["u"] > 0
        )
        stats = {}
        for key, limit in limits.items():
            values = []
            observations = []
            for r in rows:
                require(key in r)
                samples = r[key] if key in filters else [r[key]]
                require(len(samples) == (2 if key in filters else 1))
                if "closed_half" in limits and key in filters:
                    raw = r.get(key + "_samples", [])
                    require(len(raw) == 3 and all(count(v) and v > 0 for v in raw))
                    require(samples == [raw[0], median(raw)])
                require(
                    all(
                        type(x) in (float, int) and math.isfinite(x) and x > 0
                        for x in samples
                    )
                )
                values.append(samples[-1])
                if "closed_half" in limits and key in filters:
                    observations.extend(raw)
                else:
                    observations.append(samples[-1])
            stats[key] = dict(
                first=rows[0][key][0] if key in filters else values[0],
                over_limit=sum(v > limit for v in observations),
                observations=len(observations),
                maximum=max(observations),
                median=median(values),
                limit=limit,
                within_median=median(values) <= limit,
            )
        output[size] = stats
    return output


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("benchmark", type=Path)
    p.add_argument("measurements", nargs=3, type=Path)
    args = p.parse_args()
    try:
        summary = trial(json.loads(args.benchmark.read_bytes()))
        scale = budgets(
            [
                [json.loads(line) for line in file.read_bytes().splitlines()]
                for file in args.measurements
            ]
        )
    except (ValueError, OSError, TypeError, KeyError, OverflowError, AttributeError):
        p.error("Audit inputs are missing or inconsistent")
    print(json.dumps(dict(synthetic=summary, scale=scale), indent=2))
