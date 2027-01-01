"""Evaluate paired historical checks on the host. Never execute submitted code."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from lab_acceptance import unique

PHASES = {"base_open", "fixed_open", "base_hidden", "fixed_hidden"}


def require(ok):
    if not ok:
        raise ValueError("Invalid evidence")


def patch_allowed(before, after, allowed):
    """Compare host-generated file digest maps, including additions and deletions."""
    require(
        isinstance(before, dict)
        and isinstance(after, dict)
        and isinstance(allowed, list)
    )
    paths = set(before) | set(after) | set(allowed)
    for p in paths:
        require(
            isinstance(p, str)
            and not any(
                part in ("", ".", "..") or part.casefold() == ".git"
                for part in p.split("/")
            )
            and not any(c in p for c in ("\\", ":", "\0"))
        )
    require(len({p.casefold() for p in paths}) == len(paths))
    for m in (before, after):
        require(
            all(
                isinstance(h, str) and re.fullmatch("[a-f0-9]{64}", h)
                for h in m.values()
            )
        )
    changed = {p for p in paths if before.get(p) != after.get(p)}
    return bool(changed) and changed <= set(allowed)


def validate(row):
    require(isinstance(row, dict))
    status = row["status"]
    if status in ("missing", "timeout", "infra"):
        return status
    require(status in ("pass", "fail"))
    for key in ("passed", "skipped", "errors", "code"):
        require(type(row[key]) is int and row[key] >= 0)
    failed = row["failed"]
    require(isinstance(failed, list) and len(failed) == len(set(failed)))
    require(
        all(
            isinstance(x, str) and re.fullmatch("[a-f0-9]{24}", x)
            for x in [row["cases"], *failed]
        )
    )
    require(
        isinstance(row["diagnostic"], list)
        and all(isinstance(x, str) for x in row["diagnostic"])
    )
    require(row["passed"] + len(failed) > 0 and bool(failed) == (status == "fail"))
    if row["code"] != int(bool(failed)) or row["errors"]:
        return "infra"
    if row["skipped"]:
        return "skipped"
    if any(
        x
        in (
            "ImportError",
            "ModuleNotFoundError",
            "Cannot find module",
            "SyntaxError",
            "ConnectionRefusedError",
            "PermissionError",
            "UndefinedTableError",
        )
        for x in row["diagnostic"]
    ):
        return "infra"
    return status


def edit_syntax_error(control, candidate):
    """Only attribute a failed syntax check to an edit with a working control."""
    return (
        validate(control) in ("pass", "fail")
        and candidate.get("status") == "fail"
        and candidate.get("code") in (1, 2)
        and candidate.get("cases") == control["cases"]
        and candidate.get("skipped") == 0
        and candidate.get("diagnostic") == ["SyntaxError"]
        and validate(candidate) == "infra"
        and candidate["passed"] + len(candidate["failed"])
        == control["passed"] + len(control["failed"])
    )


def evaluate(rows):
    require(set(rows) == PHASES)
    statuses = {k: validate(v) for k, v in rows.items()}
    defects = [
        "fixed_" + kind
        for kind in ("open", "hidden")
        if edit_syntax_error(rows["base_" + kind], rows["fixed_" + kind])
    ]
    for key in defects:
        statuses[key] = "edit_defect"
    for problem in ("infra", "timeout", "missing", "skipped"):
        if problem in statuses.values():
            return problem
    if defects:
        return "edit_defect"
    for kind in ("open", "hidden"):
        a, b = [rows[p + "_" + kind] for p in ("base", "fixed")]
        if a["cases"] != b["cases"] or a["passed"] + len(a["failed"]) != b[
            "passed"
        ] + len(b["failed"]):
            return "case_drift"
    if statuses["base_open"] != "pass":
        return "baseline_failed"
    if statuses["fixed_open"] != "pass":
        return "regression"
    if statuses["base_hidden"] != "fail":
        return "not_reproduced"
    if statuses["fixed_hidden"] != "pass":
        return "unresolved"
    return "distinguished"


def report(record):
    results = record["results"]
    require(isinstance(results, dict) and results)
    scopes = record["scopes"]
    require(isinstance(scopes, dict) and set(scopes) == set(results))
    counts = Counter()
    for tid, rows in results.items():
        scope = scopes[tid]
        require(set(scope) == {"before", "after", "allowed"})
        counts[evaluate(rows) if patch_allowed(**scope) else "scope_violation"] += 1
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                report(json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)),
                sort_keys=True,
            )
        )
    except (OSError, TypeError, KeyError, ValueError, RecursionError):
        parser.error("Invalid receipt")
