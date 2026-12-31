"""Compare matched test runs without exposing case names, values or traces."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from lab_acceptance import unique

FIELDS = ("site", "kind", "expected", "actual")


def require(ok):
    if not ok:
        raise ValueError("Invalid failure comparison")


def diagnostic(message):
    """Best-effort Jest/pytest extraction. Keep these fields local."""
    require(isinstance(message, str))
    result = {}
    location = re.search(r"([^\s/\\():]+\.(?:[jt]sx?|py):\d+(?::\d+)?)\b", message)
    if location:
        result["site"] = location[1]
    kind = re.search(
        r"expect\([^\n]*?\)\.(\w+)\(|\b([A-Za-z_]\w*(?:Error|Exception))\b", message
    )
    if kind:
        result["kind"] = kind[1] or kind[2]
    for key, label in (("expected", "Expected"), ("actual", "Received")):
        match = re.search(rf"(?m)^{label}:[ \t]*(\S[^\r\n]*)", message)
        if match:
            result[key] = match[1]
    return result


def check_run(run):
    require(isinstance(run, dict))
    for key in ("snapshot", "suite", "environment"):
        require(isinstance(run[key], str) and run[key].strip())
    require(run["complete"] is True and type(run["code"]) is int)
    cases = run["cases"]
    require(isinstance(cases, dict) and cases)
    for name, outcome in cases.items():
        require(isinstance(name, str) and name.strip())
        if outcome == "pass":
            continue
        require(isinstance(outcome, dict) and set(outcome) <= set(FIELDS))
        require(all(isinstance(v, str) and v.strip() for v in outcome.values()))
    require(run["code"] == int(any(v != "pass" for v in cases.values())))
    return cases


def compare_suite(bundle):
    before, after, reference = [bundle[k] for k in ("before", "after", "reference")]
    a, b, c = map(check_run, (before, after, reference))
    require(a.keys() == b.keys() == c.keys())
    require(
        all(
            before[k] == after[k] == reference[k]
            for k in ("snapshot", "suite", "environment")
        )
    )
    require(reference["code"] == 0)
    stats = Counter(
        total=len(a),
        before_passed=0,
        after_passed=0,
        resolved=0,
        regressed=0,
        persistent=0,
        changed=0,
        same_observed=0,
        unknown=0,
    )
    for name, old in a.items():
        new = b[name]
        stats["before_passed"] += int(old == "pass")
        stats["after_passed"] += int(new == "pass")
        if old == "pass":
            stats["regressed"] += int(new != "pass")
        elif new == "pass":
            stats["resolved"] += 1
        else:
            stats["persistent"] += 1
            common = old.keys() & new.keys()
            changed = False
            for field in FIELDS:
                if field in common and old[field] != new[field]:
                    stats[field + "_changed"] += 1
                    changed = True
            if changed:
                stats["changed"] += 1
            elif "site" in common and "kind" in common and old.keys() == new.keys():
                stats["same_observed"] += 1
            else:
                stats["unknown"] += 1
    return dict(stats)


def compare(record):
    require(isinstance(record, dict) and set(record) <= {"primary", "properties"})
    primary = record["primary"]
    tests = compare_suite(primary)
    require(tests["before_passed"] < tests["total"])
    properties = record.get("properties", {})
    require(isinstance(properties, dict))
    separate = Counter(groups=len(properties), gained=0, lost=0, mixed=0, unchanged=0)
    seen = {(primary["before"]["suite"], i) for i in primary["before"]["cases"]}
    for name, bundle in properties.items():
        require(isinstance(name, str) and name.strip())
        detail = compare_suite(bundle)
        for phase in ("before", "after", "reference"):
            for key in ("snapshot", "environment"):
                require(bundle[phase][key] == primary[phase][key])
        ids = {(bundle["before"]["suite"], i) for i in bundle["before"]["cases"]}
        require(not ids & seen)
        seen.update(ids)
        acquired = detail["resolved"] > 0
        lost = detail["regressed"] > 0
        category = ("unchanged", "gained", "lost", "mixed")[acquired + 2 * lost]
        separate[category] += 1
        for field in (
            "total",
            "resolved",
            "regressed",
            "before_passed",
            "after_passed",
        ):
            separate[field] += detail[field]
    gain = tests["resolved"] + separate["resolved"]
    loss = tests["regressed"] + separate["regressed"]
    accepted = tests["after_passed"] == tests["total"]
    if loss:
        state = "mixed" if gain else "regressed"
    elif accepted:
        state = "accepted"
    elif gain:
        state = "partial"
    elif tests["changed"]:
        state = "changed_failure"
    elif tests["unknown"]:
        state = "inconclusive"
    else:
        state = "unchanged"
    return dict(
        primary_passed=accepted, state=state, primary=tests, properties=dict(separate)
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                compare(
                    json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)
                ),
                sort_keys=True,
            )
        )
    except (OSError, TypeError, ValueError, KeyError, RecursionError):
        parser.error("Invalid or incomplete evidence")
