"""Audit the protocol 2 follow-up. Emit numeric outcomes, never the raw answers."""

import argparse
import json
import re
from pathlib import Path

from service_report import aggregate, require, verify
from service_trials import FOLLOWUP, schedule


def diagnostics(events, answer, task):
    """Conservative evidence markers, not a semantic grade of the answer."""
    summary = False
    failures = details = 0
    for event in events:
        if event["type"] != "item.completed":
            continue
        item = event["item"]
        if item["type"] != "command_execution":
            continue
        text = item.get("aggregated_output") or ""
        if not re.search(r"(?m)^Ran \d+ tests? in ", text):
            continue
        if item["exit_code"] == 0:
            summary |= bool(
                re.search(r"(?m)^Ran 160 tests in [^\n]+\s+OK\s*$", text, re.M)
            )
        else:
            failures += 1
            details += bool(
                re.search(r"(?m)^(?:FAIL|ERROR): \S", text)
                and re.search(r"(?m)^FAILED \(", text)
            )
    result = dict(
        test_summary=summary, failed_suites=failures, detailed_failures=details
    )
    if task == "T12":
        result["review_markers"] = bool(
            re.search(r"\breject(?:ed|ing)?\b|\bincorrect\b|\bwrong\b", answer, re.I)
            and re.search(r"\b(?:499|500)\b", answer)
        )
    return result


def summarize(data, checks):
    require(len(checks) == len(data) == 24)
    for row, slot in zip(data, schedule("followup"), strict=True):
        require((row["task"], row["repeat"], row["arm"]) == slot)
        for key in (
            "errors",
            "commands",
            "chars",
            "public",
            "hidden",
            "expected",
            "ms",
        ):
            if key in row:
                require(type(row[key]) is int and row[key] >= 0)
        usage = row["usage"]
        if usage is not None:
            require(set(usage) == {"input", "cached_input", "uncached", "output"})
            require(all(type(v) is int and v >= 0 for v in usage.values()))
            require(usage["input"] == usage["cached_input"] + usage["uncached"])
    report = aggregate(data, "followup")
    # The main-study thresholds are not acceptance criteria for this follow-up.
    del report["criteria"]
    report["protocol"] = 2
    for row, check in zip(report["per_attempt"], checks, strict=True):
        row["diagnostics"] = check
    for task in FOLLOWUP:
        subset = [x for x in report["per_attempt"] if x["task"] == task]
        report["per_task"][task]["quality"] = {}
        for arm in "AB":
            sample = [x for x in subset if x["arm"] == arm]
            require(len(sample) == 3)
            observed = [
                x["diagnostics"] for x in sample if x["diagnostics"] is not None
            ]
            failed = sum(x["failed_suites"] for x in observed)
            detailed = sum(x["detailed_failures"] for x in observed)
            report["per_task"][task]["quality"][arm] = dict(
                attempts=len(sample),
                passed=sum(x["status"] == "passed" for x in sample),
                observed=len(observed),
                summaries=sum(x["test_summary"] for x in observed),
                failed_suites=failed,
                detailed_failures=detailed,
                all_failures_detailed=detailed == failed if failed else None,
                review_markers=sum(x["review_markers"] for x in observed)
                if task == "T12"
                else None,
            )
    return report


def audit(root):
    data = verify(root, "followup")
    checks = []
    for i, row in enumerate(data, 1):
        require(row["settings"]["protocol"] == 2)
        run = root / "followup" / f"{i:02}"
        if row["infrastructure"]:
            checks.append(None)
            continue
        with (run / "events.jsonl").open("rb") as stream:
            checks.append(
                diagnostics(
                    map(json.loads, stream),
                    (run / "answer").read_text("utf8"),
                    row["task"],
                )
            )
    return summarize(data, checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    try:
        result = audit(args.root)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        parser.error("Incomplete or inconsistent follow-up")
    print(json.dumps(result, indent=2, allow_nan=False))
