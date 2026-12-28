import json
from statistics import median, quantiles

import pytest

from ai_black_box.actions import WEEK
from ai_black_box.projects import _calendar_entry
from ai_black_box.window_metrics import DAY, percentiles, public_summary, summarize


def reference(values):
    centiles = quantiles(values, n=100, method="inclusive")
    return [median(values), centiles[74], centiles[89], centiles[94]]


@pytest.mark.parametrize("offset", [-WEEK, 0])
def test_window_matches_independent_calculation(offset):
    # Different distributions on the two sides of a non-midnight boundary.
    start = 1772955000123 + offset
    tasks = []
    for i in range(27):
        task = []
        for j in range(1 + i % 5):
            task.append(
                dict(
                    timestamp_ms=start + (i % 7) * DAY + 100 * j,
                    uncached=(i + 1) ** 2 * (j + 1) if offset else 500 - i - j,
                    cached=10 + j,
                    child=j % 2 == 1,
                )
            )
        tasks.append(task)
    result = summarize(tasks, start, start + WEEK)
    calls = [c for t in tasks for c in t]
    assert result["task_u"] == pytest.approx(
        reference([sum(c["uncached"] for c in t) for t in tasks])
    )
    assert result["call_u"] == pytest.approx(reference([c["uncached"] for c in calls]))
    for i, day in enumerate(result["days"]):
        rows = [
            c
            for c in calls
            if start + i * DAY <= c["timestamp_ms"] < start + (i + 1) * DAY
        ]
        assert day == dict(
            calls=len(rows),
            cached=sum(c["cached"] for c in rows),
            u=sum(c["uncached"] for c in rows),
            child_calls=sum(c["child"] for c in rows),
            child_u=sum(c["uncached"] for c in rows if c["child"]),
        )


def test_gap_zero_and_boundaries():
    def row(t, u):
        return dict(timestamp_ms=t, uncached=u, cached=0, child=False)

    data = summarize([[row(0, 0), row(DAY, 2), row(WEEK - 1, 4)]], 0, WEEK)
    assert data["days"][0]["u"] == 0 and data["days"][1]["u"] == 2
    assert data["days"][2] is None and data["days"][-1]["u"] == 4
    assert data["task_u"] == [6] * 4 and percentiles([]) is None
    for t in (-1, WEEK):
        with pytest.raises(ValueError):
            summarize([[row(t, 1)]], 0, WEEK)
    assert summarize([], 0, WEEK)["days"] == [None] * 7


def test_series_is_whitelisted_and_not_restored_after_cancellation():
    data = summarize(
        [[dict(timestamp_ms=0, uncached=1, cached=2, child=True)]], 0, WEEK
    )
    data["days"][0]["text"] = "PRIVATE"
    data["path"] = "PRIVATE"
    sample = dict(distribution=data, tasks=1, partial=True)
    item = dict(
        start=WEEK,
        status="active",
        action="handoff",
        before=sample,
        checked=WEEK + 1,
        after=sample,
    )
    row = _calendar_entry(item, "P01", 2 * WEEK)
    assert row["series"][0]["partial"] and "PRIVATE" not in json.dumps(row)
    assert "series" not in _calendar_entry(
        dict(item, status="cancelled"), "P01", 2 * WEEK
    )
    assert public_summary(dict(tasks=12)) is None
    data["call_u"][1] = "PRIVATE"
    assert public_summary(sample) is None
    data["call_u"] = [1] * 4
    data["days"][0]["child_calls"] = 2
    assert public_summary(sample) is None
