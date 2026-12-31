"""Compare a test selection with full baseline and fixed controls."""

import argparse
import json
from collections import Counter
from pathlib import Path

from lab_acceptance import unique


def check(ok):
    if not ok:
        raise ValueError("Invalid run")


def validate(row):
    if not isinstance(row, dict):
        raise ValueError
    status = row["status"]
    if status in ("missing", "timeout"):
        return None
    check(status in ("infra", "pass", "fail"))
    for key in ("passed", "skipped", "errors", "ms"):
        check(type(row[key]) is int and row[key] >= 0)
    check(type(row["code"]) is int)
    failed = row["failed"]
    check(
        isinstance(failed, list)
        and all(isinstance(x, str) and x for x in failed)
        and len(set(failed)) == len(failed)
    )
    if row["errors"]:
        return None
    if not failed and not row["passed"]:
        return "empty" if row["code"] in (0, 5) else None
    if (
        status == "infra"
        or row["code"] != int(bool(failed))
        or (status == "fail") != bool(failed)
    ):
        return None
    return set(failed)


def classify(group):
    full, selection, fixed = [
        group[k] for k in ("base_hidden", "select_hidden", "fixed_hidden")
    ]
    failed, found, control = map(validate, (full, selection, fixed))
    if (
        not isinstance(failed, set)
        or not failed
        or control != set()
        or full["skipped"]
        or fixed["skipped"]
    ):
        return "invalid_control"
    if (
        not full.get("cases")
        or full["cases"] != fixed["cases"]
        or full["passed"] + len(failed) != fixed["passed"]
    ):
        return "invalid_control"
    if found is None:
        return "infra"
    if found == "empty":
        return "empty"
    n = selection["passed"] + len(found)
    if not found <= failed or selection["passed"] > full["passed"]:
        return "drift"
    if n == fixed["passed"]:
        return "unchanged" if selection.get("cases") == full["cases"] else "drift"
    if not found:
        return "miss"
    return "partial" if found != failed else "all_failures"


def summarize(groups):
    check(isinstance(groups, dict) and groups)
    totals = Counter()
    statuses = Counter()
    for group in groups.values():
        status = classify(group)
        statuses[status] += 1
        if status not in ("unchanged", "miss", "partial", "all_failures"):
            continue
        full = group["base_hidden"]
        selection = group["select_hidden"]
        for k, v in (("full", full), ("selected", selection)):
            totals[k + "_tests"] += v["passed"] + len(v["failed"])
            totals[k + "_failures"] += len(v["failed"])
            totals[k + "_ms"] += v["ms"]
    return dict(statuses=dict(statuses), paired=dict(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                summarize(
                    json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)[
                        "results"
                    ]
                ),
                sort_keys=True,
            )
        )
    except (TypeError, OSError, ValueError, KeyError, RecursionError):
        parser.error("Invalid paired runs")
