"""Check release evidence without copying local test logs into Actions."""

import json
import re
import sys
from pathlib import Path

from acceptance import cases


def require(condition):
    if not condition:
        raise ValueError("Incomplete or incompatible release evidence")


def verify(tag, report, review):
    require(isinstance(report, dict) and set(report["cases"]) == set(cases()))
    require(
        report["tests"].get("passed", 0) > 0
        and not any(report["tests"].get(k) for k in ("error", "failure"))
    )
    for key, (mode, _) in cases().items():
        allowed = {"passed"} if mode == "auto" else {"pending_" + mode}
        require(report["cases"][key] in allowed | {"skipped"})
    if re.fullmatch(r"v\d+\.\d+\.\d+-rc\.[1-9]\d*", tag):
        return "candidate"
    require(re.fullmatch(r"v\d+\.\d+\.\d+", tag))
    require(
        isinstance(review, dict)
        and review["tag"] == tag
        and review["open_blockers"] == []
    )
    required = {key for key, value in report["cases"].items() if value != "passed"}
    required.update(
        ("accessibility", "installation", "product", "privacy", "performance")
    )
    if report["tests"].get("skipped"):
        required.add("skipped_tests")
    require(isinstance(review["decisions"], dict))
    for key in required:
        item = review["decisions"][key]
        require(item["outcome"] in ("verified", "owner_accepted_risk"))
        require(isinstance(item["evidence"], str) and item["evidence"].strip())
        if item["outcome"] == "owner_accepted_risk":
            require(isinstance(item["risk"], str) and item["risk"].strip())
    return "stable"


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def main(tag, summary, decision):
    try:
        report = json.loads(summary.read_bytes(), object_pairs_hook=unique)
        review = (
            json.loads(decision.read_bytes(), object_pairs_hook=unique)
            if decision.is_file()
            else None
        )
        print(verify(tag, report, review))
    except (ValueError, OSError, KeyError, TypeError, AttributeError, RecursionError):
        print(
            "Release blocked. Review acceptance evidence and open defects.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3])))
