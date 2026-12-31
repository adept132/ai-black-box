import json
from pathlib import Path

import pytest


@pytest.fixture
def scorer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import delegation_replay

    return delegation_replay


def trials():
    rows = []
    for mode in "ABCDE":
        nodes = []
        for n in range(1 if mode == "A" else 3):
            nodes.append(
                dict(
                    id=f"{mode}{n}",
                    parent=f"{mode}{n - 1}" if n else None,
                    complete=True,
                    input=100,
                    cached=20,
                    output=4,
                    report_chars=10,
                    calls=[["secret", "same"], ["secret", str(n)]],
                )
            )
        rows.append(
            dict(
                mode=mode,
                task="private",
                repeat=0,
                source="synthetic",
                snapshot="s",
                model="m",
                settings="f",
                grader="g",
                sessions=len(nodes),
                nodes=nodes,
                ms=25,
                passed=1,
                failed=0,
                tests=1,
                accepted=mode != "B",
            )
        )
    return rows


def test_full_tree(scorer):
    rows = trials()
    got = scorer.compare(rows)
    b = got["totals"]["B"]
    assert b["uncached"] == 240 and b["child_uncached"] == 160 and b["output"] == 12
    assert b["cross_both"] == 2 and b["cross_command"] == 2 and b["report_chars"] == 20
    assert got["vs_solo"]["B"]["lost"] == 1
    assert got["changes"]["BC"]["gained"] == 1
    assert set(got["changes"]) == {"BC", "CE", "ED"}
    rows[3]["nodes"][2]["input"] -= 15
    assert scorer.compare(rows)["changes"]["ED"]["uncached"] == -15
    assert scorer.compare(rows[:4])["changes"]["CD"]["uncached"] == -15
    assert "private" not in json.dumps(got) and "secret" not in json.dumps(got)
    assert scorer.compare(rows[:4])["groups"] == 1


@pytest.mark.parametrize(
    "bad",
    [
        {"sessions": 2},
        {"snapshot": "changed"},
        {"grader": "other"},
        {"source": "api"},
        {"ms": True},
        {"failed": 1},
        {"mode": "C"},
    ],
)
def test_unmatched(scorer, bad):
    rows = trials()
    rows[1].update(bad)
    with pytest.raises(ValueError):
        scorer.compare(rows)


@pytest.mark.parametrize(
    "bad",
    [
        {"parent": "B2"},
        {"parent": None},
        {"parent": "missing"},
        {"complete": False},
        {"cached": 101},
        {"id": "B0"},
        {"calls": [["cmd"]]},
    ],
)
def test_bad_tree(scorer, bad):
    rows = trials()
    rows[1]["nodes"][1].update(bad)
    with pytest.raises(ValueError):
        scorer.compare(rows)


def test_missing_or_reused(scorer):
    rows = trials()
    with pytest.raises(ValueError):
        scorer.compare(rows[:3])
    with pytest.raises(ValueError):
        scorer.compare(rows + [r | {"repeat": 1} for r in trials()])
