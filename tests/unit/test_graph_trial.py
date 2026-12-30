import json
import runpy
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest


@pytest.fixture
def graph(monkeypatch):
    tools = Path(__file__).resolve().parents[2] / "tools"
    monkeypatch.syspath_prepend(str(tools))
    return runpy.run_path(str(tools / "graph_trial.py"))


@pytest.fixture
def root():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


def test_source_and_context_boundaries(graph, root):
    data = graph["capture"]()
    assert len(data["files"]) == 9
    for task in ("T03", "T08"):
        prompts = {}
        digests = set()
        for arm in "ABCD":
            folder = root / (task + arm)
            prompts[arm] = graph["setup"](folder, task, arm)
            digests.add(graph["tasks"].fingerprint(folder))
            assert (graph["TIP"] in prompts[arm]) == (arm in "BD")
            assert (data[task]["text"] in prompts[arm]) == (arm in "CD")
            assert "<graph>" not in (folder / "TASK.txt").read_text()
        assert len(digests) == 1
        assert prompts["C"][len(prompts["A"]) :] == prompts["D"][len(prompts["B"]) :]


def test_no_stale_capture(graph, monkeypatch):
    monkeypatch.setitem(graph["tasks"].FILES, "api.py", "changed")
    with pytest.raises(ValueError):
        graph["capture"]()


def test_schedule(graph):
    plan = graph["PLAN"]
    assert len(plan) == 16
    for ix in range(4):
        assert {p[2] for p in plan[ix::4]} == set("ABCD")
    for task in ("T03", "T08"):
        first, second = (
            [arm for t, r, arm in plan if t == task and r == rep] for rep in (1, 2)
        )
        assert set(first) == set("ABCD") and first == second[::-1]


@pytest.mark.parametrize("reason", ["settings", "inputs", "failed_attempt", None])
def test_contrast_comparability(graph, reason):
    base = dict(
        passed=True,
        usage=dict(uncached=0),
        inputs="a",
        commands=3,
        command_chars=10,
        ms=10,
        answer_chars=5,
    )
    other = dict(
        base,
        commands=1,
        usage=dict(uncached=4),
        inputs="b" if reason == "inputs" else "a",
        passed=reason != "failed_attempt",
    )
    result = graph["contrast"](
        {"A": (base, 1), "C": (other, 2 if reason == "settings" else 1)}, "C", "A"
    )
    if reason:
        assert result == {"excluded": reason}
    else:
        assert result["delta"]["uncached"] == 4 and result["uncached_pct"] is None
        assert result["delta"]["commands"] == -2


def test_offline_only_by_default(graph, root, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["graph", str(root)])
    assert graph["main"]() == 3
    report = json.loads(capsys.readouterr().out)
    assert not list(root.iterdir())
    assert len(report["attempts"]) == 16 and not report["complete"]
    assert all(r["reason"] == "missing" for r in report["attempts"])


def test_simulated_comparison(graph, root, monkeypatch, capsys):
    calls = []

    def fake(argv, **kwargs):
        task, _, arm = graph["PLAN"][len(calls)]
        calls.append(arm)
        assert argv[argv.index("--sandbox") + 1] == "read-only"
        assert ("<graph>" in argv[-1]) == (arm in "CD")
        answer = graph["tasks"].TASKS[task][1]
        Path(argv[argv.index("-o") + 1]).write_text(json.dumps(answer))
        kwargs["stdout"].write(
            b'{"type":"item.completed","item":{"type":"command_execution","aggregated_output":"PRIVATE"}}\n'
        )
        usage = {
            "input_tokens": 100,
            "cached_input_tokens": dict(A=10, B=20, C=70, D=55)[arm],
            "output_tokens": 4,
        }
        kwargs["stdout"].write(
            json.dumps(dict(type="turn.completed", usage=usage)).encode()
        )
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(graph["paired"].subprocess, "run", fake)
    run = root / "runs"
    monkeypatch.setattr(
        sys,
        "argv",
        ["graph", str(run), "--live", "--model", "test", "--cli", sys.executable],
    )
    assert graph["main"]() == 0
    raw = capsys.readouterr().out
    assert "PRIVATE" not in raw
    result = json.loads(raw)
    assert result["complete"] and result["savings"] is None and len(calls) == 16
    for block in result["blocks"]:
        assert block["comparisons"]["CA"]["delta"]["uncached"] == -60
        assert block["comparisons"]["DB"]["delta"]["uncached"] == -35
    retries = root / "retry"
    shutil.copytree(run / "01", retries / "01")
    with pytest.raises(ValueError):
        graph["report"](run, retries)
    path = run / "01" / "meta.json"
    meta = json.loads(path.read_text())
    path.write_text(json.dumps(dict(meta, exit=1)))
    assert not graph["report"](run)["complete"]
    restored = graph["report"](run, retries)
    assert restored["complete"] and restored["attempts"][0]["retried"]
    assert restored["original_failures"][0]["reason"] == "cli_failed"
    path.write_text(json.dumps(dict(meta, exit=1, model="other")))
    with pytest.raises(ValueError):
        graph["report"](run, retries)
    path.write_text(json.dumps(meta))
    (run / "01" / "case" / "api.py").write_text("modified")
    recheck = graph["report"](run)
    assert not recheck["complete"]
    assert recheck["blocks"][0]["comparisons"]["CA"]["excluded"] == "failed_attempt"
    assert "delta" in recheck["blocks"][0]["comparisons"]["DB"]
