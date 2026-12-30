import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


@pytest.fixture
def folder_root():
    with TemporaryDirectory() as temp:
        yield Path(temp)


@pytest.fixture
def scoring(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import trial_quality

    return trial_quality


def test_offline_missing(scoring, folder_root, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["quality", "graph", str(folder_root)])
    assert scoring.main() == 3
    result = json.loads(capsys.readouterr().out)
    assert result["first"]["failures"] == {"missing": 16}
    assert result["first"]["missing_failed_time"] == 16
    assert result["tasks"]["T03"]["comparisons"]["CA"]["matched"] == 0
    assert not list(folder_root.iterdir())
    with pytest.raises(ValueError):
        scoring.report(folder_root, "paired", folder_root)


def test_observed_calls_only(scoring, folder_root):
    events = folder_root / "events.jsonl"
    events.write_text('{"type":"turn.completed"}\n')
    assert scoring.evidence(folder_root, "T03") == (None, None, None)
    events.write_text(
        '{"type":"response.completed","response":{"id":"private"}}\n' * 2
        + '{"type":"item.completed","item":{"type":"tool_call"}}\n'
        + '{"type":"item.completed","item":{"type":"command_execution"}}\n'
    )
    (folder_root / "answer").write_text(
        '{"handoff":"invoice, fee, discount, save and dispatchers"}'
    )
    tools, calls, names = scoring.evidence(folder_root, "T11")
    assert (tools, calls) == (1, 1)
    assert scoring.SYMBOLS - names == {"dispatch"}


def test_wrong_answer_and_controls(scoring):
    a = dict(passed=True, inputs="ok", repeat=1)
    b = dict(a, passed=False, reason="wrong_answer")

    def check(row, uniform=True):
        return scoring.compare((row, None, None), (a, None, None), uniform)

    assert check(b, False)["excluded"] == "settings"
    assert check(dict(b, inputs="changed"))["excluded"] == "inputs"
    report = scoring.summarize([check(b), check(dict(b, reason="timeout"))])
    assert report["regressions"] == 1
    assert report["matched"] == 0
    assert report["delta"]["input"] == {"n": 0}


def test_coverage_and_zero(scoring):
    row = dict(passed=True, inputs="ok", repeat=1)
    data = dict.fromkeys(scoring.METRICS, 0)
    pair = scoring.compare((row, data, {"fee"}), (row, data, {"fee", "dispatch"}), True)
    assert pair["lost_symbols"] == 1 and pair["uncached_pct"] is None
    assert scoring.spread([None, 0, 4]) == dict(n=2, min=0, median=2, max=4)


def test_retry_and_cache(scoring, folder_root, monkeypatch):
    graph = scoring.graph
    run = folder_root / "runs"
    retries = folder_root / "retries"
    for i, (task, rep, arm) in enumerate(graph.PLAN, 1):
        folder = run / f"{i:02}"
        prompt = graph.setup(folder / "case", task, arm)
        meta = dict(
            order=i,
            task=task,
            repeat=rep,
            arm=arm,
            model="private",
            effort="medium",
            cli="private",
            inputs=graph.tasks.fingerprint(folder / "case"),
            prompt=graph.hashlib.sha256(prompt.encode()).hexdigest(),
            exit=0,
            ms=200,
        )
        (folder / "meta.json").write_text(json.dumps(meta))
        (folder / "answer").write_text(json.dumps(graph.tasks.TASKS[task][1]))
        usage = dict(
            input_tokens=90 if arm == "C" else 100,
            cached_input_tokens=10 if arm == "C" else 90,
            output_tokens=7,
        )
        (folder / "events.jsonl").write_text(
            json.dumps(dict(type="turn.completed", usage=usage))
        )

    shutil.copytree(run / "01", retries / "01")
    path = run / "01" / "meta.json"
    path.write_text(json.dumps(dict(json.loads(path.read_bytes()), exit=1, ms=123)))
    monkeypatch.setattr(
        sys, "argv", ["quality", "graph", str(run), "--retries", str(retries)]
    )
    result = scoring.report(run, "graph", retries)
    assert "private" not in json.dumps(result)
    assert result["first"]["passed"] == 15 and result["final"]["passed"] == 16
    assert result["first"]["failed_ms"] == 123 and result["retries"] == 1
    assert result["failures"][0]["phase"] == "first"
    ca = result["tasks"]["T03"]["comparisons"]["CA"]
    assert ca["cache_reversals"] == 2 and ca["without_retries"] == 1
    assert ca["delta"]["model_calls"] == {"n": 0}
    assert ca["delta"]["elapsed_ms"]["min"] == -123
    costs = result["graph_costs_ms"]
    assert (
        ca["delta"]["cold_ms"]["min"]
        == sum(costs[k] for k in ("setup_ms", "index_ms", "startup_ms"))
        + costs["query_ms"]["T03"]
        - 123
    )
    assert (
        result["tasks"]["T03"]["comparisons"]["DC"]["delta"]["cold_ms"]["median"] == 0
    )
    assert result["savings"] is None
