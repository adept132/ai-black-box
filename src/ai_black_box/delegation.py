"""Compare observed call intervals, never inferred working time or savings."""

from collections import Counter, defaultdict

from .episodes import MAX_GAP_MS


def _intervals(calls, broken):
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
                and row["gap_ms"] == delta
                and 0 < delta <= MAX_GAP_MS
                and row["new_turn"] is False
                and not row["compacted"]
                and i not in broken
            ):
                yield prev, row
        prev = row


def _overlaps(intervals):
    # Intervals from a single stream cannot overlap each other.
    active = {}
    seen = set()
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
            key = tuple(sorted((stream, other)))
            if other != stream and key not in seen:
                seen.add(key)
                yield interval, (start, end)
        active[stream] = start, end


def summarize(tree, calls, broken=()):
    sizes = Counter(g["group_alias"] for g in tree)
    unreliable = {g["group_alias"] for g in tree if g.get("link_issue") or g["orphan"]}
    counts = Counter()
    windows = defaultdict(list)
    tasks = defaultdict(set)

    def eligible():
        for i, row in enumerate(calls):
            group = row["group_alias"]
            if group in unreliable:
                counts["unreliable"] += 1
            elif sizes[group] < 2:
                counts["single"] += 1
            elif row["project_alias"] == "P00" or not row["task_alias"]:
                counts["missing"] += 1
            else:
                counts["eligible"] += 1
                yield i, row

    for a, b in _intervals(eligible(), broken):
        key = a["group_alias"], a["project_alias"], a["task_alias"]
        windows[key].append((a, b))
        tasks[key].add(a["log_alias"])

    episodes = []
    shared = overlapping = 0
    parents = {g["log_alias"]: g["parent"] for g in tree}
    for key, items in sorted(windows.items()):
        if len(tasks[key]) < 2:
            continue
        shared += 1
        for index, match in enumerate(_overlaps(items)):
            if index == 0:
                overlapping += 1
            left, right = (a["log_alias"] for a, b in match)
            relation = (
                "direct"
                if parents[left] == right or parents[right] == left
                else "siblings"
                if parents[left] and parents[left] == parents[right]
                else "branches"
            )
            start = max(a["timestamp_ms"] for a, b in match)
            end = min(b["timestamp_ms"] for a, b in match)
            episodes.append(
                dict(
                    dialog=key[0],
                    relation=relation,
                    project=key[1],
                    task=key[2],
                    overlap_ms=end - start,
                    evidence=[
                        dict(
                            stream=a["log_alias"],
                            first=a["call_index"],
                            last=b["call_index"],
                        )
                        for a, b in match
                    ],
                )
            )
    return dict(
        version=1,
        max_gap_ms=MAX_GAP_MS,
        coverage=dict(counts),
        shared_tasks=shared,
        overlapping_tasks=overlapping,
        intervals=sum(map(len, windows.values())),
        episodes=episodes,
    )
