"""One project-scoped experiment with an immutable baseline."""

import json
import time
from collections import Counter, defaultdict
from contextlib import nullcontext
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
from .project_sessions import scoped_ledger
from .projects import SCOPE_VERSION
from .window_metrics import DAY, summarize


def measure(
    book, project, start, end, *, profile=None, experiment_id=None, on_large=None
):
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

    if on_large is not None:
        streams = {book.aliases[node]: items for node, items in scope.items()}
        for call in eligible:
            if "large_tool" in call["flags"]:
                on_large(streams[call["log_alias"]][call["call_index"] - 1])

    def typical(k):
        return median(sum(x[k] for x in v) for v in tasks) if tasks else None

    if profile is not None:
        # Model aliases in report() are scoped to one scan. Join back only
        # inside the private ledger and keep this profile out of CLI/HTML.
        if not experiment_id:
            raise ValueError("Missing experiment scope")
        streams = {book.aliases[node]: items for node, items in scope.items()}
        models = Counter()
        for row in rows:
            model = streams[row["log_alias"]][row["call_index"] - 1]["model"]
            token = (
                digest((experiment_id + "\0" + model).encode()) if model else "unknown"
            )
            models[token] += 1
        bins = [0, 0, 0, 0]
        for task in tasks:
            bins[sum(len(task) > cut for cut in (1, 5, 20))] += 1
        profile.update(version=1, models=dict(models), sizes=bins)
    total = sum(x["uncached"] for x in rows)
    distribution = summarize(tasks, start, end) if 0 <= end - start <= 7 * DAY else None
    return dict(
        distribution=distribution,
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


def _distance(a, b):
    # Total variation in percentage points, rounded only for display.
    left, right = sum(a.values()), sum(b.values())
    if not left or not right:
        return None
    return (
        50
        * sum(
            abs(a.get(k, 0) * right - b.get(k, 0) * left) for k in a.keys() | b.keys()
        )
        / (left * right)
    )


def _profile_checks(samples, profiles):
    reasons = []
    shifts = {}
    sizes, models = [], []
    for sample, profile in zip(samples, profiles, strict=True):
        if not isinstance(profile, dict) or profile.get("version") != 1:
            return ["profile_missing"], {}
        bins, counts = profile.get("sizes"), profile.get("models")
        if (
            not isinstance(bins, list)
            or len(bins) != 4
            or not isinstance(counts, dict)
            or any(
                type(v) is not int or not 0 <= v <= 2**53 - 1
                for v in [*bins, *counts.values()]
            )
            or sum(bins) != sample["tasks"]
            or sum(counts.values()) < sample["tasks"]
        ):
            return ["profile_missing"], {}
        sizes.append(dict(enumerate(bins)))
        models.append(counts)
    shifts["models_pp"] = _distance(*models)
    shifts["sizes_pp"] = _distance(*sizes)
    if any(x.get("unknown", 0) * 10 > sum(x.values()) for x in models):
        reasons.append("unknown_models")
    elif (shifts["models_pp"] or 0) > 25:
        reasons.append("model_mix")
    if (shifts["sizes_pp"] or 0) > 25:
        reasons.append("task_mix")
    return reasons, shifts


def compare(action, before, after, elapsed, quality, *, profiles=None):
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
    samples = (before, after)
    reasons = []
    if elapsed < WEEK:
        reasons.append("early")
    if any(x.get("partial") for x in samples):
        reasons.append("partial")
    if any(x["tasks"] < 10 for x in samples):
        reasons.append("few_tasks")
    if action == "trim-output" and any(x["eligible"] < 10 for x in samples):
        reasons.append("few_transitions")
    if delta is None:
        reasons.append("missing_metric")
    if abs(before.get("coverage", 1) - after.get("coverage", 1)) > 0.10000001:
        reasons.append("coverage_gap")
    status = "observing" if elapsed < WEEK else "insufficient" if reasons else None
    if elapsed >= WEEK and min(x["tasks"] for x in samples) >= 10:
        volume = [x["tasks"] for x in samples]
        differences = []
        if max(volume) > 2 * min(volume):
            differences.append("intensity")
        if profiles is not None:
            flags, shifts = _profile_checks(samples, profiles)
            differences.extend(flags)
            result.update(shifts)
        if differences and status is None:
            status = "incomparable"
        reasons.extend(differences)
    if quality == "worse":
        reasons.append("quality_worse")
        status = status or "quality_warning"
    if status is None:
        status = "increased" if delta > 0 else "decreased" if delta < 0 else "unchanged"
    if profiles is not None and reasons:
        for field in ("delta", "relative_pct", "delta_pp"):
            if field in result:
                result[field] = None
    # The action metric can fall even when usage per task increases.
    blockers = list(reasons)
    if profiles is None:
        blockers.append("profile_missing")
    if quality not in ("same", "better", "worse"):
        blockers.append("quality_unknown")
    for sample in samples:
        coverage = sample.get("coverage")
        if (
            sample.get("partial") is not False
            or type(coverage) not in (int, float)
            or coverage != 1
        ):
            blockers.append("incomplete_coverage")
            break
    usage = [x.get("median_u") for x in samples]
    if any(type(v) not in (int, float) or not 0 <= v <= 2**53 - 1 for v in usage):
        blockers.append("usage_missing")
    change = None if blockers else usage[1] - usage[0]
    result["personal"] = dict(
        blockers=blockers,
        median_u_delta=change,
        usage="blocked"
        if blockers
        else "lower"
        if change < 0
        else "higher"
        if change > 0
        else "unchanged",
        savings_confirmed=False,
    )
    return dict(status=status, reasons=reasons, **result)


def summary(e):
    return dict(
        experiment_id=e["id"],
        action=e["action"],
        status=e["status"],
        start=e["start"],
        due=e["start"] + WEEK,
        manual=e["manual"],
        project_sessions=e.get("project_sessions", False),
        rollback_verified=e.get("rollback_verified"),
        baseline_cutoff=e.get("baseline_cutoff", e["start"]),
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


def plan(action, project, paths, now, folder, respond, scoped):
    """Estimate eligibility without saving a baseline, preview or lock."""
    if action not in RULES or action == "issue-draft":
        return respond("unsupported_action")
    for path in folder.glob("E*.json"):
        entry = read(folder, path.stem, "E")
        if entry and entry["status"] in ("active", "pending", "recovery_required"):
            return respond("busy")
    book = scoped_ledger(Ledger, paths, project, now - 30 * 86400000, now, scoped)
    if book.code == 4:
        return respond("unreadable", coverage=book.c, code=4)
    if not applicable(book.report(book.scope(project))["calls"], action):
        return respond("not_applicable", coverage=book.c, code=book.code)
    profile = {}
    sample = measure(
        book, project, now - WEEK, now, profile=profile, experiment_id="preflight"
    )
    checks = compare(
        action, sample, sample, WEEK, "unknown", profiles=(profile, profile)
    )
    sample.pop("distribution", None)
    return respond(
        "insufficient" if checks["reasons"] else "ready",
        dict(
            action=action,
            from_ms=now - WEEK,
            to_ms=now,
            window_ms=WEEK,
            baseline=checks["baseline"],
            sample=sample,
            reasons=checks["reasons"],
        ),
        book.c,
        book.code,
    )


def matching_block(e, raw):
    key = e["id"]
    if raw.count(key.encode()) != 2:
        return None
    rule = block(key, e["action"], b"\r\n" if e["crlf"] else b"")
    if e["prefix"]:
        rule = ("\r\n" if e["crlf"] else "\n") + rule
    part = rule.encode()
    return part if digest(part) == e["block_hash"] and raw.count(part) == 1 else None


def revert(e, project, folder, now, respond):
    if e["status"] == "cancelled":
        return respond("cancelled", summary(e))
    if e["status"] not in ("active", "finished"):
        return respond("conflict")
    if not e["manual"]:
        target, raw, current = snapshot(project)
        part = matching_block(e, raw)
        if part is None:
            return respond("conflict")
        if snapshot(project)[2] != current:
            return respond("conflict")
        if e["original"] is None and current == e["written"]:
            target.unlink()
            expected = None
        else:
            restored = raw.replace(part, b"", 1)
            atomic(target, restored)
            expected = digest(restored)
        if snapshot(project)[2] != expected:
            return respond("conflict")
        e["rollback_verified"] = True
    e.update(status="cancelled", cancelled=now)
    write(folder, e)
    return respond("cancelled", summary(e))


def execute(a, project, paths, now, respond):
    folder = storage(project)
    scoped = getattr(a, "project_sessions", False)
    if a.operation == "plan":
        return plan(a.key, project, paths, now, folder, respond, scoped)
    if not folder.exists():
        return (
            respond("ok", dict(experiments=[]))
            if a.operation == "list"
            else respond("not_found")
        )
    readonly = a.operation == "check" and getattr(a, "read_only", False)
    with (
        nullcontext()
        if readonly
        else FileLock(str(folder / "experiment.lock"), timeout=3)
    ):
        items = {}
        if readonly:
            # State files are replaced atomically. A reader checks the same
            # snapshot after scanning and never creates a lock or recovers edits.
            entry = read(folder, a.key, "E")
            if entry:
                items[a.key] = entry
        else:
            for path in folder.glob("E*.json"):
                entry = read(folder, path.stem, "E")
                if entry:
                    if entry.get("schema") != 1 or entry.get("rules") != 1:
                        return respond("conflict")
                    items[entry["id"]] = entry
            # Preflight all versions before any pending write is recovered.
            for entry in items.values():
                recover(entry, project, folder)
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
                or e["source"] != source_key(paths, scoped)
                or e["rules"] != 1
            ):
                return respond("incomparable")

            def rule_matches():
                return e["manual"] or (
                    not has_override(project, a.project)
                    and matching_block(e, snapshot(project)[1]) is not None
                )

            if not rule_matches():
                return respond("conflict", dict(**summary(e), reasons=["rule_changed"]))
            start = e["start"]
            end = min(now, start + WEEK)
            if end < start:
                return respond("incomparable")
            book = scoped_ledger(Ledger, paths, project, start - WEEK, end, scoped)
            if book.code == 4:
                return respond("unreadable", coverage=book.c, code=4)
            current_profile = {}
            after = measure(
                book,
                project,
                start,
                end,
                profile=current_profile,
                experiment_id=e["id"],
            )
            quality = (
                a.quality if a.quality is not None else e.get("quality", "unknown")
            )
            result = compare(
                e["action"],
                e["before"],
                after,
                now - start,
                quality,
                profiles=(e.get("baseline_profile"), current_profile),
            )
            if readonly:
                replay_profile = {}
                replay = measure(
                    book,
                    project,
                    start - WEEK,
                    start,
                    profile=replay_profile,
                    experiment_id=e["id"],
                )
                fields = (
                    "tasks",
                    "excluded_tasks",
                    "missing_calls",
                    "eligible",
                    "large",
                    "compactions",
                    "median_u",
                    "median_output",
                    "child_share",
                )
                changed = [key for key in fields if replay[key] != e["before"].get(key)]
                if replay_profile != e.get("baseline_profile"):
                    changed.append("profile")
                result["baseline_changes"] = changed
                if changed:
                    result["personal"]["blockers"].append("baseline_changed")
                    result["personal"].update(usage="blocked", median_u_delta=None)
                    for field in ("delta", "relative_pct", "delta_pp"):
                        if field in result:
                            result[field] = None
                    if result["status"] not in (
                        "observing",
                        "insufficient",
                        "quality_warning",
                    ):
                        result["status"] = "incomparable"
                    result["reasons"].append("baseline_changed")
            if not rule_matches():
                return respond("conflict", dict(**summary(e), reasons=["rule_changed"]))
            result["quality_required"] = (
                now >= start + WEEK and quality == "unknown" and not result["reasons"]
            )
            result["baseline_start"] = start - WEEK
            result["observed_end"] = end
            result["rule_verified"] = True if not e["manual"] else None
            if readonly:
                if read(folder, a.key, "E") != e:
                    return respond("conflict", dict(reasons=["state_changed"]))
                result.update(
                    read_only=True,
                    window_complete=now - start >= WEEK,
                    elapsed_ms=end - start,
                    baseline_cutoff_gap_ms=start - e.get("baseline_cutoff", start),
                )
            else:
                e.update(checked=now, after=after, observed_profile=current_profile)
                if now >= start + WEEK:
                    e.update(
                        status="finished",
                        quality=quality,
                        outcome=result["status"],
                        delta=result["delta"],
                    )
                write(folder, e)
            # The CLI response has an 8 KiB limit. The detailed series stays local.
            for key in ("before", "after"):
                result[key] = {
                    k: v for k, v in result[key].items() if k != "distribution"
                }
            return respond(
                result.pop("status"), dict(**summary(e), **result), book.c, book.code
            )
        preview = read(folder, a.key, "P")
        if not preview:
            return respond("not_found")
        eid = "E" + a.key[1:]
        if preview.get("schema") != 1:
            return respond("conflict")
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
        ] != source_key(paths, scoped):
            return respond("conflict")
        book = scoped_ledger(Ledger, paths, project, now - 30 * 86400000, now, scoped)
        rows = book.report(book.scope(project))["calls"]
        if book.code == 4 or not applicable(rows, action):
            return respond("not_applicable")
        # A long scan must not consume part of the observation week.
        cutoff = now
        now = int(time.time() * 1000)
        if now < cutoff or now >= preview["expires"]:
            return respond("expired")
        baseline_profile = {}
        baseline = measure(
            book, project, now - WEEK, now, profile=baseline_profile, experiment_id=eid
        )
        e = dict(
            preview,
            id=eid,
            status="pending",
            start=now,
            baseline_cutoff=cutoff,
            project_sessions=scoped,
            rules=1,
            before=baseline,
            baseline_profile=baseline_profile,
        )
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
