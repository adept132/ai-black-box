"""Aggregate numeric trial results. Exclude incomplete pairs from cost comparisons."""

import json
from pathlib import Path
from statistics import median

from service_trials import MAIN, schedule

LOG = "Filter locally for the requested events before reading any large output. Aggregate locally and show only relevant rows. Expand only to verify."
LOOKUP = "Locate relevant symbols with a targeted search first. Read only matching definitions and call sites, expanding as needed to verify."
TEST = "Filter test output locally to the failing assertions and final summary. Preserve exit codes and expand on failure."
ADVICE = {
    k: tip
    for k, tip in zip(
        MAIN,
        (
            LOG,
            TEST,
            LOOKUP,
            LOOKUP,
            LOOKUP,
            LOOKUP,
            LOOKUP,
            LOG,
            LOG,
            LOOKUP,
            "Partition the two work packages by file. Share the verification run. Preserve both qualified names in a short handoff.",
            LOOKUP,
        ),
        strict=True,
    )
}


def rows(root, phase):
    folder = root / phase
    plan = schedule(phase)
    manifest = json.loads((folder / "plan.json").read_bytes())
    if [tuple(row) for row in manifest["plan"]] != plan or (
        phase != "calibration" and manifest["advice"] != ADVICE
    ):
        raise ValueError("Plan changed")
    result = []
    for i, slot in enumerate(plan, 1):
        x = json.loads((folder / f"{i:02}" / "result.json").read_bytes())
        if (x["task"], x["repeat"], x["arm"]) != slot or x["settings"] != manifest[
            "settings"
        ]:
            raise ValueError("Configuration mismatch")
        result.append(x)
    return result


def spread(values):
    known = [x for x in values if x is not None]
    if not known:
        return dict(n=0)
    return dict(
        n=len(known),
        median=round(median(known), 2),
        low=round(min(known), 2),
        high=round(max(known), 2),
    )


def compare(data):
    if len(data) % 2:
        raise ValueError("Incomplete block")
    matched = errors = regressions = improved = 0
    pairs = []
    for i in range(0, len(data), 2):
        first, second = data[i : i + 2]
        a, b = sorted((first, second), key=lambda x: x["arm"])
        if (a["arm"], b["arm"]) != ("A", "B") or any(
            a[k] != b[k] for k in ("task", "repeat", "settings", "inputs", "seed")
        ):
            raise ValueError("Mismatched pair")
        p = dict(
            task=a["task"],
            repeat=a["repeat"],
            order=first["arm"] + second["arm"],
            baseline=a["passed"],
            advice=b["passed"],
        )
        pairs.append(p)
        if a["infrastructure"] or b["infrastructure"]:
            errors += 1
            p["excluded"] = "infrastructure"
            continue
        matched += 1
        if not (a["passed"] and b["passed"]):
            regressions += a["passed"] and not b["passed"]
            improved += b["passed"] and not a["passed"]
            p["excluded"] = "quality"
            continue

        def metrics(x):
            return dict(x["usage"], **{k: x[k] for k in ("ms", "commands", "chars")})

        left, right = metrics(a), metrics(b)
        p["change"] = {
            k: 100 * (right[k] - v) / v if v else None for k, v in left.items()
        }
    valid = [p for p in pairs if "change" in p]
    summary = {}
    for key in (
        "uncached",
        "input",
        "output",
        "cached_input",
        "ms",
        "commands",
        "chars",
    ):
        summary[key] = spread(p["change"][key] for p in valid)
    arms = {}
    for arm in "AB":
        sample = [x for x in data if x["arm"] == arm]
        arms[arm] = dict(
            attempts=len(sample),
            passed=sum(x["passed"] for x in sample),
            failed_cli=sum(
                x["infrastructure"] and not x.get("grader_error") for x in sample
            ),
            failed_grader=sum(bool(x.get("grader_error")) for x in sample),
            reconnect_events=sum(x.get("errors", 0) for x in sample),
            elapsed_ms=sum(x["ms"] for x in sample),
        )
    return dict(
        pairs=pairs,
        arms=arms,
        measured=matched,
        usable=len(valid),
        infrastructure_pairs=errors,
        regressions=regressions,
        improvements=improved,
        changes_pct=summary,
    )


def pilot_ready(result):
    return (
        result["measured"] >= 6
        and result["regressions"] == 0
        and len({p["task"] for p in result["pairs"] if "change" in p}) == 4
    )


def authorize(root, phase, settings):
    previous = rows(root, "calibration" if phase == "pilot" else "pilot")
    if previous[0]["settings"] != settings:
        raise ValueError("Settings changed")
    if phase == "pilot" and not any(x["passed"] for x in previous):
        raise ValueError("Calibration incomplete")
    if phase == "main" and not pilot_ready(compare(previous)):
        raise ValueError("Pilot gate closed")


if __name__ == "__main__":
    import sys

    print(json.dumps(compare(rows(Path(sys.argv[1]), sys.argv[2])), indent=2))
