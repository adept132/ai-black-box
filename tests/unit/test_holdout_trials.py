import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def scorer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import holdout_trials

    return holdout_trials


def grade(success):
    return dict(
        status="pass" if success else "fail",
        code=int(not success),
        skipped=0,
        errors=0,
        passed=int(success),
        failed=[] if success else ["a" * 24],
        cases="c" * 24,
        diagnostic=[],
    )


def example():
    plan = []
    trials = []
    for i, order in enumerate(("ABBA", "BAAB")):
        key = "private" + str(i)
        common = dict(
            task=key,
            snapshot="s",
            brief="b",
            model="m",
            settings="x",
            search="f",
            contract="k",
        )
        plan.append(
            dict(
                **common,
                split="holdout",
                order=order,
                status="eligible",
                single=False,
                multiple=True,
            )
        )
        runs = []
        for j, m in enumerate(order):
            row = common.copy()
            if m == "A":
                row["contract"] = None
            row.update(
                mode=m,
                session=key + str(j),
                usage=dict(input=100, cached=30, output=10),
                ms=5,
                status="graded",
                result=grade(m == "B" or j == 0),
            )
            runs.append(row)
        trials.append(
            dict(
                **common,
                origin="prior_source",
                base=grade(False),
                reference=grade(True),
                runs=runs,
            )
        )
    return dict(plan=plan, trials=trials, budget=8)


def test_distinct_units(scorer):
    g = scorer.score(example())
    assert g["task_deltas"] == [1, 2] and g["sign_flip_p"] == 0.5
    assert g["matched"]["A"]["uncached"] == 70 and g["A"]["uncached"] == 280
    assert g["by_order"]["BA"]["gained"] == 2
    assert g["retrieval"]["gained"] == 2
    assert "private" not in json.dumps(g)


def test_incomplete(scorer):
    r = example()
    r["trials"][0]["runs"][0].update(status="infra", result=None)
    g = scorer.score(r)
    assert g["matched"] is None and g["pairs"]["excluded"] == 1
    assert g["incomplete_tasks"] == 1 and g["B"]["attempts"] == 4


def test_screened(scorer):
    r = example()
    r["trials"] = []
    for p in r["plan"]:
        p["status"] = "no_contrast"
    g = scorer.score(r)
    assert g["excluded"]["no_contrast"] == 2 and not g["attempts"]


@pytest.mark.parametrize(
    "bad",
    [
        dict(split="development"),
        dict(order="BAAB"),
        dict(status="unsafe"),
        dict(search="other"),
        dict(single=1),
        dict(task="private1"),
    ],
)
def test_reject(scorer, bad):
    r = example()
    r["plan"][0].update(bad)
    with pytest.raises(ValueError):
        scorer.score(r)


def test_limits(scorer):
    r = example()
    with pytest.raises(ValueError):
        scorer.score(r | dict(budget=7))
    r["trials"][0]["origin"] = "reference"
    with pytest.raises(ValueError):
        scorer.score(r)


def test_cli(scorer, tmp_path):
    path = tmp_path / "receipt.json"
    path.write_text(json.dumps(example()), "utf8")
    run = subprocess.run(
        [sys.executable, scorer.__file__, path], check=True, capture_output=True
    )
    assert not run.stderr and b"private" not in run.stdout
    assert json.loads(run.stdout)["attempts"] == 8
