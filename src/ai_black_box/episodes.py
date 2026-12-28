"""Experimental episode rules for Ledger reports. HTML review requires explicit opt-in."""

from collections import defaultdict

VERSION = 1
RULES = ("long_task", "tool_cycle", "sibling_overlap")
MAX_GAP_MS = 300_000
LONG_MS = 1_800_000
MIN_CHARS = 8000


def _runs(rows):
    """Keep only directly linked calls within a single turn and stream."""
    run = []
    for row in rows:
        if run:
            prev = run[-1]
            delta = row["timestamp_ms"] - prev["timestamp_ms"]
            if (
                row["call_index"] != prev["call_index"] + 1
                or row["new_turn"] is not False
                or row["gap_ms"] != delta
                or not 0 <= delta <= MAX_GAP_MS
                or row["compacted"]
            ):
                yield run
                run = []
        run.append(row)
    if run:
        yield run


def _evidence(rows, parent):
    return dict(
        stream=rows[0]["log_alias"],
        parent=parent,
        first=rows[0]["call_index"],
        last=rows[-1]["call_index"],
        calls=len(rows),
        max_gap_ms=max(x["gap_ms"] for x in rows[1:]),
        sizes=[x["tool_chars"] for x in rows] if len(rows) == 3 else None,
        span_ms=rows[-1]["timestamp_ms"] - rows[0]["timestamp_ms"],
        uncached=sum(x["uncached"] for x in rows),
        tool_chars=sum(x["tool_chars"] for x in rows),
    )


def _matched(run, indices, parent):
    facts = _evidence(run[indices[0] : indices[-1] + 1], parent)
    facts["matches"] = [run[i]["call_index"] for i in indices]
    facts["sizes"] = [run[i]["tool_chars"] for i in indices]
    return facts


def _content_windows(run, parent, keys, windows):
    # Result before the first call may have been produced outside the run.
    seen = defaultdict(list)
    recent = []
    for i, row in enumerate(run[1:], 1):
        token = keys.get((row["log_alias"], row["call_index"]))
        if not token or row["has_image"] or row["tool_chars"] < 512:
            continue
        positions = seen[token]
        positions.append(i)
        if len(positions) == 3:
            yield "tool_cycle", "low", [_matched(run, positions, parent)]
        if not parent:
            continue
        recent = [(j, k) for j, k in recent if i - j < 10]
        for j, k in recent:
            start, end = run[j]["timestamp_ms"], row["timestamp_ms"]
            if token != k and start < end:
                # Preserve first occurrence order, independent of the random key.
                windows[parent, frozenset((k, token))].append(
                    (start, end, row["log_alias"], (run, [j, i]))
                )
        recent.append((i, token))


def _signals(streams, parents, keys):
    windows = defaultdict(list)
    for stream, rows in sorted(streams.items()):
        parent = parents[stream]
        for run in _runs(rows):
            if (
                len(run) >= 10
                and run[-1]["timestamp_ms"] - run[0]["timestamp_ms"] >= LONG_MS
            ):
                yield "long_task", "medium", [_evidence(run, parent)]
            if keys is not None:
                yield from _content_windows(
                    run, parent if parent in parents else None, keys, windows
                )
                continue
            # Output on a call may originate outside the run. Require its predecessor.
            for i in range(3, len(run)):
                triple = run[i - 2 : i + 1]
                sizes = tuple(x["tool_chars"] for x in triple)
                if min(sizes) < MIN_CHARS or any(x["has_image"] for x in triple):
                    continue
                if len(set(sizes)) == 1:
                    yield "tool_cycle", "low", [_evidence(triple, parent)]
                elif parent in parents and len(set(sizes)) == 3:
                    start, end = triple[0]["timestamp_ms"], triple[-1]["timestamp_ms"]
                    if start < end:
                        windows[parent, sizes].append((start, end, stream, triple))

    def describe(window, parent):
        if keys is None:
            return _evidence(window, parent)
        return _matched(*window, parent)

    for (parent, _), items in windows.items():
        # Before the first match, all simultaneously active windows belong
        # to one stream. Keeping its furthest endpoint is sufficient.
        active = None
        for start, end, stream, triple in sorted(items, key=lambda x: x[:3]):
            if active and active[0] > start and active[1] != stream:
                yield (
                    "sibling_overlap",
                    "low",
                    [describe(active[2], parent), describe(triple, parent)],
                )
                break
            if not active or end > active[0]:
                active = end, stream, triple


def analyze(report, *, keys=None):
    """Return one example per rule per observed (project, dialog, task)."""
    parents = {g["log_alias"]: g["parent"] for g in report["groups"] if not g["orphan"]}
    tasks = defaultdict(lambda: defaultdict(list))
    excluded = 0
    for row in report["calls"]:
        project, task, stream = (
            row["project_alias"],
            row["task_alias"],
            row["log_alias"],
        )
        if project == "P00" or not task or stream not in parents:
            excluded += 1
            continue
        tasks[project, row["group_alias"], task][stream].append(row)
    episodes = []
    for (project, dialog, task), streams in sorted(tasks.items()):
        seen = set()
        for rule, confidence, facts in _signals(streams, parents, keys):
            if rule in seen:
                continue
            seen.add(rule)
            episodes.append(
                dict(
                    project=project,
                    dialog=dialog,
                    task=task,
                    rule=rule,
                    confidence="low" if report["warnings"] else confidence,
                    evidence=facts,
                )
            )
    return dict(
        version=VERSION if keys is None else 2,
        compared_calls=None if keys is None else len(keys),
        partial=bool(report["warnings"]),
        excluded_calls=excluded,
        observed_tasks=len(tasks),
        episodes=episodes,
    )
