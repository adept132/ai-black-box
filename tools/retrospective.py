"""Read-only retrospective for a local Codex project. Output aggregates only."""

import argparse
import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

import orjson
import zstandard

from ai_black_box.scanner import linked, read_events


def directory(p):
    return str(Path(str(p).removeprefix("\\\\?\\")).resolve()).rstrip("\\/")


def select(db, project):
    rows = {
        a[0]: a
        for a in db.execute(
            "select id,rollout_path,cwd,source,created_at,tokens_used from threads"
        )
    }
    parents = {
        c: p
        for p, c in db.execute(
            "select parent_thread_id,child_thread_id from thread_spawn_edges"
        )
    }
    prefix = Path(directory(project))
    roots = {}
    for i, a in rows.items():
        if "thread_spawn" in a[3]:
            p = json.loads(a[3])["subagent"]["thread_spawn"]["parent_thread_id"]
            if parents.setdefault(i, p) != p:
                raise ValueError("Conflicting parents")
        if Path(directory(a[2])).is_relative_to(prefix) and i not in parents:
            roots[i] = i
    while True:
        more = {
            c: roots[p] for c, p in parents.items() if p in roots and c not in roots
        }
        if not more:
            break
        roots.update(more)
    return rows, roots


def delta(info, prev):
    v = info["total_token_usage"]
    now = tuple(v[k] for k in ("input_tokens", "cached_input_tokens", "output_tokens"))
    if not all(type(n) is int for n in now):
        raise ValueError
    x, c, y = [a - b for a, b in zip(now, prev, strict=True)]
    if min(x, c, y, x - c) < 0:
        raise ValueError("reset")
    return now, Counter(input=x, cached=c, uncached=x - c, output=y)


def command(p):
    try:
        args = orjson.loads(p["arguments"])
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(args, dict):
        return None
    cmd = args.get("cmd") or args.get("command")
    if not isinstance(cmd, str):
        return None
    kind = (
        "read"
        if re.search(
            r"(?i)\b(get-content|cat|head|tail|read_text|readlines|sed)\b", cmd
        )
        else "search"
        if re.search(r"(?i)\b(rg|grep|select-string|git grep)\b", cmd)
        else "test"
        if re.search(r"(?i)\b(pytest|jest|vitest|npm test)\b", cmd)
        else "other"
    )
    return kind, hashlib.sha256(
        orjson.dumps(args, option=orjson.OPT_SORT_KEYS)
    ).digest()


def observe(events, i, role, checks):
    prev = (0, 0, 0)
    turn = root = None
    usage = Counter()
    calls = {}
    outputs = []
    turns = []
    epoch = 0
    last = None
    gap = 0
    for j, e in enumerate(events):
        if not isinstance(e, dict):
            if not j:
                raise ValueError
            last = None
            continue
        p = e.get("payload") or {}
        if j == 0 and (e["type"] != "session_meta" or p.get("id") != i):
            raise ValueError("header")
        t = p.get("type", e["type"]) if isinstance(p, dict) else e["type"]
        if e["type"] == "session_meta" and j:
            if p.get("id") != i:
                raise ValueError("mixed_header")
            checks["repeated_meta"] += 1
        if t == "task_started":
            turn = p.get("turn_id")
            root = p.get("root_turn_id") or (turn if role == "main" else None)
            turns.append([turn, root, Counter(started=1)])
        if t == "turn_context":
            root = p.get("root_turn_id") or root
            if turns:
                turns[-1][1] = root
        a = turns[-1][2] if turns else usage
        if t == "task_complete":
            a["completed"] += 1
        if t == "turn_aborted":
            a["aborted"] += 1
        if t in ("compacted", "context_compacted"):
            epoch += 1
            a["compactions"] += int(t == "compacted")
            last = None
        if t == "token_count" and p.get("info"):
            now, d = delta(p["info"], prev)
            if now == prev:
                continue
            prev = now
            v = p["info"].get("last_token_usage") or {}
            if (
                any(v.get(k + "_tokens") != d[k] for k in ("input", "output"))
                or v.get("cached_input_tokens") != d["cached"]
            ):
                a["ambiguous_steps"] += 1
                last = None
                if (
                    role == "child"
                    and len(turns) == 1
                    and not a["events"]
                    and turns
                    and all(
                        k in v
                        for k in (
                            "input_tokens",
                            "output_tokens",
                            "cached_input_tokens",
                        )
                    )
                ):
                    _, recent = delta({"total_token_usage": v}, (0, 0, 0))
                    if all(recent[k] <= d[k] for k in recent):
                        d.subtract(recent)
                        a.update({"unattributed_" + k: n for k, n in d.items()})
                        d = recent
                    else:
                        a.update({"unattributed_" + k: n for k, n in d.items()})
                        gap = 0
                        continue
                else:
                    a.update({"unattributed_" + k: n for k, n in d.items()})
                    gap = 0
                    continue
            if not turns:
                a.update({"unattributed_" + k: n for k, n in d.items()})
                gap = 0
                continue
            a.update(d)
            if not a["events"]:
                a["first_uncached"] += d["uncached"]
            a["events"] += 1
            v = p["info"].get("last_token_usage") or {}
            n = v.get("input_tokens")
            if n != d["input"]:
                a["unmatched_steps"] += 1
                last = None
            elif n:
                a["samples"] += 1
                a["large_context"] += int(n >= 100000)
                if last is not None:
                    a["pairs"] += 1
                    if gap >= 10000:
                        a["long_pairs"] += 1
                    if n > last:
                        a["growth"] += n - last
                        if gap >= 10000:
                            a["after_long"] += n - last
                last = n
            gap = 0
        if t == "custom_tool_call" and p.get("name") == "exec":
            calls[p.get("call_id")] = command(
                {"arguments": orjson.dumps({"cmd": p.get("input")})}
            )
        if t == "function_call":
            calls[p.get("call_id")] = command(p)
        if t in ("function_call_output", "custom_tool_call_output"):
            out = p.get("output")
            if isinstance(out, list):
                out = "\n".join(
                    v["text"]
                    for v in out
                    if isinstance(v, dict) and isinstance(v.get("text"), str)
                )
            if not isinstance(out, str) or not out:
                continue
            size = len(out)
            if size >= 50000:
                a["huge_chars"] += size
                a["huge"] += 1
            a["results"] += 1
            a["chars"] += size
            gap += size
            if size >= 10000:
                a["long"] += 1
                a["long_chars"] += size
            cmd = calls.pop(p.get("call_id"), None)
            if cmd:
                kind, key = cmd
                a[kind + "_chars"] += size
                a[kind + "_calls"] += 1
                body = out.split("\nOutput:\n", 1)[-1]
                try:
                    envelope = orjson.loads(body)
                    if isinstance(envelope, dict) and isinstance(
                        envelope.get("output"), str
                    ):
                        body = envelope["output"]
                except ValueError:
                    pass
                if len(body) >= 500:
                    outputs.append(
                        (
                            epoch,
                            root,
                            kind,
                            key,
                            hashlib.sha256(body.encode()).digest(),
                            len(body),
                        )
                    )
    if not prev[0]:
        checks["without_input"] += 1
    return usage, turns, outputs, sum((prev[0], prev[2]))


def owned(events, i, total, checks, role_main):
    """In forked logs count only explicit, unique records owned by this thread."""
    turns = {}
    ids = set()
    count = 0
    for e in events:
        if not e or e.get("type") != "token_usage_record":
            continue
        p = e["payload"]
        if p.get("thread_id") != i:
            continue
        rid = p.get("response_id")
        if not rid or rid in ids:
            raise ValueError
        ids.add(rid)
        v, d = delta({"total_token_usage": p["usage"]}, (0, 0, 0))
        count += v[0] + v[2]
        a = turns.setdefault((p.get("turn_id"), p.get("root_turn_id")), Counter())
        a.update(d)
        a["owned_records"] += 1
    if not ids or count != total:
        raise ValueError("unverified")
    checks["usage_only"] += 1
    return (
        Counter(),
        [(t, r or (t if role_main else None), a) for (t, r), a in turns.items()],
        [],
        count,
    )


def run(home, project):
    with sqlite3.connect(
        (home / "state_5.sqlite").as_uri() + "?mode=ro", uri=True
    ) as db:
        db.execute("begin")
        rows, roots = select(db, project)
    checks = Counter(selected=len(roots))
    roles = defaultdict(Counter)
    months = defaultdict(Counter)
    locations = defaultdict(Counter)
    tasks = defaultdict(Counter)
    known = set()
    seen = defaultdict(dict)
    dates = []
    for i in sorted(roots, key=lambda i: rows[i][4] if i in rows else 0):
        if i not in rows:
            checks["missing_index"] += 1
            continue
        _, file, _, source, date, total = rows[i]
        role = (
            "child" if roots[i] != i else "guardian" if "guardian" in source else "main"
        )
        b = roles[role]
        loc = locations[
            "direct"
            if Path(rows[i][2].removeprefix("\\\\?\\")).is_relative_to(
                project.absolute()
            )
            else "alias_or_descendant"
        ]
        loc["sessions"] += 1
        b["sessions"] += 1
        b["indexed"] += total or 0
        dt = datetime.fromtimestamp(date, UTC)
        dates.append(dt.date().isoformat())
        path = Path(file.removeprefix("\\\\?\\"))
        if not path.exists():
            path = Path(str(path) + ".zst")
        try:
            if not any(
                path.resolve().is_relative_to(home / q)
                for q in ["sessions", "archived_sessions"]
            ) or linked(path):
                raise ValueError
            with path.open("rb") as f:
                n = path.stat().st_size
                errors = Counter()
                try:
                    usage, turns, outputs, count = observe(
                        read_events(f, n, path.suffix == ".zst", errors),
                        i,
                        role,
                        checks,
                    )
                except ValueError as exc:
                    if str(exc) not in ("mixed_header", "reset"):
                        raise
                    checks["attempt_" + str(exc)] += 1
                    f.seek(0)
                    errors.clear()
                    usage, turns, outputs, count = owned(
                        read_events(f, n, path.suffix == ".zst", errors),
                        i,
                        total,
                        checks,
                        role == "main",
                    )
                checks.update(errors)
                if path.stat().st_size != n:
                    raise ValueError
        except (OSError, ValueError, TypeError, KeyError, zstandard.ZstdError) as exc:
            checks[
                str(exc)
                if str(exc) in {"mixed_header", "header", "reset"}
                else type(exc).__name__
            ] += 1
            b["excluded_sessions"] += 1
            b["excluded_indexed"] += total or 0
            continue
        checks["parsed"] += 1
        checks["compressed"] += int(path.suffix == ".zst")
        if total != count:
            b["index_mismatch"] += 1
            b["absolute_difference"] += abs((total or 0) - count)
        loc.update(usage)
        if not count:
            b["no_usage"] += 1
        b.update(usage)
        for turn, root, a in turns:
            b.update(a)
            loc.update(a)
            if role == "guardian":
                continue
            k = roots[i], root
            if role == "main" and turn:
                known.add((i, turn))
            tasks[k].update(a)
            tasks[k][role] += a["uncached"]
            tasks[k][role + "_turns"] += 1
            tasks[k]["done"] += int(role == "main" and a["completed"] > 0)
            months[str(dt.date())[:7]].update(
                input=a["input"],
                uncached=a["uncached"],
                output=a["output"],
                child=a["uncached"] if role == "child" else 0,
            )
        history = {}
        for epoch, root, kind, key, h, size in outputs:
            if role != "guardian":
                if h in history:
                    b["session_repeat_chars"] += size
                    if epoch != history[h]:
                        b["post_compaction_chars"] += size
                history[h] = epoch
            if not root or role == "guardian":
                continue
            cache = seen[roots[i], root]
            for label, signature in [("same_output", h), ("same_request", (key, h))]:
                if signature in cache:
                    b[label] += 1
                    b[label + "_chars"] += size
                    b[label + "_" + kind] += size
                    if i != cache[signature]:
                        b[label + "_cross_chars"] += size
                else:
                    cache[signature] = i
    linked_tasks = [a for k, a in tasks.items() if k in known]
    unknown = [a for k, a in tasks.items() if k not in known]
    ranked = sorted(linked_tasks, key=lambda a: -a["uncached"])
    return dict(
        coverage=checks,
        dates=[min(dates), max(dates)] if dates else [],
        roles=dict(roles),
        locations=dict(locations),
        by_start_month=dict(months),
        linked_totals=dict(sum(linked_tasks, Counter())),
        delegated_totals=dict(sum((x for x in ranked if x["child_turns"]), Counter())),
        tasks=len(ranked),
        completed=sum(bool(a["done"]) for a in ranked),
        delegated=sum(bool(a["child_turns"]) for a in ranked),
        unlinked=dict(sum(unknown, Counter())),
        top=[
            {
                k: a[k]
                for k in (
                    "uncached",
                    "child",
                    "child_turns",
                    "long_chars",
                    "output",
                    "done",
                    "compactions",
                )
            }
            for a in ranked[:10]
        ],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--home", type=Path, default=Path.home() / ".codex")
    args = parser.parse_args()
    print(json.dumps(run(args.home.resolve(), args.project), indent=2))
