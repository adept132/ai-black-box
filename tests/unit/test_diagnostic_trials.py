import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def scorer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import diagnostic_trials

    return diagnostic_trials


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
    common = dict(
        snapshot="s",
        model="m",
        settings="effort",
        brief="b",
        source="frozen",
        log="raw",
    )
    runs = []
    for i, m in enumerate("ABCCBA"):
        calls = 1 if m == "C" else 2 if i == 1 else 0
        runs.append(
            dict(
                common,
                session=f"private{i}",
                mode=m,
                status="graded",
                result=grade(i != 0),
                ms=10 + i,
                usage=dict(input=200 + i, cached=150, output=8),
                requests=calls,
                delivered=calls,
                errors=0,
                view="short" if m == "B" else "raw",
                sizes=[40, 30],
            )
        )
    return [
        dict(
            common,
            task="private",
            runs=runs,
            base=grade(False),
            reference=grade(True),
            sizes=[40, 30],
            filtered=True,
            view="short",
            short=100,
            raw=700,
            messages=1,
            locations=2,
        )
    ]


def test_cost_and_quality(scorer):
    stats = scorer.score(example())
    assert "private" not in json.dumps(stats)
    assert stats["filter"] == stats["changed"]
    assert stats["filter"]["outcomes"]["gained"] == 1
    assert stats["mcp"]["matched"][1]["accepted"] == 1
    assert stats["mcp"]["variant"]["diagnostic_chars"] == 1400
    assert stats["mcp"]["median_delta"]["uncached"] == 0
    b = stats["filter"]["variant"]
    assert b["reveals"] == 2 and b["reopened"] == 1
    assert b["diagnostic_chars"] == 1600 and b["initial_chars"] == 200
    assert b["missing_messages"] == 2 and b["remaining_messages"] == 1
    assert b["remaining_locations"] == 2


def test_edit_defect_keeps_pair_and_cost(scorer):
    data = example()
    data[0]["runs"][1]["result"] = dict(grade(False), diagnostic=["SyntaxError"])
    result = scorer.score(data)
    assert result["filter"]["outcomes"]["excluded"] == 0
    assert result["filter"]["outcomes"]["both_fail"] == 1
    assert result["filter"]["variant"]["edit_defect"] == 1
    assert result["filter"]["variant"]["input"] == 405


def test_incomplete_delivery_only_excludes_affected_pair(scorer):
    data = example()
    rows = data[0]["runs"]
    rows[2].update(status="infra", result=None, errors=1, delivered=0, sizes=[40])
    rows[4].update(status="empty", result=None)
    result = scorer.score(data)
    assert result["filter"]["outcomes"]["excluded"] == 0
    assert result["filter"]["variant"]["empty"] == 1
    assert result["mcp"]["outcomes"]["excluded"] == 1
    assert result["all_runs"]["C"]["input"] == 405
    assert result["mcp"]["variant"]["input"] == 203


def test_fallback(scorer):
    data = example()
    data[0].update(filtered=False, view="raw", short=700, messages=0, locations=0)
    for r in data[0]["runs"]:
        if r["mode"] == "B":
            r.update(view="raw", requests=0, delivered=0)
    stats = scorer.score(data)
    assert stats["filter"] == stats["fallback"]
    assert stats["filtered_tasks"] == 0


def test_loss(scorer):
    assert scorer.diagnostic_loss("a.py:1 b.py:2", ["a", "a"], "a.py:1") == dict(
        messages=1, locations=1
    )
    assert scorer.diagnostic_loss("raw", ["structured"], "raw") == dict(
        messages=0, locations=0
    )


@pytest.mark.parametrize(
    "change",
    [
        dict(mode="A"),
        dict(session="private0"),
        dict(log="other"),
        dict(view="short"),
        dict(snapshot="other"),
        dict(source="other"),
        dict(model="other"),
        dict(sizes=[40]),
        dict(sizes=[40, 31]),
        dict(delivered=0),
        dict(errors=1),
        dict(requests=True),
        dict(result=dict(grade(True), passed=3)),
    ],
)
def test_invalid(scorer, change):
    data = example()
    data[0]["runs"][2].update(change)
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
