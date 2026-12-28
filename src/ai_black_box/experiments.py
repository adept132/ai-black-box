"""One project-scoped experiment with an immutable baseline."""

import json
from collections import Counter, defaultdict
from statistics import median

from filelock import FileLock

from .actions import (
    RULES,
    WEEK,
    applicable,
    atomic,
    block,
    digest,
    has_override,
    read,
    snapshot,
    source_key,
    storage,
    write,
)
from .analytics import Ledger
from .projects import SCOPE_VERSION


def measure(book, project, start, end):
    scope = book.scope(project)
    report = book.report(scope)
    completed = set()
    for node in scope:
        for rec in scope[node]:
            task = rec["task"]
            root = book.root[node]
            done = book.done.get((root, task))
            if task and done and start <= done < end:
                completed.add((root, task))
    groups = defaultdict(list)
    missing = 0
    for x in report["calls"]:
        if not start <= x["timestamp_ms"] < end:
            continue
        if x["task_alias"]:
            groups[x["task_alias"]].append(x)
        else:
            missing += 1
    keys = {
        (book.root[node], r["task"])
        for node in scope
        for r in scope[node]
        if r["task"] and r["time"] < start
    }
    # A split task cannot represent a completed project outcome.
    keys.update(
        (book.root[node], r["task"])
        for node, items in book.rows.items()
        for r in items
        if r["project"] != project and r["task"]
    )
    valid = {
        book.tasks[k]
        for k in completed - keys
        if k in book.tasks and book.started.get(k, start) >= start
    }
    tasks = [
        v
        for k, v in groups.items()
        if k in valid and all(start <= x["timestamp_ms"] < end for x in v)
    ]
    rows = [x for t in tasks for x in t]
    eligible = [
        x
        for x in rows
        if x["new_turn"] is False and not x["compacted"] and not x["has_image"]
    ]

    def typical(k):
        return median(sum(x[k] for x in v) for v in tasks) if tasks else None

    total = sum(x["uncached"] for x in rows)
    return dict(
        tasks=len(tasks),
        excluded_tasks=len(groups) - len(tasks),
        missing_calls=missing,
        large=sum("large_tool" in x["flags"] for x in eligible),
        eligible=len(eligible),
        compactions=sum(x["class"] == "B" for x in rows),
        median_u=typical("uncached"),
        median_output=typical("output"),
        child_share=sum(x["uncached"] for x in rows if x["child"]) / total
        if total
        else None,
        models=dict(Counter(x["model"] for x in rows).most_common(8)),
        coverage=book.c["files_read"] / max(1, book.c["files_seen"]),
        excluded_threads=len(book.parents) - len(scope),
        partial=bool(book.code),
    )


def value(a, x):
    if a == "trim-output":
        return 100 * x["large"] / x["eligible"] if x["eligible"] else None
    if a == "checkpoints":
        return 100 * x["compactions"] / x["tasks"] if x["tasks"] else None
    return x["median_u"]


def compare(action, before, after, elapsed, quality):
    a, b = value(action, before), value(action, after)
    delta = b - a if a is not None and b is not None else None
    result = dict(
        before=before,
        after=after,
        baseline=a,
        observed=b,
        delta=delta,
        relative_pct=100 * delta / a if a and delta is not None else None,
        quality=quality,
        remaining_ms=max(0, WEEK - elapsed),
    )
    if action == "trim-output":
        result["delta_pp"] = delta
    if elapsed < WEEK:
        status = "observing"
    elif (
        delta is None
        or before.get("partial")
        or after.get("partial")
        or any(
            x["tasks"] < 10 or (action == "trim-output" and x["eligible"] < 10)
            for x in (before, after)
        )
        or abs(before.get("coverage", 1) - after.get("coverage", 1)) > 0.10000001
    ):
        status = "insufficient"
    elif quality == "worse":
        status = "quality_warning"
    else:
        status = "increased" if delta > 0 else "decreased" if delta < 0 else "unchanged"
    return dict(status=status, **result)


def summary(e):
    return dict(
        experiment_id=e["id"],
        action=e["action"],
        status=e["status"],
        start=e["start"],
        due=e["start"] + WEEK,
        manual=e["manual"],
    )


def recover(e, project, folder):
    if e["status"] != "pending":
        return
    _, _, current = snapshot(project)
    if current == e["written"]:
        e["status"] = "active"
    elif current == e["original"]:
        e["status"] = "interrupted"
    else:
        e["status"] = "recovery_required"
    write(folder, e)


def revert(e, project, folder, now, respond):
    if e["status"] == "cancelled":
        return respond("cancelled", summary(e))
    if e["status"] not in ("active", "finished"):
        return respond("conflict")
    if not e["manual"]:
        target, raw, current = snapshot(project)
        key = e["id"]
        if raw.count(key.encode()) != 2:
            return respond("conflict")
        rule = block(key, e["action"], b"\r\n" if e["crlf"] else b"")
        if e["prefix"]:
            rule = ("\r\n" if e["crlf"] else "\n") + rule
        part = rule.encode()
        if digest(part) != e["block_hash"] or raw.count(part) != 1:
            return respond("conflict")
        if snapshot(project)[2] != current:
            return respond("conflict")
        if e["original"] is None and current == e["written"]:
            target.unlink()
        else:
            atomic(target, raw.replace(part, b"", 1))
    e.update(status="cancelled", cancelled=now)
    write(folder, e)
    return respond("cancelled", summary(e))


def execute(a, project, paths, now, respond):
    folder = storage(project)
    if not folder.exists():
        return (
            respond("ok", dict(experiments=[]))
            if a.operation == "list"
            else respond("not_found")
        )
    with FileLock(str(folder / "experiment.lock"), timeout=3):
        items = {}
        for path in folder.glob("E*.json"):
            entry = read(folder, path.stem, "E")
            if entry:
                recover(entry, project, folder)
                items[entry["id"]] = entry
        op = a.operation
        if op == "list":
            ordered = sorted(items.values(), key=lambda e: -e["start"])
            return respond("ok", dict(experiments=[summary(e) for e in ordered[:10]]))
        if op in ("check", "revert"):
            e = items.get(a.key)
            if not e:
                return respond("not_found")
            if op == "revert":
                return revert(e, project, folder, now, respond)
            if e["status"] not in ("active", "finished"):
                return respond(e["status"], summary(e))
            if (
                e.get("scope_version") != SCOPE_VERSION
                or e["source"] != source_key(paths)
                or e["rules"] != 1
            ):
                return respond("incomparable")
            start = e["start"]
            end = min(now, start + WEEK)
            if end < start:
                return respond("incomparable")
            book = Ledger(paths, start - WEEK, end, "UTC")
            if book.code == 4:
                return respond("unreadable", coverage=book.c, code=4)
            after = measure(book, project, start, end)
            quality = (
                a.quality if a.quality != "unknown" else e.get("quality", "unknown")
            )
            result = compare(e["action"], e["before"], after, now - start, quality)
            if result["status"] in ("observing", "insufficient", "quality_warning"):
                for field in ("delta", "relative_pct", "delta_pp"):
                    if field in result:
                        result[field] = None
            if now >= start + WEEK:
                e.update(
                    status="finished",
                    checked=now,
                    quality=quality,
                    outcome=result["status"],
                    delta=result["delta"],
                    after=after,
                )
                write(folder, e)
            return respond(
                result.pop("status"), dict(**summary(e), **result), book.c, book.code
            )
        preview = read(folder, a.key, "P")
        if not preview:
            return respond("not_found")
        eid = "E" + a.key[1:]
        if preview["manual"] != (op == "start"):
            return respond("wrong_mode")
        if eid in items and items[eid]["status"] != "interrupted":
            return respond(items[eid]["status"], summary(items[eid]))
        if any(
            x["status"] in ("active", "recovery_required", "pending")
            for x in items.values()
        ):
            return respond("busy")
        if now >= preview["expires"]:
            return respond("expired")
        action = preview["action"]
        if preview.get("scope_version") != SCOPE_VERSION:
            return respond("expired")
        if preview["template"] != digest(json.dumps(RULES[action]).encode()) or preview[
            "source"
        ] != source_key(paths):
            return respond("conflict")
        book = Ledger(paths, now - 30 * 86400000, now, "UTC")
        rows = book.report(book.scope(project))["calls"]
        if book.code == 4 or not applicable(rows, action):
            return respond("not_applicable")
        baseline = measure(book, project, now - WEEK, now)
        e = dict(preview, id=eid, status="pending", start=now, rules=1, before=baseline)
        if not e["manual"]:
            target, raw, current = snapshot(project)
            if current != e["original"] or has_override(project, a.project):
                return respond("conflict")
            part = block(eid, action, raw).encode()
            e.update(
                block_hash=digest(part),
                written=digest(raw + part),
                crlf=b"\r\n" in raw,
                prefix=bool(raw and not raw.endswith(b"\n")),
            )
            write(folder, e)
            if snapshot(project)[2] != current:
                return respond("conflict")
            atomic(target, raw + part)
            if snapshot(project)[2] != e["written"]:
                return respond("recovery_required")
        e["status"] = "active"
        write(folder, e)
        return respond("active", summary(e), book.c, book.code)
