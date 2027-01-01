import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def scorer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import live_search

    return live_search


def grade(ok):
    return dict(
        status="pass" if ok else "fail",
        code=int(not ok),
        skipped=0,
        errors=0,
        passed=1 + int(ok),
        failed=[] if ok else ["a" * 24],
        cases="c" * 24,
        diagnostic=[],
    )


def example():
    common = dict(snapshot="s", brief="b", model="m", settings="x", search="terms")
    rows = [
        dict(
            common,
            mode=m,
            session=f"private{i}",
            cap=4000,
            sizes=[100] * 5 if m == "A" else [1000] * 4,
            requests=0 if m == "A" else 3,
            errors=0,
            hit=m == "B",
            wrong_subsystem=False,
            ms=10,
            status="graded",
            result=grade(i != 0),
            usage=dict(input=40, cached=30, output=5),
        )
        for i, m in enumerate("ABBA")
    ]
    return [
        dict(
            common, task="private", base=grade(False), reference=grade(True), runs=rows
        )
    ]


def test_quality_and_cost(scorer):
    result = scorer.score(example())
    assert "private" not in json.dumps(result)
    assert result["by_order"] == {"AB": {"gained": 1}, "BA": {"both_pass": 1}}
    assert result["task_outcomes"] == {"better": 1}
    assert result["matched"]["B"]["uncached"] == 10
    assert result["all_runs"]["B"]["chars"] == 8000
    assert result["paired"]["A"]["accepted"] == 1


def test_exclude_infrastructure_keep_costs(scorer):
    data = example()
    rows = data[0]["runs"]
    rows[1].update(
        sizes=[1000],
        hit=False,
        requests=1,
        errors=1,
        status="infra",
        result=None,
        ms=None,
    )
    rows[2].update(status="empty", result=None)
    rows[3].update(status="invalid_edit", result=None, wrong_subsystem=True)
    result = scorer.score(data)
    assert result["pairs"]["excluded"] == result["pairs"]["both_fail"] == 1
    assert result["matched"] is None
    b = result["all_runs"]["B"]
    assert b["empty"] == b["tool_failures"] == b["missing_ms"] == 1
    assert b["input"] == 80 and b["invalid"] == 0
    assert result["paired"]["A"]["wrong_subsystem"] == 1
    assert result["task_outcomes"] == {"incomplete": 1}


def test_regression(scorer):
    data = example()
    rows = data[0]["runs"]
    rows[1]["result"] = dict(grade(False), failed=["b" * 24])
    rows[2].update(status="infra", usage=None, result=None)
    result = scorer.score(data)
    assert result["all_runs"]["B"]["missing_usage"] == 1
    assert result["paired"]["B"]["regressions"] == 1
    assert result["paired"]["B"]["resolved"] == 1
    assert not result["paired"]["B"]["accepted"]


@pytest.mark.parametrize(
    "change",
    [
        dict(mode="A"),
        dict(session="private0"),
        dict(model="other"),
        dict(snapshot="other"),
        dict(search="other"),
        dict(cap=4001),
        dict(sizes=[4001]),
        dict(sizes=[999] * 4),
        dict(hit=False),
        dict(requests=4),
        dict(sizes=[1] * 5),
        dict(requests=2),
        dict(errors=4),
        dict(hit=1),
        dict(result=dict(grade(True), passed=1)),
        dict(ms=None),
        dict(usage=dict(input=1, cached=2, output=2)),
    ],
)
def test_reject(scorer, change):
    data = example()
    data[0]["runs"][1].update(change)
    with pytest.raises(ValueError):
        scorer.score(data)


def test_cli_rejects_duplicate_keys(scorer, tmp_path):
    path = tmp_path / "input"
    path.write_text('{"private":0,"private":1}')
    result = subprocess.run(
        [sys.executable, scorer.__file__, path], capture_output=True
    )
    assert (
        result.returncode == 2 and not result.stdout and b"private" not in result.stderr
    )
