"""Bounded numeric summaries for the experiment calendar."""

import math

DAY = 86_400_000
LIMIT = 2**53 - 1


def percentiles(values):
    """Linear interpolation at (n - 1) * p, including the endpoints."""
    ordered = sorted(values)
    if not ordered:
        return None
    result = []
    for percent in (50, 75, 90, 95):
        i, remainder = divmod((len(ordered) - 1) * percent, 100)
        low = ordered[i]
        result.append(
            low if not remainder else low + (ordered[i + 1] - low) * remainder / 100
        )
    return result


def summarize(tasks, start, end):
    """Use only calls belonging to the already selected completed root tasks."""
    days = [None] * 7
    totals, calls = [], []
    for task in tasks:
        total = 0
        for row in task:
            t = row["timestamp_ms"]
            if not start <= t < end:
                raise ValueError("Call outside measurement")
            i = (t - start) // DAY
            if days[i] is None:
                days[i] = dict(calls=0, u=0, cached=0, child_calls=0, child_u=0)
            bucket = days[i]
            bucket["calls"] += 1
            u = row["uncached"]
            bucket["u"] += u
            bucket["cached"] += row["cached"]
            if row["child"]:
                bucket["child_calls"] += 1
                bucket["child_u"] += u
            calls.append(u)
            total += u
        totals.append(total)
    return dict(days=days, task_u=percentiles(totals), call_u=percentiles(calls))


def public_summary(sample):
    """Rebuild a fixed allowlist. Never embed arbitrary experiment storage in HTML."""
    if not isinstance(sample, dict):
        return None
    data = sample.get("distribution")
    if not isinstance(data, dict):
        return None
    raw = data.get("days")
    if not isinstance(raw, list) or len(raw) != 7:
        return None
    days = []
    for row in raw:
        if row is None:
            days.append(None)
            continue
        if not isinstance(row, dict):
            return None
        day = {
            k: row.get(k) for k in ("calls", "u", "cached", "child_calls", "child_u")
        }
        if any(type(v) is not int or not 0 <= v <= LIMIT for v in day.values()):
            return None
        if (
            not day["calls"]
            or day["child_calls"] > day["calls"]
            or day["child_u"] > day["u"]
        ):
            return None
        days.append(day)
    tasks = sample.get("tasks")
    count = sum(d["calls"] for d in days if d)
    if (
        type(tasks) is not int
        or not 0 <= tasks <= count <= LIMIT
        or bool(tasks) != bool(count)
    ):
        return None
    if sum(d["u"] + d["cached"] for d in days if d) > LIMIT:
        return None
    result = dict(days=days, tasks=tasks, partial=sample.get("partial") is not False)
    for key in ("task_u", "call_u"):
        values = data.get(key)
        if not count and values is None:
            result[key] = None
            continue
        if not isinstance(values, list) or len(values) != 4 or not count:
            return None
        if any(
            type(x) not in (int, float) or not 0 <= x <= LIMIT or not math.isfinite(x)
            for x in values
        ):
            return None
        if values != sorted(values):
            return None
        result[key] = values
    return result
