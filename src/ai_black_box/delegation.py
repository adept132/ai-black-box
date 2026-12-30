"""Compare observed call intervals, never inferred working time or savings."""

from collections import Counter, defaultdict

from .episodes import MAX_GAP_MS


def _intervals(calls, broken, counts):
    # Rows are grouped by stream and ordered by time. Never stitch across a gap.
    prev = None
    for i, row in calls:
        if prev is not None:
            delta = row["timestamp_ms"] - prev["timestamp_ms"]
            if (
                row["log_alias"] == prev["log_alias"]
                and row["call_index"] == prev["call_index"] + 1
                and row["task_alias"] == prev["task_alias"]
                and row["project_alias"] == prev["project_alias"]
            ):
                if (
                    row["gap_ms"] == delta
                    and 0 < delta <= MAX_GAP_MS
                    and row["new_turn"] is False
                    and not row["compacted"]
                    and i not in broken
                ):
                    yield prev, row
                else:
                    counts["breaks"] += 1
        prev = row


def _overlaps(intervals):
    # Intervals from a single stream cannot overlap each other.
    active = {}
    for start, end in sorted(
        intervals,
        key=lambda pair: (
            pair[0]["timestamp_ms"],
            pair[0]["log_alias"],
            pair[0]["call_index"],
        ),
    ):
        stream = start["log_alias"]
        for other, interval in list(active.items()):
            if interval[1]["timestamp_ms"] <= start["timestamp_ms"]:
                del active[other]
                continue
            if other != stream:
                yield interval, (start, end)
        active[stream] = start, end


def _task_episodes(key, items, parents, facts):
    # Keep the first witness in its original order, even when the active
    # side flips. Store only boundary calls for each continuous run.
    pairs = {}
    for match in _overlaps(items):
        (a, b), (c, d) = match
        left, right = a["log_alias"], c["log_alias"]
        identity = (left, right) if left < right else (right, left)
        start = max(a["timestamp_ms"], c["timestamp_ms"])
        end = min(b["timestamp_ms"], d["timestamp_ms"])
        if identity not in pairs:
            relation = (
                "direct"
                if parents[left] == right or parents[right] == left
                else "siblings"
                if parents[left] and parents[left] == parents[right]
                else "branches"
            )
            pairs[identity] = dict(
                dialog=key[0],
                project=key[1],
                task=key[2],
                relation=relation,
                overlap_ms=end - start,
                evidence=[
                    dict(
                        stream=a["log_alias"],
                        first=a["call_index"],
                        last=b["call_index"],
                    )
                    for a, b in match
                ],
                runs=[],
                total_ms=0,
                fragments=0,
            )
        episode = pairs[identity]
        if episode["evidence"][0]["stream"] != left:
            match = match[::-1]
        runs = episode["runs"]
        # Endpoints within one stream never overlap. Equality here means
        # consecutive positive fragments, not a zero-length intersection.
        if runs and start == runs[-1]["end_ms"]:
            run = runs[-1]
            run["end_ms"] = end
            first, second = run["evidence"]
            first["last"] = match[0][1]["call_index"]
            second["last"] = match[1][1]["call_index"]
        else:
            run = dict(
                start_ms=start,
                end_ms=end,
                fragments=0,
                evidence=[
                    dict(
                        stream=a["log_alias"],
                        first=a["call_index"],
                        last=b["call_index"],
                    )
                    for a, b in match
                ],
            )
            runs.append(run)
        if facts is not None:
            run.setdefault("similarity", []).append(
                {"_indices": tuple(b["call_index"] for _, b in match)}
            )
        run["fragments"] += 1
        episode["fragments"] += 1
        episode["total_ms"] += end - start
    for episode in pairs.values():
        runs = episode["runs"]
        episode["longest_index"] = max(
            range(len(runs)), key=lambda i: runs[i]["end_ms"] - runs[i]["start_ms"]
        )
    return list(pairs.values())


RELATIONS = ("direct", "siblings", "branches")


def _endpoints(episode):
    # Each run spans consecutive source intervals. The first call opens the
    # first interval. All subsequent calls close one of the included intervals.
    return {
        (side["stream"], index)
        for run in episode["runs"]
        for side in run["evidence"]
        for index in range(side["first"] + 1, side["last"] + 1)
    }


def _aggregate(episodes, usage, parts, category):
    ends = set()
    events = []
    for episode in episodes:
        if parts is None:
            ends.update(_endpoints(episode))
        left, right = (side["stream"] for side in episode["evidence"])
        for run in episode["runs"]:
            events.append((run["start_ms"], 1, left, right))
            events.append((run["end_ms"], -1, left, right))

    # Multiple simultaneous pairs can share one stream. Reference counts
    # keep it active until its final pair ends. Ends precede starts on ties.
    active = Counter()
    previous = None
    duration = peak = intervals = 0
    for time, change, left, right in sorted(events):
        if active:
            duration += time - previous
        elif previous is None or previous < time:
            intervals += 1
        for stream in (left, right):
            active[stream] += change
            if not active[stream]:
                del active[stream]
        peak = max(peak, len(active))
        previous = time
    return dict(
        pairs=len(episodes),
        intervals=intervals,
        union_ms=duration,
        peak_streams=peak,
        # Each ending call belongs to exactly one (dialog, project, task).
        # Time windows may overlap across tasks, so only endpoints are additive.
        calls=len(ends) if parts is None else sum(p[category]["calls"] for p in parts),
        uncached=sum(usage[key] for key in ends)
        if parts is None
        else sum(p[category]["uncached"] for p in parts),
    )


def _comparison(episodes, usage, scope_u, parts=None):
    overall = _aggregate(episodes, usage, parts, "all")
    result = dict(scope_uncached=scope_u, all=overall)
    for relation in RELATIONS:
        subset = [e for e in episodes if e["relation"] == relation]
        result[relation] = (
            overall.copy()
            if len(subset) == len(episodes)
            else _aggregate(subset, usage, parts, relation)
        )
    return result


def summarize(tree, calls, broken=(), *, facts=None):
    sizes = Counter(g["group_alias"] for g in tree)
    unreliable = {g["group_alias"] for g in tree if g.get("link_issue") or g["orphan"]}
    counts = Counter()
    dialog_u = Counter()
    task_u = Counter()
    by_dialog = defaultdict(list)
    parts = defaultdict(list)
    windows = defaultdict(list)
    tasks = defaultdict(set)

    def eligible():
        for i, row in enumerate(calls):
            group = row["group_alias"]
            dialog_u[group] += row["uncached"]
            if group in unreliable:
                counts["unreliable"] += 1
            elif sizes[group] < 2:
                counts["single"] += 1
            elif row["project_alias"] == "P00" or not row["task_alias"]:
                counts["missing"] += 1
            else:
                task_u[group, row["project_alias"], row["task_alias"]] += row[
                    "uncached"
                ]
                counts["eligible"] += 1
                yield i, row

    for a, b in _intervals(eligible(), broken, counts):
        key = a["group_alias"], a["project_alias"], a["task_alias"]
        windows[key].append((a, b))
        tasks[key].add(a["log_alias"])

    episodes = []
    summaries = []
    parents = {g["log_alias"]: g["parent"] for g in tree}
    interval_count = sum(map(len, windows.values()))
    for key in sorted(windows):
        items = windows.pop(key)
        usage = {}
        if len(tasks[key]) < 2:
            continue
        examples = _task_episodes(key, items, parents, facts)
        if facts is not None and examples:
            from .similarity import annotate

            annotate(examples, items, facts)
        if examples:
            for _, b in items:
                usage[b["log_alias"], b["call_index"]] = b["uncached"]
            for e in examples:
                ends = _endpoints(e)
                e["calls"] = len(ends)
                e["uncached"] = sum(usage[i] for i in ends)
        episodes.extend(examples)
        by_dialog[key[0]].extend(examples)
        parts[key[0]].append(_comparison(examples, usage, task_u[key]))
        summaries.append(
            dict(
                dialog=key[0],
                project=key[1],
                task=key[2],
                streams=len(tasks[key]),
                comparison=parts[key[0]][-1],
                pairs=len(examples),
                runs=sum(len(e["runs"]) for e in examples),
                fragments=sum(e["fragments"] for e in examples),
            )
        )
    dialogs = {
        group: _comparison(by_dialog[group], None, u, parts[group])
        for group, u in dialog_u.items()
    }
    if len(dialogs) == 1:
        from copy import deepcopy

        snapshot = deepcopy(next(iter(dialogs.values())))
    else:
        snapshot = _comparison(
            episodes,
            None,
            sum(dialog_u.values()),
            [row["comparison"] for row in summaries],
        )
    return dict(
        version=3,
        **({"similarity_version": 1} if facts is not None else {}),
        snapshot=snapshot,
        dialogs=dialogs,
        max_gap_ms=MAX_GAP_MS,
        coverage=dict(counts),
        shared_tasks=len(summaries),
        overlapping_tasks=sum(t["pairs"] > 0 for t in summaries),
        intervals=interval_count,
        tasks=summaries,
        episodes=episodes,
    )
