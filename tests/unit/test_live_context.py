import itertools
import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools"


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    import live_context

    return live_context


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
    tasks = []
    for i, order in enumerate(list(itertools.permutations("ABC")) * 2):
        task = dict(
            task=f"private{i}",
            control=i < 2,
            base=grade(False),
            reference=grade(True),
            runs=[],
        )
        for j, m in enumerate(order + order[::-1]):
            row = dict(
                session=f"private{i}-{j}",
                status="graded",
                ms=21,
                usage=dict(input=100, cached=20, output=10),
                result=grade(i < 6 or m == "C"),
            )
            task["runs"].append(
                dict(
                    mode=m,
                    source="private" + ("B" if m == "B" else "A"),
                    initial=100,
                    extra=0,
                    fragments=0,
                    search_ms=0,
                    steps=[row],
                )
            )
        tasks.append(task)
    return tasks


def test_fixed_panel(api):
    report = api.score(example())
    assert report["solved_tasks"] == {"A": 6, "B": 6, "C": 12}
    assert report["totals"]["A"]["control_accepted"] == 4
    assert report["calls"] == 72 and report["quality"] and not report["savings"]
    assert report["comparisons"]["A"]["p"] == 1 / 32
    assert report["comparisons"]["B"]["outcomes"]["gain"] == 12
    assert "private" not in json.dumps(report)


def test_transition_and_cost(api):
    tasks = example()
    for i, t in enumerate(tasks):
        for r in t["runs"]:
            if r["mode"] == "C":
                final = r["steps"][0]
                first = dict(
                    final,
                    status="empty",
                    empty_reason="need_context",
                    session=final["session"] + "-first",
                    result=None,
                )
                r.update(steps=[first, final], extra=60, fragments=2, search_ms=4)
                if i == 0:
                    final.update(result=grade(False))
                if i == 1:
                    final.update(status="invalid_edit", result=None)
                if i == 2:
                    final.update(status="empty", result=None)
            elif i < 2:
                r["steps"][0].update(status="empty", result=None)
    out = api.score(tasks)
    v = out["totals"]["C"]
    assert v["follow_accepted"] == 18 and v["follow_failed_tests"] == 2
    assert v["follow_invalid"] == v["follow_empty"] == 2
    assert v["uncached"] == 48 * 80 and v["second_uncached"] == 24 * 80
    assert v["ms"] == 24 * 46 and v["repeated_chars"] == 2400
    assert out["calls"] == 96 and not out["savings"]
    assert out["comparisons"]["A"]["outcomes"]["empty_to_error"] == 4


def test_incomplete_and_controls(api):
    tasks = example()
    tasks[0]["runs"][2]["steps"][0]["result"] = grade(False)
    tasks[5]["runs"][0]["steps"][0].update(status="infra", result=None, usage=None)
    out = api.score(tasks)
    assert not out["quality"] and not out["savings"]
    for comparison in out["comparisons"].values():
        assert (
            comparison["control_losses"] == 1
            and comparison["outcomes"]["excluded"] == 1
        )
        assert comparison["p"] is None


@pytest.mark.parametrize(
    "change",
    [
        lambda t: t.pop(),
        lambda t: t[0].update(control=False),
        lambda t: t[0]["runs"].reverse() or t[0]["runs"].pop(),
        lambda t: t[0]["runs"][0].update(source="wrong"),
        lambda t: t[0]["runs"][0].update(initial=4001),
        lambda t: t[0]["runs"][0].update(search_ms=True),
        lambda t: t[0]["runs"][1].update(initial=6001),
        lambda t: t[0]["runs"][2].update(extra=2001),
        lambda t: t[0]["runs"][2]["steps"][0].update(session="private0-0"),
        lambda t: t[0]["runs"][2]["steps"].append({}),
    ],
)
def test_invalid(api, change):
    tasks = example()
    change(tasks)
    with pytest.raises(ValueError):
        api.score(tasks)


def test_private_cli(tmp_path):
    f = tmp_path / "private.json"
    f.write_text(json.dumps(example()))
    cmd = [sys.executable, str(TOOLS / "live_context.py"), str(f)]
    ok = subprocess.run(cmd, check=True, capture_output=True)
    assert b"private" not in ok.stdout + ok.stderr
    f.write_text('{"private":0,"private":1}')
    bad = subprocess.run(cmd, capture_output=True)
    assert bad.returncode == 2 and not bad.stdout and b"private" not in bad.stderr


def test_matched_savings_requires_five_tasks(api):
    tasks = example()
    for i, t in enumerate(tasks):
        for r in t["runs"]:
            row = r["steps"][0]
            if r["mode"] == "C":
                row["usage"]["cached"] = 50
            row["result"] = grade(i < 5)
    assert api.score(tasks)["savings"]
    for r in tasks[4]["runs"]:
        r["steps"][0]["result"] = grade(False)
    assert not api.score(tasks)["savings"]


def test_reversed_order_and_identity(api):
    tasks = example()
    tasks[1]["runs"][-1], tasks[1]["runs"][-2] = (
        tasks[1]["runs"][-2],
        tasks[1]["runs"][-1],
    )
    with pytest.raises(ValueError):
        api.score(tasks)
    tasks = example()
    tasks[1]["task"] = tasks[0]["task"]
    with pytest.raises(ValueError):
        api.score(tasks)
