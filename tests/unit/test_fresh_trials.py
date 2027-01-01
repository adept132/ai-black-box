import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def scorer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import fresh_trials

    return fresh_trials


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


def example(n=20):
    plan = []
    trials = []
    for i in range(n):
        common = dict(
            task=f"private{i}",
            snapshot="s",
            model="m",
            settings="effort",
            brief="b",
            query="q",
            log="log",
        )
        sources = {"A": "five", "B": "adaptive"}
        plan.append(
            dict(common, sources=sources, status="eligible", chars=dict(A=40, B=40))
        )
        runs = []
        for j, m in enumerate("BAAB" if i % 2 else "ABBA"):
            runs.append(
                dict(
                    {k: v for k, v in common.items() if k != "task"},
                    session=f"private{i}-{j}",
                    mode=m,
                    status="graded",
                    result=grade(m == "B" or i < 5),
                    ms=10,
                    usage=dict(input=100 if m == "A" else 90, cached=50, output=8),
                    cap=4000,
                    source=sources[m],
                    chars=40,
                )
            )
        trials.append(
            dict(
                common,
                sources=sources,
                base=grade(False),
                reference=grade(True),
                runs=runs,
            )
        )
    return dict(prior=["old"], limit=80, plan=plan, trials=trials)


def test_exact_task_test(scorer):
    assert scorer.sign_flip([2, 2, 2, 2, 2]) == 1 / 16
    assert scorer.sign_flip([-1, 1]) == 1
    out = scorer.score(example())
    assert "private" not in json.dumps(out)
    assert out["quality_signal"] and out["savings_signal"]
    assert out["matched_tasks"] == 5
    assert out["paired"]["A"]["accepted"] == 10
    assert out["paired"]["B"]["accepted"] == 40


def test_short_panel(scorer):
    out = scorer.score(example(19))
    assert not out["quality_signal"] and not out["savings_signal"]


def test_no_eligible(scorer):
    data = example(1)
    data["plan"][0]["status"] = "no_contrast"
    data["trials"] = []
    assert scorer.score(data)["attempts"] == 0


def test_infra_and_empty(scorer):
    data = example()
    rows = data["trials"][0]["runs"]
    rows[1].update(status="infra", result=None)
    rows[2].update(status="empty", result=None)
    out = scorer.score(data)
    assert not out["quality_signal"] and not out["savings_signal"]
    assert out["pairs"]["excluded"] == out["pairs"]["lost"] == 1
    assert out["all_runs"]["B"]["input"] == 3600
    assert out["paired"]["B"]["empty"] == 1


def test_more_output_and_regressions(scorer):
    data = example()
    data["trials"][7]["runs"][0]["usage"]["output"] += 1
    assert not scorer.score(data)["savings_signal"]
    data["trials"][7]["runs"][0]["result"] = dict(grade(False), failed=["b" * 24])
    assert not scorer.score(data)["quality_signal"]


@pytest.mark.parametrize(
    "change",
    [
        dict(mode="A"),
        dict(session="private0-0"),
        dict(log="other"),
        dict(query="other"),
        dict(snapshot="other"),
        dict(source="other"),
        dict(model="other"),
        dict(chars=4001),
        dict(cap=4001),
        dict(chars=False),
        dict(result=dict(grade(True), passed=3)),
    ],
)
def test_invalid(scorer, change):
    data = example(1)
    data["trials"][0]["runs"][1].update(change)
    with pytest.raises(ValueError):
        scorer.score(data)


def test_reuse_or_selection(scorer):
    data = example(2)
    data["trials"].reverse()
    with pytest.raises(ValueError):
        scorer.score(data)
    data["trials"].reverse()
    data["prior"].append("private1")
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
