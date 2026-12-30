import json
import runpy
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

suite = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "tools/practical_tasks.py")
)


@pytest.fixture
def tmp_path():
    with TemporaryDirectory() as folder:
        yield Path(folder)


@pytest.mark.parametrize("task", [f"T{i:02}" for i in range(1, 13)])
def test_stable_task_and_strict_grading(tmp_path, task):
    a, b = tmp_path / "a", tmp_path / "b"
    for folder in (a, b):
        suite["prepare"](folder, task)
    fingerprint = suite["fingerprint"]
    pinned = Path(__file__).parents[1] / "fixtures" / "practical-tasks-v1.json"
    assert fingerprint(a) == fingerprint(b) == json.loads(pinned.read_bytes())[task]
    with pytest.raises(FileExistsError):
        suite["prepare"](a, task)
    grade = suite["grade"]
    assert grade(task, json.dumps(suite["TASKS"][task][1]))
    assert not grade(task, '["wrong"]')
    assert not grade(task, "private-input")
    (a / "pricing.py").write_bytes(b"")
    assert fingerprint(a) != fingerprint(b)


def test_data_matches_oracles(tmp_path):
    suite["prepare"](tmp_path / "trial", "T09")
    files = suite["dataset"]()
    lines = files["service.log"].splitlines()
    assert len(lines) == 8000
    errors = [line.split() for line in lines if "level=ERROR" in line]
    answer = [
        len(errors),
        sum(int(row[3].split("=")[1]) for row in errors),
        sorted({row[2].split("=")[1] for row in errors}),
    ]
    assert answer == suite["TASKS"]["T09"][1]
    assert files["rules.py"].splitlines()[2].endswith("base > 5000 else 300")
    receipts = []
    for order in json.loads(files["orders.json"]):
        subtotal = sum(i["qty"] * i["cents"] for i in order["items"])
        charge = (
            subtotal
            + (300 if subtotal <= 5000 else 0)
            - (subtotal // 10 if subtotal >= 8000 else 0)
        )
        receipts.append(f"USD {charge / 100:.2f}")
    assert receipts == suite["TASKS"]["T08"][1]


def test_metrics_and_integrity(tmp_path, monkeypatch, capsys):
    root = tmp_path / "task"
    suite["prepare"](root, "T03")
    ans, events = tmp_path / "answer", tmp_path / "events"
    ans.write_text(json.dumps(suite["TASKS"]["T03"][1]))
    raw = (
        json.dumps(
            dict(
                type="turn.completed",
                usage=dict(input_tokens=17, cached_input_tokens=11, output_tokens=5),
            )
        )
        + "\n"
    )
    events.write_text('{"type":"item.completed","text":"PRIVATE"}\n' + raw)
    monkeypatch.setattr(
        sys,
        "argv",
        ["task", "T03", str(root), "--answer", str(ans), "--events", str(events)],
    )
    assert suite["main"]() == 0
    result = capsys.readouterr().out
    assert "PRIVATE" not in result and json.loads(result)["usage"]["uncached"] == 6
    events.write_text('{"type":"turn.failed"}')
    assert suite["main"]() == 3
    assert json.loads(capsys.readouterr().out)["usage"] is None
    events.write_text(raw + raw)
    with pytest.raises(ValueError):
        suite["usage"](events)
    events.write_text(raw)
    (root / "TASK.txt").unlink()
    assert suite["main"]() == 3
    assert not json.loads(capsys.readouterr().out)["intact"]
