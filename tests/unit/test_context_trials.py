import json
from pathlib import Path

import pytest


@pytest.fixture
def ctx(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import context_trials

    return context_trials


def sample():
    rows = []
    for i, m in enumerate("ABBAMFKN"):
        rows.append(
            dict(
                session="secret" + str(i),
                task="private",
                snapshot="s",
                grader="g",
                source="synthetic",
                model="model",
                settings="settings",
                rules="r",
                search="q",
                handoff="h",
                position=i % 2 + 1,
                repeat=2 if i in (2, 3) else 1,
                mode=m,
                mcp=m in "AB",
                instruction=m != "A",
                status="graded",
                marker=True,
                evidence=True,
                retained=m in "FK",
                input=20,
                cached=10,
                output=5,
                ms=99,
                calls=int(m in "AB"),
                errors=0,
                chars=0 if m in "MN" else 15,
                passed=int(m != "A"),
                tests=1,
            )
        )
    return rows


def test_pairs(ctx):
    rows = sample()
    got = ctx.compare(rows)
    assert got["repeatability"]["repeated_gain"] == 1
    assert got["contrasts"]["instruction"]["outcomes"]["gained"] == 2
    assert got["contrasts"]["checkpoint"]["delta"]["retained"] == 1
    assert got["contrasts"]["mcp"]["delta"]["calls"] == 1
    assert got["contrasts"]["compression"]["delta"]["retained"] == 0
    assert "private" not in json.dumps(got) and "secret" not in json.dumps(got)
    rows[2]["passed"] = 0
    rows[3]["passed"] = 1
    changed = ctx.compare(rows)
    assert changed["repeatability"]["mixed"] == 1
    assert changed["contrasts"]["instruction"]["outcomes"]["lost"] == 1


def test_gaps(ctx):
    rows = sample()
    rows[1]["errors"] = 1
    rows[2]["status"] = "invalid_edit"
    got = ctx.compare(rows)
    assert got["infra"]["B"] == 1
    assert got["contrasts"]["instruction"]["outcomes"]["excluded"] == 1
    assert got["repeatability"]["incomplete"] == 1
    assert got["totals"]["B"]["accepted"] == 0
    assert ctx.compare(rows[:1])["repeatability"]["incomplete"] == 1


@pytest.mark.parametrize(
    "bad",
    [
        dict(snapshot="old"),
        dict(settings="x"),
        dict(source="api"),
        dict(marker=1),
        dict(cached=21),
        dict(ms=True),
        dict(errors=2),
        dict(instruction=True),
        dict(session="secret1"),
        dict(tests=2),
        dict(position=2),
        dict(mcp=False),
        dict(retained=True),
    ],
)
def test_incompatible(ctx, bad):
    rows = sample()
    rows[0].update(bad)
    with pytest.raises(ValueError):
        ctx.compare(rows)


def test_counterbalance(ctx):
    rows = sample()
    rows[2]["position"], rows[3]["position"] = 2, 1
    with pytest.raises(ValueError):
        ctx.compare(rows)


def test_checkpoint(ctx):
    source = "\nentry.py L3\nreadInput(data)\nother()\n"
    record = ctx.checkpoint(source, ["input"], 4)
    assert record["truncated"]
    assert ctx.restore(record, source) == "entry.py L3\nread"
    with pytest.raises(ValueError):
        ctx.restore(record, source + "changed")
    with pytest.raises(ValueError):
        ctx.checkpoint("no header", ["input"])
