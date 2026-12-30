"""Private ledger. Only report() returns exportable fields."""

import hashlib
import re
import secrets
from collections import defaultdict

from . import delegation, projects
from .detectors import classify, comparisons
from .growth import EVENT_BITS, Growth, evidence, signal
from .scanner import ERRORS, instant, scan


# CPython shares the key table of instance dictionaries for each class.
# Keep private records and exported calls separate. Both remain ordinary
# mutable dicts, including for callers using the standard JSON encoder.
class _Record:
    pass


class _Call:
    pass


def text(v):
    return v if isinstance(v, str) and v else None


def obj(v):
    return v if isinstance(v, dict) else {}


_WHITESPACE = re.compile(r"\s*")


def result_size(out):
    if isinstance(out, str):
        # Match the existing first-280-character rule without copying a long suffix.
        marker = out.find("Output:", 0, 280)
        if marker < 0:
            return len(out), False
        start = marker + len("Output:")
        return len(out) - _WHITESPACE.match(out, start).end(), False
    parts = out if isinstance(out, list) else [out]
    image = any(
        obj(p).get("type") in ("input_image", "image", "output_image", "image_url")
        for p in parts
    )
    s = "\n".join(
        t for p in parts if (t := text(p) or text(obj(p).get("text"))) is not None
    )
    if "Output:" in s[:280]:
        s = s.split("Output:", 1)[1].lstrip()
    return len(s), image


def counts(u):
    i = u.get("input_tokens")
    k = u.get("cached_input_tokens")
    o = u.get("output_tokens")
    r = u.get("reasoning_output_tokens", 0)
    if (
        type(i) is int
        and type(k) is int
        and type(o) is int
        and type(r) is int
        and 0 <= k <= i
        and 0 <= r <= o
    ):
        return i, k, o, r
    return None


def _output_key(out, size, key, previous=b""):
    # Chain results so equality requires the same order and boundaries.
    # Skip the entire call if any result is unsupported or explicitly failed.
    if previous is None or not size:
        return None
    if not isinstance(out, str):
        parts = out if isinstance(out, list) else [out]
        texts = [text(p) or text(obj(p).get("text")) for p in parts]
        if not all(texts):
            return None
        out = "\n".join(texts)
    marker = out.find("Output:", 0, 280)
    if marker >= 0:
        if re.search(r"Process exited with code (?!0\b)", out[:marker]):
            return None
        out = out[-size:]
    digest = hashlib.blake2b(key=key, digest_size=16)
    digest.update(b"1" if previous else b"0")
    digest.update(previous)
    digest.update(out.encode("utf-8", "surrogatepass"))
    return digest.digest()


def reset(s):
    s.pop("tool_facts", None)
    s.pop("output_key", None)
    s.pop("signal", None)
    s.pop("input_image", None)
    s.update(chars=0, image=False, compact=False)


class Ledger:
    def __init__(
        self,
        paths,
        start,
        end,
        zone,
        progress=False,
        *,
        episodes=False,
        similarity=False,
    ):
        self._similarity_key = secrets.token_bytes(32) if similarity else None
        self._facts = {}
        self._episode_key = secrets.token_bytes(32) if episodes else None
        self._output_keys = {}
        self.start, self.end, self.zone = start, end, str(zone)
        self.parents = {}
        self.cwd = {}
        self.done = {}
        self.started = {}
        self.ambiguous = set()
        self.records = {}
        self.banned = set()
        self.c, self.code = scan(paths, start, end, self.consume, progress)
        self.forest()
        self.rows = defaultdict(list)
        for rid, rec in self.records.items():
            if rid not in self.banned and start <= rec["time"] < end:
                self.rows[rec["owner"]].append(rec)
        for rows in self.rows.values():
            rows.sort(key=lambda r: (r["time"], r["line"], r["id"]))
            for pos, rec in enumerate(rows):
                rec["position"] = pos
                if pos and rec["time"] == rows[pos - 1]["time"]:
                    rec["ambiguous_time"] = rows[pos - 1]["ambiguous_time"] = True
                if pos and rec.pop("predecessor", None) != rows[pos - 1]["id"]:
                    rec["disconnected"] = True
        projects.assign(self)
        self.c.update(
            active_threads=len(self.rows),
            empty_threads=len(self.parents) - len(self.rows),
        )
        if self.c["cycles"] or self.c["orphans"] or self.c["out_of_order"]:
            self.code = self.code or 3

    def consume(self, s, e, line, c):
        if self._similarity_key and (
            e is None
            or e.get("type") in ("session_meta", "compacted")
            or (
                e.get("type") == "event_msg"
                and e.get("payload", {}).get("type")
                in ("task_started", "task_complete")
            )
        ):
            s.pop("pending_tools", None)
            s.pop("tool_facts", None)
        if e is None:
            s.pop("control_total", None)
            s.pop("control_compacted", None)
            s["broken"] = True
            s["context_cwd"] = ""
            reset(s)
            return
        p = e.get("payload", {})
        kind = e.get("type")
        if kind == "response_item":
            if self._similarity_key:
                from .similarity import observe

                observe(s, p, self._similarity_key)
            source = signal(p)
            if source:
                s["signal"] = s.get("signal", 0) | EVENT_BITS[source]
            if p.get("type") == "message" and isinstance(p.get("content"), list):
                if any(
                    obj(part).get("type") in ("image", "input_image", "image_url")
                    for part in p["content"]
                ):
                    s["input_image"] = True
            if p.get("type") in ("function_call_output", "custom_tool_call_output"):
                n, img = result_size(p.get("output"))
                if self._episode_key:
                    s["output_key"] = (
                        None
                        if img
                        else _output_key(
                            p.get("output"),
                            n,
                            self._episode_key,
                            s.get("output_key", b""),
                        )
                    )
                s["chars"] = s.get("chars", 0) + n
                s["image"] = s.get("image", False) or img
            return
        owner = s.get("owner")
        if kind == "session_meta" and not owner and (owner := text(p.get("id"))):
            s["owner"] = owner
            spawn = obj(obj(obj(p.get("source")).get("subagent")).get("thread_spawn"))
            direct = text(p.get("parent_thread_id"))
            nested = text(spawn.get("parent_thread_id"))
            parent = direct or nested
            if (
                (direct and nested and direct != nested)
                or self.parents.get(owner, parent) != parent
                or self.cwd.get(owner, text(p.get("cwd"))) != text(p.get("cwd"))
            ):
                self.ambiguous.add(owner)
                c["conflicts"] += 1
            self.parents.setdefault(owner, parent)
            self.cwd.setdefault(owner, text(p.get("cwd")))
            reset(s)
        elif kind == "turn_context":
            s["model"] = text(p.get("model"))
            s["context_turn"] = text(p.get("turn_id"))
            s["context_cwd"] = (text(p.get("cwd")) or "") if "cwd" in p else None
            s["pending_context"] = True
        elif kind == "event_msg":
            if p.get("type") == "task_started":
                reset(s)
                if not s.get("pending_context") or s.get("context_turn") not in (
                    None,
                    text(p.get("turn_id")),
                ):
                    s["context_cwd"] = None
                s.update(turn=text(p.get("turn_id")), task=text(p.get("root_turn_id")))
                task = s["task"] or s["turn"]
                if task and owner:
                    try:
                        self.started[owner, task] = instant(e.get("timestamp"))
                    except (ValueError, OSError, OverflowError):
                        c["missing_fields"] += 1
            elif p.get("type") == "task_complete" and owner:
                turn = (
                    text(p.get("root_turn_id"))
                    or text(p.get("turn_id"))
                    or s.get("turn")
                )
                try:
                    self.done[owner, turn] = instant(e.get("timestamp"))
                except (ValueError, OSError, OverflowError):
                    c["missing_fields"] += 1
            elif p.get("type") == "token_count":
                info = obj(p.get("info"))
                control = counts(obj(info.get("last_token_usage")))
                total = counts(obj(info.get("total_token_usage")))
                if control and control != s.get("last"):
                    c["control_difference"] += 1
                    if (
                        not any(control)
                        and s.get("last")
                        and s.get("control_compacted")
                        and total is not None
                        and total == s.get("control_total")
                    ):
                        c["control_compaction_zero"] += 1
                    else:
                        c["control_unexplained"] += 1
                s["control_total"] = total if control else None
        elif kind == "compacted":
            s["compact"] = True
            # task_started clears interval flags but does not change token counters.
            s["control_compacted"] = True
        elif kind == "token_usage_record":
            s.pop("control_compacted", None)
            previous_total = s.pop("control_total", None)
            facts = s.pop("tool_facts", None)
            t = s["usage_ms"]
            bucket = (
                "rejected_inside" if self.start <= t < self.end else "rejected_outside"
            )
            if not owner:
                c[bucket] += 1
                c["unknown_owner"] += 1
                return
            if not text(p.get("thread_id")):
                c[bucket] += 1
                c["missing_fields"] += 1
                s["broken"] = True
                return
            if p["thread_id"] != owner:
                c["inherited"] += 1
                return
            rid = text(p.get("response_id"))
            usage = counts(obj(p.get("usage")))
            if not rid or not usage:
                c[bucket] += 1
                c["invalid_usage" if rid else "missing_fields"] += 1
                s["broken"] = True
                reset(s)
                return
            if rid in self.records:
                prev = self.records[rid]
                if (owner, usage) != (prev["owner"], prev["usage"]):
                    c["conflicts"] += int(rid not in self.banned)
                    self.banned.add(rid)
                    s["broken"] = True
                else:
                    c["duplicate"] += 1
                    if "abb_context" in p or "allocation" in prev:
                        parent = self.records.get(prev.get("source_parent"))
                        if not parent or evidence(
                            p.get("abb_context"), parent, usage[0]
                        ) != prev.get("allocation"):
                            prev["allocation"] = None
                return
            turn = text(p.get("turn_id")) or s.get("turn")
            task = text(p.get("root_turn_id")) or (
                s.get("task") if s.get("turn") == turn else None
            )
            if not task and not self.parents[owner]:
                task = turn
            # Reuse consecutive IDs without retaining a global string pool.
            if turn == s.get("turn"):
                turn = s.get("turn")
            if task == s.get("task"):
                task = s.get("task")
            same = not s.get("turn") or s["turn"] == turn
            broken = s.get("broken", False) or t < s.get("time", t)
            if t < s.get("time", t):
                c["out_of_order"] += 1
            context = s.get("context_cwd")
            if s.get("context_turn") not in (None, turn) or (
                not same and not s.get("pending_context")
            ):
                context = None
                s["context_cwd"] = None
            s["pending_context"] = False
            prior = s.get("previous_record")
            s["previous_record"] = rid
            rec = _Record().__dict__
            rec["position"] = rec["project"] = None
            rec["predecessor"] = prior
            rec["signal"] = s.get("signal", 0) if same else 0
            rec["cwd"] = context if context is not None else self.cwd[owner]
            rec["origin"] = "turn" if context is not None else "session"
            rec["owner"] = owner
            rec["id"] = rid
            rec["time"] = t
            rec["line"] = line
            rec["usage"] = usage
            rec["turn"] = turn
            rec["task"] = task
            rec["model"] = s.get("model")
            rec["broken"] = broken
            rec["compact"] = same and s["compact"]
            rec["chars"] = s["chars"] if same else 0
            rec["image"] = same and s["image"]
            self.records[rid] = rec
            if s.get("input_image"):
                self.records[rid]["input_image"] = True
            if "abb_context" in p:
                self.records[rid].update(
                    source_parent=prior,
                    allocation=evidence(
                        p["abb_context"], self.records.get(prior), usage[0]
                    ),
                )
            if (
                self._episode_key
                and same
                and not broken
                and s["chars"] >= 512
                and s.get("output_key")
                and self.start <= t < self.end
            ):
                self._output_keys[rid] = s["output_key"]
            if facts and same and not broken and self.start <= t < self.end:
                self._facts[rid] = facts
            s["control_total"] = previous_total
            s.update(last=usage, time=t, broken=False, turn=turn, task=task)
            reset(s)

    def episode_keys(self):
        """Transient join for the full report only. Never serialize these keys."""
        return {
            (self.aliases[node], i): self._output_keys[row["id"]]
            for node, rows in self.rows.items()
            for i, row in enumerate(rows, 1)
            if row["id"] in self._output_keys
        }

    def forest(self):
        self.root = {}
        self.orphans = set()
        self.cycle_breaks = set()
        for node in sorted(self.parents):
            trail = {}
            while node not in self.root:
                if node in trail:
                    node = min(list(trail)[trail[node] :])
                    self.parents[node] = None
                    self.cycle_breaks.add(node)
                    self.c["cycles"] += 1
                    break
                trail[node] = len(trail)
                parent = self.parents[node]
                if not parent:
                    break
                if parent not in self.parents:
                    self.orphans.add(node)
                    self.parents[node] = None
                    self.c["orphans"] += 1
                    break
                node = parent
            for x in trail:
                self.root[x] = self.root.get(node, node)
            self.root.setdefault(node, node)

    def scope(self, project):
        return {
            node: selected
            for node, items in self.rows.items()
            if (selected := [r for r in items if r["project"] == project])
        }

    def report(
        self, scope=None, config=None, *, include_growth=False, release_records=False
    ):
        """Opt into a one-shot report only when no private rows are needed later."""
        if getattr(self, "_released", False):
            raise RuntimeError("Ledger already consumed")
        if release_records:
            if scope is not None or self._similarity_key or self._episode_key:
                raise ValueError("Cannot release scoped or annotated records")
            self._released = True
            self.records.clear()
        rows = (
            scope
            if isinstance(scope, dict)
            else {k: v for k, v in self.rows.items() if scope is None or k in scope}
        )
        self.project_aliases = projects.aliases(rows)
        nodes = sorted(rows)
        own = {x: sum(r["usage"][0] - r["usage"][1] for r in rows[x]) for x in nodes}
        sums = defaultdict(int)
        for x in nodes:
            cur = x
            while cur:
                sums[cur] += own[x]
                cur = self.parents[cur]
        roots = sorted({self.root[x] for x in nodes}, key=lambda x: (-sums[x], x))
        groups = {x: f"G{i:02}" for i, x in enumerate(roots, 1)}
        logs = {x: f"L{i:03}" for i, x in enumerate(sorted(sums), 1)}
        self.aliases = logs
        tree = [
            dict(
                log_alias=logs[x],
                parent=logs.get(self.parents[x]),
                group_alias=groups[self.root[x]],
                own=own.get(x, 0),
                children=sums[x] - own.get(x, 0),
                orphan=x in self.orphans,
                link_issue=(
                    "cycle"
                    if x in self.cycle_breaks
                    else "missing"
                    if x in self.orphans
                    else "conflict"
                    if x in self.ambiguous
                    else None
                ),
            )
            for x in logs
        ]
        tasks = {}
        models = {}
        calls = []
        inputs = cached = outputs = reasoning = child_u = 0
        broken_intervals = set()
        growth = Growth() if scope is None else None
        for node in nodes:
            prev = None
            for index, r in enumerate(rows[node], 1):
                i, k, o, b = r["usage"]
                task = None
                if r["task"]:
                    key = (self.root[node], r["task"])
                    task = tasks.get(key)
                    if task is None:
                        task = tasks[key] = f"T{len(tasks) + 1}"
                m = r["model"]
                model = "unknown"
                if m:
                    model = models.get(m)
                    if model is None:
                        model = models[m] = f"M{len(models) + 1}"
                linked = (
                    prev
                    and not r["broken"]
                    and not prev["broken"]
                    and r["project"] == prev["project"]
                    and r["position"] == prev["position"] + 1
                )
                gap = r["time"] - prev["time"] if linked else None
                new = (
                    prev["turn"] != r["turn"]
                    if linked and prev["turn"] and r["turn"]
                    else None
                )
                call = _Call().__dict__
                call["project_alias"] = self.project_aliases[r["project"]]
                call["project_source"] = r["origin"] if r["project"] else "unknown"
                call["log_alias"] = logs[node]
                call["group_alias"] = groups[self.root[node]]
                call["call_index"] = index
                call["task_alias"] = task
                call["timestamp_ms"] = r["time"]
                call["model"] = model
                call["input"] = i
                call["cached"] = k
                call["uncached"] = i - k
                call["output"] = o
                call["reasoning"] = b
                call["gap_ms"] = gap
                call["new_turn"] = new
                call["compacted"] = r["compact"] and not r["broken"]
                call["tool_chars"] = r["chars"]
                call["has_image"] = r["image"]
                call["child"] = bool(self.parents[node])
                if growth is not None:
                    if (
                        r.get("disconnected")
                        or r.get("ambiguous_time")
                        or (prev and prev.get("ambiguous_time"))
                    ):
                        broken_intervals.add(len(calls))
                    growth.add(prev, r, linked, call, include_growth)
                classify(call)
                calls.append(call)
                inputs += i
                cached += k
                outputs += o
                reasoning += b
                if call["child"]:
                    child_u += i - k
                prev = r
                if release_records:
                    rows[node][index - 1] = None
            if release_records:
                rows[node].clear()
        self.tasks = tasks
        totals = dict(
            input=inputs,
            cached=cached,
            uncached=inputs - cached,
            output=outputs,
            reasoning=reasoning,
            calls=len(calls),
            root_turns=len(tasks),
            child_uncached=child_u,
        )
        if max(totals.values()) > 2**53 - 1:
            raise OverflowError
        comparison = comparisons(calls, self.start, self.end, self.zone)
        # Errors without a reliable time (including conflicting IDs) remain global.
        outside = self.c["unsupported_outside"] + self.c["rejected_outside"]
        return dict(
            schema_version=2,
            **({"growth_version": 1} if growth and include_growth else {}),
            **({"context_growth": growth.result()} if growth is not None else {}),
            projects=projects.summarize(
                self, calls, comparison["bounds"], config or {}
            ),
            rules_version=1,
            tool_version=1,
            period=[self.start, self.end],
            timezone=self.zone,
            coverage=self.c,
            totals=totals,
            groups=tree,
            **(
                {
                    "delegation": delegation.summarize(
                        tree,
                        calls,
                        broken_intervals,
                        facts={
                            (self.aliases[node], i): self._facts[row["id"]]
                            for node, rows in self.rows.items()
                            for i, row in enumerate(rows, 1)
                            if row["id"] in self._facts
                        }
                        if self._similarity_key
                        else None,
                    )
                }
                if scope is None
                else {}
            ),
            calls=calls,
            comparisons=comparison,
            warnings=["partial"] if self.code else [],
            archive_only=bool(outside)
            and sum(self.c[k] for k in ERRORS + ["cycles", "orphans", "out_of_order"])
            == outside,
        )
