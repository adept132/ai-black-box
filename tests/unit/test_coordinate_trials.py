import json
from pathlib import Path

import pytest


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import coordinate_trials

    return coordinate_trials


def result(ok):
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


def example(n=16):
    tasks = []
    for i in range(n):
        name = f"private{i:02}"
        runs = []
        for j, m in enumerate("BAAB" if i % 2 else "ABBA"):
            step = dict(
                session=f"{name}-{j}",
                status="graded",
                ms=20,
                usage=dict(input=120, cached=30 if m == "B" else 20, output=10),
                result=result(i < 6 or m == "B"),
            )
            runs.append(
                dict(
                    mode=m,
                    source="private" + m,
                    added=m == "B",
                    initial=6000,
                    extra=0,
                    fragments=0,
                    search_ms=4,
                    steps=[step],
                )
            )
        tasks.append(
            dict(
                task=name,
                control=False,
                base=result(False),
                reference=result(True),
                runs=runs,
            )
        )
    return dict(
        stage="reserve",
        eligible=[t["task"] for t in tasks],
        tasks=tasks,
        excluded=16 - n,
    )


def test_independent(api):
    out = api.score(example())
    assert out["quality"] and out["savings"]
    assert out["calls"] == 64 and out["outcomes"]["gain"] == 20
    assert out["median_ms"]["A"] == 24 and "private" not in json.dumps(out)
    assert not api.score(example(0))["quality"]
    assert not api.score(example(7))["quality"]


@pytest.mark.parametrize(
    "bad",
    [
        "duplicate",
        "order",
        "budget",
        "follow",
        "drift",
        "fallback",
        "missing",
        "control",
        "extra",
    ],
)
def test_reject(api, bad):
    panel = example()
    r = panel["tasks"][0]["runs"]
    if bad == "duplicate":
        r[1]["steps"][0]["session"] = r[0]["steps"][0]["session"]
    if bad == "order":
        r[0], r[1] = r[1], r[0]
    if bad == "budget":
        r[0]["initial"] = 6001
    if bad == "follow":
        r[0]["steps"] *= 2
    if bad == "drift":
        r[1]["source"] = "changed"
    if bad == "fallback":
        r[1]["added"] = r[2]["added"] = False
    if bad == "missing":
        panel["tasks"].pop()
    if bad == "control":
        panel["tasks"][0]["control"] = True
    if bad == "extra":
        r[0]["extra"] = 1
    with pytest.raises(ValueError):
        api.score(panel)


def test_verified_window(api, monkeypatch):
    import coordinate_context as cc

    docs = {"src/a.py": ["seen()", "second()", "target()", "tail()"]}
    monkeypatch.setattr(
        cc, "initial", lambda docs, terms, n: [("src/a.py", 0, n // 2000 - 1)]
    )
    spans, added = cc.select(docs, ["seen"], "src/a.py:1 src/a.py:3")
    assert added and spans == [("src/a.py", 0, 1), ("src/a.py", 1, 4)]
    for log in ("", "src/a.py:1", "src/a.py:99", "../a.py:3"):
        assert cc.select(docs, ["seen"], log) == ([("src/a.py", 0, 2)], False)
    docs["other/a.py"] = docs["src/a.py"]
    assert not cc.select(docs, ["seen"], "a.py:3")[1]


def test_incomplete_pairs(api):
    panel = example()
    step = panel["tasks"][0]["runs"][0]["steps"][0]
    step.update(status="infra", result=None, usage=None)
    out = api.score(panel)
    assert out["outcomes"]["excluded"] == 1
    assert not out["quality"] and not out["savings"]
    assert out["p"] is None and out["calls"] == 64


def test_control_loss(api):
    panel = example(12)
    panel.update(stage="pilot", excluded=0)
    for task in panel["tasks"][:2]:
        task["control"] = True
    assert api.score(panel)["quality"]
    panel["tasks"][0]["runs"][1]["steps"][0]["result"] = result(False)
    out = api.score(panel)
    assert out["control_losses"] == 1 and not out["quality"]


def test_identical_prompt_gain_and_cli_privacy(api, tmp_path):
    import subprocess
    import sys

    panel = example()
    for r in panel["tasks"][-1]["runs"]:
        r.update(added=False, source="privateA")
    path = tmp_path / "panel.json"
    path.write_text(json.dumps(panel), encoding="utf8")
    out = subprocess.check_output([sys.executable, api.__file__, path], text=True)
    assert "private" not in out
    report = json.loads(out)
    assert report["by_delivery"]["fallback"] == {"gain": 2}
    assert report["by_delivery"]["window"]["gain"] == 18
