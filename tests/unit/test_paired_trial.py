import hashlib
import json
import runpy
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


@pytest.fixture
def suite(monkeypatch):
    tools = Path(__file__).resolve().parents[2] / "tools"
    monkeypatch.syspath_prepend(str(tools))
    return runpy.run_path(str(tools / "paired_trial.py"))


@pytest.fixture
def root():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


def trial(suite, root, index):
    task, repeat, arm = suite["PLAN"][index - 1]
    run = root / f"{index:02}"
    folder = run / "case"
    prompt = suite["setup"](folder, task, arm)
    meta = dict(
        task=task,
        repeat=repeat,
        arm=arm,
        order=index,
        ms=115,
        exit=0,
        cli="fixed",
        model="test",
        effort="medium",
        inputs=suite["tasks"].fingerprint(folder),
        prompt=hashlib.sha256(prompt.encode()).hexdigest(),
    )
    (run / "meta.json").write_text(json.dumps(meta))
    answer = suite["tasks"].TASKS[task][1]
    if task == "T11":
        answer = dict(
            answer=answer, handoff="invoice uses discount and fee. dispatch calls save."
        )
    (run / "answer").write_text(json.dumps(answer))
    events = [
        dict(
            type="item.completed",
            item=dict(
                type="command_execution", command="private", aggregated_output="secret"
            ),
        ),
        dict(
            type="turn.completed",
            usage=dict(
                input_tokens=100,
                cached_input_tokens=60 if arm == "B" else 30,
                output_tokens=5,
            ),
        ),
    ]
    (run / "events.jsonl").write_text("".join(json.dumps(x) + "\n" for x in events))
    return run, meta


def test_paired_counterbalance(suite, root):
    for i in range(1, 13):
        trial(suite, root, i)
    result = suite["report"](root)
    assert result["comparable"] == 6 and result["uniform_settings"]
    assert result["savings"] is None
    assert "private" not in json.dumps(result) and "secret" not in json.dumps(result)
    for task in suite["TIPS"]:
        rows = [a for a in result["attempts"] if a["task"] == task]
        assert [a["arm"] for a in rows] == list("ABBA")
        assert len({a["inputs"] for a in rows}) == 1
    for pair in result["pairs"]:
        assert pair["delta_b_minus_a"]["uncached"] == -30


@pytest.mark.parametrize(
    "key,value,reason",
    [
        ("exit", 124, "timeout"),
        ("exit", 1, "cli_failed"),
        ("order", 3, "order"),
        ("inputs", "bad", "changed_inputs"),
        ("prompt", "bad", "changed_inputs"),
        ("ms", True, "invalid"),
    ],
)
def test_reasons(suite, root, key, value, reason):
    run, meta = trial(suite, root, 1)
    meta[key] = value
    (run / "meta.json").write_text(json.dumps(meta))
    row = suite["report"](root)["attempts"][0]
    assert row["reason"] == reason and row["usage"] is None


def test_mismatches(suite, root):
    first, _ = trial(suite, root, 1)
    second, meta = trial(suite, root, 2)
    meta["model"] = "different"
    (second / "meta.json").write_text(json.dumps(meta))
    result = suite["report"](root)
    assert result["pairs"][0]["reason"] == "settings" and not result["uniform_settings"]
    (first / "answer").write_text("[]")
    result = suite["report"](root)
    assert result["attempts"][0]["usage"]["uncached"] == 70
    assert "delta_b_minus_a" not in result["pairs"][0]
    (first / "case" / "api.py").write_text("changed")
    assert suite["report"](root)["attempts"][0]["reason"] == "changed_inputs"


def test_offline_default(suite, root, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["trial", str(root)])
    assert suite["main"]() == 3
    assert not list(root.iterdir())
    assert json.loads(capsys.readouterr().out)["comparable"] == 0


def test_no_reuse(suite, root):
    with pytest.raises(FileExistsError):
        suite["run_live"](root, Path(sys.executable), "test")


def test_wrong_handoff(suite):
    grade = suite["answer_grade"]
    assert not grade("T11", b"{}")[0]
    assert not grade("T11", b"[]")[0]
    assert not grade("T11", b'{"answer":[],"handoff":"text"}')[0]


def test_live_contract_with_stub_cli(suite, root, monkeypatch):
    from types import SimpleNamespace

    orders = []

    def fake(args, **kw):
        order = len(orders)
        task, _, arm = suite["PLAN"][order]
        assert (
            args[args.index("--sandbox") + 1] == "read-only" and "--ephemeral" in args
        )
        assert args[args.index("-m") + 1] == "fixture"
        assert kw["cwd"].name == "case" and kw["timeout"] == 240
        assert (suite["TIPS"][task] in args[-1]) == (arm == "B")
        orders.append((task, arm))
        answer = suite["tasks"].TASKS[task][1]
        if task == "T11":
            answer = {
                "answer": answer,
                "handoff": "invoice, fee, discount, dispatch and save",
            }
        Path(args[args.index("-o") + 1]).write_text(json.dumps(answer))
        kw["stdout"].write(
            b'{"type":"turn.completed","usage":{"input_tokens":12,"cached_input_tokens":10,"output_tokens":1}}'
        )
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(suite["subprocess"], "run", fake)
    suite["run_live"](root / "new", Path(sys.executable), "fixture")
    assert len(orders) == 12
    result = suite["report"](root / "new")
    assert result["comparable"] == 6 and result["uniform_settings"]
