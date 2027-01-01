"""Compare brief and explicit task descriptions under fixed retrieval."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from history_quality import validate
from lab_acceptance import unique


def require(ok):
    if not ok:
        raise ValueError("Invalid contract experiment")


def measure(row, base, reference, *, allow_empty=False):
    status = row["status"]
    require(
        status in ("infra", "invalid_edit", "graded")
        or (allow_empty and status in ("empty", "invalid_format"))
    )
    usage = row["usage"]
    stats = Counter(
        attempts=1,
        ms=row["ms"],
        accepted=0,
        resolved=0,
        regressed=0,
        partial=0,
        invalid=0,
        infra=0,
    )
    require(type(row["ms"]) is int and row["ms"] >= 0)
    if usage is None:
        require(status == "infra")
        stats["missing_usage"] = 1
    else:
        for k in ("input", "cached", "output"):
            require(type(usage[k]) is int and usage[k] >= 0)
            stats[k] = usage[k]
        require(
            stats["input"] >= stats["cached"] and stats["input"] + stats["output"] > 0
        )
        stats["uncached"] = stats["input"] - stats["cached"]
    if status != "graded":
        require(row.get("result") is None)
        if status != "empty":
            stats["infra" if status == "infra" else "invalid"] = 1
        return stats
    result = row["result"]
    require(validate(result) in ("pass", "fail"))
    require(
        result["cases"] == base["cases"]
        and result["passed"] + len(result["failed"]) == reference["passed"]
    )
    old, new = set(base["failed"]), set(result["failed"])
    stats.update(
        graded=1,
        accepted=int(not new),
        resolved=len(old - new),
        regressed=len(new - old),
        partial=int(bool(new and old - new and not new - old)),
        passed=result["passed"],
        tests=reference["passed"],
    )
    return stats


def summarize(tasks):
    require(isinstance(tasks, list) and tasks)
    seen = set()
    sessions = set()
    groups = {}
    for t in tasks:
        require(isinstance(t, dict))
        for k in (
            "task",
            "snapshot",
            "contract",
            "brief",
            "search",
            "model",
            "settings",
            "origin",
        ):
            require(isinstance(t[k], str) and t[k].strip())
        require(t["task"] not in seen)
        seen.add(t["task"])
        origin = t["origin"]
        require(origin in ("reference", "prior_source", "owner"))
        base, ref = t["base"], t["reference"]
        require(validate(base) == "fail" and validate(ref) == "pass")
        require(
            base["cases"] == ref["cases"]
            and base["passed"] + len(base["failed"]) == ref["passed"]
        )
        group = groups.setdefault(
            origin,
            dict(
                tasks=0,
                A=Counter(),
                B=Counter(),
                pairs=Counter(gained=0, lost=0, both_pass=0, both_fail=0, excluded=0),
                by_order=defaultdict(Counter),
            ),
        )
        group["tasks"] += 1
        rows = t["runs"]
        require(isinstance(rows, list) and len(rows) == 4)
        order = "".join(r["mode"] for r in rows)
        require(order in ("ABBA", "BAAB"))
        for i in (0, 2):
            pair = {}
            for r in rows[i : i + 2]:
                mode = r["mode"]
                session = r["session"]
                require(
                    isinstance(session, str)
                    and session.strip()
                    and session not in sessions
                )
                sessions.add(session)
                for key in ("search", "snapshot", "model", "settings", "brief"):
                    require(r[key] == t[key])
                require(r["contract"] == (t["contract"] if mode == "B" else None))
                pair[mode] = measure(r, base, ref)
                group[mode].update(pair[mode])
            a, b = pair["A"], pair["B"]
            outcome = (
                "excluded"
                if a["infra"] or b["infra"]
                else ("both_fail", "gained", "lost", "both_pass")[
                    2 * a["accepted"] + b["accepted"]
                ]
            )
            group["pairs"][outcome] += 1
            group["by_order"][order[i : i + 2]][outcome] += 1
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                summarize(
                    json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)
                ),
                sort_keys=True,
            )
        )
    except (OSError, TypeError, ValueError, KeyError, RecursionError):
        parser.error("Invalid or incomplete experiment")
