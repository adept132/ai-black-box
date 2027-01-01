"""Score two reversed pairs of fixed and on-demand search per task, offline."""

import argparse
import json
from collections import Counter
from pathlib import Path

from contract_trials import measure
from history_quality import require, validate
from lab_acceptance import unique


def nonnegative(value):
    return type(value) is int and value >= 0


def observe(row, task):
    mode = row["mode"]
    for key in ("snapshot", "brief", "model", "settings", "search"):
        require(row[key] == task[key])
    require(type(row["cap"]) is int and row["cap"] == 4000)
    sizes = row["sizes"]
    require(
        isinstance(sizes, list) and sizes and all(nonnegative(n) and n for n in sizes)
    )
    require(sum(sizes) <= 4000)
    calls, errors = row["requests"], row["errors"]
    require(nonnegative(calls) and nonnegative(errors) and errors <= calls)
    if mode == "A":
        require(len(sizes) <= 5 and calls == 0)
    else:
        require(len(sizes) <= 4 and len(sizes) - 1 <= calls - errors)
    status = row["status"]
    require(status in ("infra", "empty", "invalid_edit", "graded"))
    if status != "infra" and mode == "B":
        require(calls == len(sizes) - 1 and not errors)
    require(type(row["wrong_subsystem"]) is bool and type(row["hit"]) is bool)
    require(not row["wrong_subsystem"] or status in ("invalid_edit", "graded"))
    missing = row["ms"] is None
    require(not missing or status == "infra")
    stats = measure(
        dict(
            row,
            ms=0 if missing else row["ms"],
            status="invalid_edit" if status == "empty" else status,
        ),
        task["base"],
        task["reference"],
    )
    if status == "empty":
        stats["invalid"] = 0
    stats.update(
        empty=int(status == "empty"),
        wrong_subsystem=int(row["wrong_subsystem"]),
        regressions=int(stats["regressed"] > 0),
        chars=sum(sizes),
        fragments=len(sizes),
        requests=calls,
        errors=errors,
        tool_failures=int(errors > 0),
        hit=int(row["hit"]),
        missing_ms=int(missing),
    )
    return stats


def score(tasks):
    require(isinstance(tasks, list) and tasks)
    seen = set()
    sessions = set()

    def totals():
        return {m: Counter() for m in "AB"}

    all_runs, paired, matched = totals(), totals(), totals()
    pairs = Counter(gained=0, lost=0, both_pass=0, both_fail=0, excluded=0)
    orders = {order: Counter() for order in ("AB", "BA")}
    outcomes = Counter()
    for t in tasks:
        for key in ("task", "snapshot", "brief", "model", "settings", "search"):
            require(isinstance(t[key], str) and t[key].strip())
        require(t["task"] not in seen)
        seen.add(t["task"])
        base, ref = t["base"], t["reference"]
        require(validate(base) == "fail" and validate(ref) == "pass")
        require(
            base["cases"] == ref["cases"]
            and base["passed"] + len(base["failed"]) == ref["passed"]
        )
        rows = t["runs"]
        require(isinstance(rows, list) and len(rows) == 4)
        require(all(r["mode"] in ("A", "B") for r in rows))
        order = "".join(r["mode"] for r in rows)
        require(order in ("ABBA", "BAAB"))
        deltas = []
        traces = {}
        for i in (0, 2):
            pair = {}
            for row in rows[i : i + 2]:
                session = row["session"]
                require(
                    isinstance(session, str)
                    and session.strip()
                    and session not in sessions
                )
                sessions.add(session)
                m = row["mode"]
                stats = observe(row, t)
                if m in traces:
                    left, right = sorted(
                        (traces[m], row), key=lambda r: len(r["sizes"])
                    )
                    n = len(left["sizes"])
                    require(left["sizes"] == right["sizes"][:n])
                    require(not left["hit"] or right["hit"])
                    if n == len(right["sizes"]):
                        require(left["hit"] == right["hit"])
                    else:
                        require(m == "B")
                traces[m] = row
                all_runs[m].update(stats)
                pair[m] = stats
            a, b = pair["A"], pair["B"]
            if a["infra"] or b["infra"]:
                result = "excluded"
            else:
                delta = b["accepted"] - a["accepted"]
                deltas.append(delta)
                result = {
                    1: "gained",
                    -1: "lost",
                    0: "both_pass" if a["accepted"] else "both_fail",
                }[delta]
                for m in "AB":
                    paired[m].update(pair[m])
                    if result == "both_pass":
                        matched[m].update(pair[m])
            pairs[result] += 1
            orders[order[i : i + 2]][result] += 1
        if len(deltas) < 2:
            outcomes["incomplete"] += 1
        else:
            outcomes[
                "better" if sum(deltas) > 0 else "worse" if sum(deltas) < 0 else "tie"
            ] += 1
    return dict(
        tasks=len(tasks),
        all_runs=all_runs,
        paired=paired,
        matched=matched if pairs["both_pass"] else None,
        pairs=pairs,
        by_order=orders,
        task_outcomes=outcomes,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                score(json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)),
                sort_keys=True,
            )
        )
    except (OSError, TypeError, ValueError, KeyError, RecursionError):
        parser.error("Invalid search comparison")
