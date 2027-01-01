"""Classify local trial receipts without inspecting prompts or explanations."""

import argparse
import json
from collections import Counter
from pathlib import Path

from context_request import check_response
from contract_trials import measure
from history_quality import require
from lab_acceptance import unique

EMPTY = ("need_context", "no_change", "unsafe_edit", "unknown")
STATUSES = ("graded", "infra", "invalid_edit", "invalid_format", "empty")


def outcome(status, reason, accepted):
    require(status in STATUSES)
    if status == "empty":
        require(reason in EMPTY)
        response = reason
    else:
        require(reason is None)
        response = "edit" if status == "graded" else status
    require(not accepted or status == "graded")
    tests = ("passed" if accepted else "failed") if status == "graded" else "not_run"
    return response, tests


def requested(row):
    single = "context_request" in row
    if "context_requests" in row:
        items = row["context_requests"]
        require(not single and isinstance(items, list) and 1 <= len(items) <= 2)
        return items
    return [row["context_request"]] if single else []


def trial(row, base, reference, *, view=None):
    status = row["status"]
    reason = row.get("empty_reason", "unknown" if status == "empty" else None)
    stats = measure(row, base, reference, allow_empty=True)
    response, tests = outcome(status, reason, stats["accepted"])
    stats.update(empty=int(status == "empty"))
    stats["response_" + response] = 1
    stats["tests_" + tests] = 1
    requests = requested(row)
    require(not requests or response == "need_context")
    if response == "need_context":
        if not requests:
            stats["request_missing"] = 1
        for request in requests:
            if view is None:
                code = "unchecked"
            else:
                code = check_response(view, dict(row, context_request=request)).code
            stats["request_" + code] += 1
    return stats


def flag(row, key, default=None):
    value = row.get(key, default)
    require(type(value) is int and value in (0, 1))
    return value


def summarize(rows, annotations=None):
    """Recount per-attempt stats, optionally with a separate reviewed mapping."""
    require(isinstance(rows, dict) and rows)
    annotations = {} if annotations is None else annotations
    require(isinstance(annotations, dict) and annotations.keys() <= rows.keys())
    responses, tests, costs = Counter(), Counter(), Counter()
    missing = reviewed = 0
    for key, row in rows.items():
        require(isinstance(key, str) and key.strip() and isinstance(row, dict))
        require(flag(row, "attempts") == 1)
        states = [s for s in ("empty", "infra", "invalid", "graded") if flag(row, s, 0)]
        require(len(states) == 1)
        status = states[0]
        if status == "invalid":
            status = "invalid_edit"
        recorded = [k for k in row if k.startswith("response_")]
        require(len(recorded) <= 1)
        if recorded:
            require(flag(row, recorded[0]))
            label = recorded[0].removeprefix("response_")
            if status == "invalid_edit" and label == "invalid_format":
                status = label
        reason = "unknown" if status == "empty" else None
        if recorded and status == "empty":
            reason = label
        response, test = outcome(status, reason, flag(row, "accepted"))
        require(not recorded or recorded == ["response_" + response])
        for field in row:
            if field.startswith("tests_"):
                require(field == "tests_" + test and flag(row, field))
        if key in annotations:
            require(response == "unknown" and annotations[key] in EMPTY[:-1])
            response = annotations[key]
            reviewed += 1
        responses[response] += 1
        tests[test] += 1
        if flag(row, "missing_usage", 0):
            require(status == "infra" and "uncached" not in row)
            missing += 1
        else:
            value = row["uncached"]
            require(type(value) is int and value >= 0)
            costs[response] += value
    return dict(
        attempts=len(rows),
        reviewed=reviewed,
        responses=responses,
        tests=tests,
        uncached=costs,
        missing_usage=missing,
    )


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                summarize(read(args.rows), read(args.review) if args.review else None),
                sort_keys=True,
            )
        )
    except (OSError, TypeError, ValueError, KeyError, RecursionError):
        parser.error("Invalid trial outcomes")
