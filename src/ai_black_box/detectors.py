from datetime import datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo


def classify(x):
    gap = x["gap_ms"]
    large = x["input"] >= 100000
    low = x["cached"] * 4 < x["input"]
    comp = x["compacted"]
    x["class"] = (
        "A"
        if large and low and gap is not None and gap >= 1800000
        else "B"
        if comp
        else "C"
        if x["uncached"] >= 50000
        else "D"
    )
    flags = []
    same = x["new_turn"] is False and not comp and gap is not None
    if same and large and not x["cached"] and 0 <= gap <= 60000:
        flags.append("quick_zero")
    if same and not x["has_image"] and x["tool_chars"] >= 8000:
        flags.append("large_tool")
    x["flags"] = flags
    x["pause_bin"] = (
        sum(gap >= m * 60000 for m in (5, 30, 60))
        if x["new_turn"] and large and not comp and gap is not None
        else None
    )
    x["low"] = low


def stats(rows):
    return dict(
        low=sum(x["low"] for x in rows),
        n=len(rows),
        median=median(x["uncached"] for x in rows) if rows else None,
    )


def comparisons(rows, start, end, zone):
    z = ZoneInfo(zone)
    last = datetime.fromtimestamp(end / 1000, z).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    bounds = [int((last - timedelta(days=d)).timestamp() * 1000) for d in (14, 7, 0)]
    result = dict(
        intervals=[stats([x for x in rows if x["pause_bin"] == i]) for i in range(4)],
        weeks=[],
        bounds=bounds,
    )
    if bounds[0] >= start:
        for a, b in zip(bounds[:-1], bounds[1:], strict=True):
            result["weeks"].append(
                stats(
                    [
                        x
                        for x in rows
                        if a <= x["timestamp_ms"] < b and (x["pause_bin"] or 0) >= 2
                    ]
                )
            )
    return result
