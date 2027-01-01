"""Read-only, alias-only field observations and independently reviewed comparisons."""

import json
import sys
import time
from pathlib import Path

from .analytics import Ledger
from .experiments import measure
from .project_sessions import scoped_ledger
from .projects import directory
from .scanner import ERRORS, roots
from .window_metrics import DAY


def observe(paths, projects, end):
    start = end - 30 * DAY
    mid = start + 15 * DAY
    result = []
    for i, project in enumerate(projects, 1):
        book = scoped_ledger(Ledger, paths, project, start, end, True)
        rows = book.report(book.scope(project))["calls"]
        outside = sum(
            row["project"] != project for items in book.rows.values() for row in items
        )
        issues = {
            k: book.c[k]
            for k in ERRORS + ["cycles", "orphans", "out_of_order"]
            if book.c[k]
        }
        windows = []
        for a, b in ((start, mid), (mid, end)):
            sample = measure(book, project, a, b)
            calls = [r for r in rows if a <= r["timestamp_ms"] < b]
            windows.append(
                dict(
                    **{
                        k: v
                        for k, v in sample.items()
                        if k
                        not in (
                            "models",
                            "distribution",
                            "child_share",
                            "excluded_threads",
                        )
                    },
                    calls=len(calls),
                    children=sum(bool(r["child"]) for r in calls),
                    child_u=sum(r["uncached"] for r in calls if r["child"]),
                    **{
                        k: sum(r[k] for r in calls)
                        for k in ("input", "cached", "uncached", "output")
                    },
                    accepted=None,
                    tokens_per_success=None,
                )
            )
        result.append(
            dict(
                project=f"P{i:02}",
                windows=windows,
                incomplete=bool(book.code or not rows or outside),
                outside_calls=outside,
                issues=issues,
                **{
                    key: book.c[key]
                    for key in (
                        "root_sessions",
                        "descendant_sessions",
                        "files_seen",
                        "files_read",
                        "unknown_headers",
                        "unlinked_sessions",
                    )
                },
            )
        )
        del book
    return dict(
        schema_version=1,
        mode="history",
        days=30,
        end_ms=end,
        projects=result,
        savings_confirmed=False,
    )


# All costs are input plus output. Component costs are disjoint subsets.
COSTS = ("root", "children", "reopen", "reread", "brief", "recover")
COUNTS = (
    "corrections",
    "regressions",
    "missed",
    "decisions",
    "duplicates",
    "checks",
    "unclassified",
)
ACTIONS = ("trim-output", "split-work", "handoff")


def require(condition):
    if not condition:
        raise ValueError


def aggregate(rows):
    totals = {key: sum(row[key] for row in rows) for key in COSTS + COUNTS}
    spent = totals["root"] + totals["children"]
    accepted = sum(row["result"] == "accepted" for row in rows)
    refused = sum(row["result"] == "refused" for row in rows)
    return dict(
        **totals,
        tasks=len(rows),
        accepted=accepted,
        failed=len(rows) - accepted - refused,
        refused=refused,
        refusal_rate=refused / len(rows),
        tokens=spent,
        tokens_per_success=spent / accepted if accepted else None,
    )


def review(data):
    require(isinstance(data, list) and data)
    results = []
    seen = set()
    for item in data:
        require(
            isinstance(item, dict)
            and set(item) == {"project", "action", "pairs", "budget", "planned"}
        )
        p, action, pairs = item["project"], item["action"], item["pairs"]
        require(
            type(p) is int
            and 1 <= p <= 999
            and action in ACTIONS
            and (p, action) not in seen
        )
        seen.add((p, action))
        require(
            isinstance(pairs, list)
            and type(item["planned"]) is int
            and len(pairs) == item["planned"] > 0
        )
        require(type(item["budget"]) is int and item["budget"] > 0)
        losses = 0
        for pair in pairs:
            require(isinstance(pair, dict) and set(pair) == {"control", "rule"})
            for row in pair.values():
                require(
                    isinstance(row, dict)
                    and set(row) == set(COSTS + COUNTS + ("result",))
                )
                require(row["result"] in ("accepted", "failed", "refused"))
                require(
                    all(
                        type(row[k]) is int and 0 <= row[k] < 10**15
                        for k in COSTS + COUNTS
                    )
                )
                require(
                    0 < row["root"]
                    and sum(row[k] for k in COSTS[2:]) <= row["root"] + row["children"]
                )
                require(
                    row["children"]
                    or not any(row[k] for k in ("duplicates", "checks", "unclassified"))
                )
            losses += (
                pair["control"]["result"] == "accepted"
                and pair["rule"]["result"] != "accepted"
            )
        a, b = (aggregate([pair[arm] for pair in pairs]) for arm in ("control", "rule"))
        warnings = [
            k
            for k in ("regressions", "corrections", "missed", "refused")
            if b[k] > a[k]
        ]
        if losses:
            warnings.append("lost_success")
        if a["tokens"] + b["tokens"] > item["budget"]:
            warnings.append("budget_exceeded")
        if not a["accepted"] or not b["accepted"]:
            warnings.append("undefined_cost")
        if action == "split-work" and (a["unclassified"] or b["unclassified"]):
            warnings.append("unclassified")
        results.append(
            dict(
                project=f"P{p:02}",
                action=action,
                control=a,
                rule=b,
                lost_success=losses,
                warnings=warnings,
                budget=item["budget"],
            )
        )
    return dict(
        schema_version=1, mode="review", projects=results, savings_confirmed=False
    )


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items))
    return obj


def run(args):
    try:
        if args.review:
            require(not args.input)
            with Path(args.review).open("rb") as stream:
                payload = stream.read(8_000_001)
            require(len(payload) <= 8_000_000)
            report = review(
                json.loads(payload.decode("utf-8-sig"), object_pairs_hook=unique)
            )
        else:
            projects = [directory(str(Path(p).absolute())) for p in args.project]
            require(None not in projects and len(set(projects)) == len(projects))
            report = observe(roots(args), projects, int(time.time() * 1000))
    except (ValueError, TypeError, OSError, RuntimeError, OverflowError):
        print(
            "Cannot verify study inputs."
            if args.lang == "en"
            else "Не удалось проверить данные исследования.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(report, allow_nan=False))
    return 3 if any(p.get("incomplete") for p in report["projects"]) else 0
