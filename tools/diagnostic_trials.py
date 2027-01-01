"""Score diagnostic filtering and sequential MCP delivery offline."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

from contract_trials import measure
from history_quality import edit_syntax_error, require, validate
from lab_acceptance import unique


def diagnostic_loss(raw, messages, text):
    """Count missing message occurrences and console locations in sanitized output."""
    from diagnostic_replay import locations

    # Raw is the control even when structured output uses different formatting.
    if text == raw:
        return dict(messages=0, locations=0)
    return dict(
        messages=sum(
            max(0, count - text.count(msg)) for msg, count in Counter(messages).items()
        ),
        locations=(locations(raw) - locations(text)).total(),
    )


def count(n):
    require(type(n) is int and n >= 0)
    return n


def observe(t, r):
    m = r["mode"]
    for key in ("snapshot", "model", "settings", "brief", "source", "log"):
        require(t[key] == r[key])
    status = r["status"]
    require(status in ("infra", "empty", "invalid_edit", "graded"))
    calls = count(r["requests"])
    delivered = count(r["delivered"])
    errors = count(r["errors"])
    require(errors + delivered <= calls)
    if status != "infra":
        require(not errors and delivered == calls)
    n = len(t["sizes"])
    filtering = m == "B" and t["filtered"]
    if m == "C":
        require(delivered < n and (delivered == n - 1 or status == "infra"))
        n = delivered + 1
    elif filtering:
        require(delivered <= 2)
    else:
        require(not delivered and (not calls or status == "infra"))
    require(r["sizes"] == t["sizes"][:n] and all(count(x) > 0 for x in r["sizes"]))
    require(r["view"] == (t["view"] if filtering else t["log"]))
    defect = (
        status == "graded"
        and isinstance(r.get("result"), dict)
        and edit_syntax_error(t["base"], r["result"])
    )
    scored = dict(r, status="invalid_edit", result=None) if defect else r
    stats = measure(
        dict(scored, status="invalid_edit") if status == "empty" else scored,
        t["base"],
        t["reference"],
    )
    if status == "empty":
        stats["invalid"] = 0
    opened = delivered if filtering else 0
    initial = t["short"] if filtering else t["raw"]
    stats.update(
        edit_defect=int(defect),
        empty=int(status == "empty"),
        requests=calls,
        errors=errors,
        source_chars=sum(r["sizes"]),
        initial_chars=initial,
        diagnostic_chars=initial + opened * t["raw"],
        reveals=opened,
        reopened=max(0, opened - 1),
        expanded=int(bool(opened)),
        regressions=int(stats["regressed"] > 0),
    )
    for k in ("messages", "locations"):
        stats["missing_" + k] = t[k] if filtering else 0
        stats["remaining_" + k] = t[k] if filtering and not opened else 0
    return stats


def contrast(pairs):
    control, variant = Counter(), Counter()
    matched = [Counter(), Counter()]
    outcomes = Counter(gained=0, lost=0, both_pass=0, both_fail=0, excluded=0)
    diffs = {k: [] for k in ("ms", "input", "uncached", "output", "diagnostic_chars")}
    for a, b in pairs:
        if a["infra"] or b["infra"]:
            outcomes["excluded"] += 1
            continue
        control.update(a)
        variant.update(b)
        for k, values in diffs.items():
            values.append(b[k] - a[k])
        if a["accepted"] and b["accepted"]:
            outcomes["both_pass"] += 1
            matched[0].update(a)
            matched[1].update(b)
        else:
            outcomes[
                "gained" if b["accepted"] else "lost" if a["accepted"] else "both_fail"
            ] += 1
    return dict(
        control=control,
        variant=variant,
        outcomes=outcomes,
        matched=matched if outcomes["both_pass"] else None,
        median_delta={
            k: median(values) if values else None for k, values in diffs.items()
        },
    )


def score(tasks):
    require(isinstance(tasks, list) and tasks)
    seen = set()
    sessions = set()
    all_runs = {m: Counter() for m in "ABC"}
    groups = {k: [] for k in ("filter", "changed", "fallback", "mcp")}
    for t in tasks:
        for key in (
            "task",
            "snapshot",
            "model",
            "settings",
            "brief",
            "source",
            "log",
            "view",
        ):
            require(isinstance(t[key], str) and t[key].strip())
        require(t["task"] not in seen)
        seen.add(t["task"])
        a, b = t["base"], t["reference"]
        require(validate(a) == "fail" and validate(b) == "pass")
        require(
            a["cases"] == b["cases"] and a["passed"] + len(a["failed"]) == b["passed"]
        )
        sizes = t["sizes"]
        require(
            isinstance(sizes, list)
            and 2 <= len(sizes) <= 4
            and all(count(x) > 0 for x in sizes)
            and sum(sizes) <= 4000
        )
        require(
            type(t["filtered"]) is bool and 0 < count(t["short"]) <= count(t["raw"])
        )
        require(count(t["messages"]) <= len(a["failed"]))
        count(t["locations"])
        if t["filtered"]:
            require(t["view"] != t["log"] and t["short"] < t["raw"])
        else:
            require(
                t["view"] == t["log"]
                and t["short"] == t["raw"]
                and not t["messages"]
                and not t["locations"]
            )
        rows = t["runs"]
        require(isinstance(rows, list) and len(rows) == 6)
        order = [r["mode"] for r in rows]
        require(sorted(order[:3]) == list("ABC") and order[3:] == order[:3][::-1])
        for i in (0, 3):
            triple = {}
            for r in rows[i : i + 3]:
                sid = r["session"]
                require(isinstance(sid, str) and sid.strip() and sid not in sessions)
                sessions.add(sid)
                m = r["mode"]
                stats = observe(t, r)
                triple[m] = stats
                all_runs[m].update(stats)
            ab = triple["A"], triple["B"]
            groups["filter"].append(ab)
            groups["changed" if t["filtered"] else "fallback"].append(ab)
            groups["mcp"].append((triple["A"], triple["C"]))
    return dict(
        tasks=len(tasks),
        filtered_tasks=len(groups["changed"]) // 2,
        all_runs=all_runs,
        **{k: contrast(v) for k, v in groups.items()},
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
        parser.error("Invalid diagnostic comparison")
