import json
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest
import zstandard
from test_metrics import FIX, START

from ai_black_box import scanner
from ai_black_box.analytics import Ledger, result_size
from ai_black_box.cli import main
from ai_black_box.experiments import compare, measure


@pytest.fixture
def root():
    with tempfile.TemporaryDirectory() as t:
        yield Path(t)


def journal(root, name, parent=None, amount=200, rid=None, offset=0):
    def event(kind, **payload):
        return json.dumps(
            dict(
                type=kind,
                payload=payload,
                timestamp=datetime.fromtimestamp(
                    (START + offset) / 1000, UTC
                ).isoformat(),
            )
        )

    data = [
        event("session_meta", id=name, parent_thread_id=parent, cwd=str(root)),
        event("turn_context", model="PRIVATE_</script>"),
        event(
            "token_usage_record",
            response_id=rid or name,
            thread_id=name,
            turn_id="turn",
            usage=dict(input_tokens=amount, cached_input_tokens=0, output_tokens=0),
        ),
        event("event_msg", type="task_complete", turn_id="turn"),
    ]
    p = root / (name + ".jsonl")
    p.write_text("\n".join(data) + "\n", encoding="utf8")
    return p


def test_cycles_conflicts_orphans(root):
    paths = [
        journal(root, "a", "b"),
        journal(root, "b", "a"),
        journal(root, "c", "b"),
        journal(root, "orphan", "missing"),
        journal(root, "conflict", rid="c"),
    ]
    for order in [paths, paths[::-1]]:
        b = Ledger(order, START, START + 5000, "UTC")
        assert b.c["cycles"] == b.c["orphans"] == b.c["conflicts"] == 1
        assert b.report()["totals"]["calls"] == 3
        assert "PRIVATE_" not in json.dumps(b.report())


def test_handoff(root):
    journal(root, "before", amount=150000)
    journal(root, "after", amount=500, offset=1500)
    b = Ledger([root], START, START + 2000, "UTC")
    after = measure(b, root.resolve(), START + 1000, START + 2000)
    assert after["tasks"] == 1 and after["median_u"] == 500
    assert (
        compare("handoff", after, after, 700000000, "same")["status"] == "insufficient"
    )


def test_log_guard(root, capsys):
    p = journal(root, "a")
    original = p.read_bytes()
    args = ["scan", "--input", str(root), "--out", str(p), "--force"]
    assert main(args) == 5
    assert p.read_bytes() == original
    assert "PRIVATE_" not in capsys.readouterr().err


def test_export(root, capsys):
    out = root / "result.html"
    metrics = root / "result.json"
    args = [
        "scan",
        "--input",
        str(FIX),
        "--out",
        str(out),
        "--json",
        str(metrics),
        "--from",
        "2026-01-01T00:00:00Z",
        "--to",
        "2026-01-01T01:00:00Z",
    ]
    assert main(args) == 3
    assert json.loads(metrics.read_bytes())["totals"]["uncached"] == 316001
    assert main(args) == 5
    assert (
        "PRIVATE_"
        not in out.read_text("utf8") + metrics.read_text() + capsys.readouterr().err
    )


def test_frame_limit(root, monkeypatch):
    data = b'{"type":"unknown"}\n' * 35000
    (root / "large.jsonl.zst").write_bytes(zstandard.ZstdCompressor().compress(data))
    c, code = scanner.scan([root], 0, 1)
    assert code == 0 and c["unknown_events"] == 35000
    monkeypatch.setattr(scanner, "LIMIT", 8)
    counts = Counter()
    assert list(scanner.lines([b"a" * 15, b"\n{}\n"], counts)) == [None, {}]
    assert counts["oversize"] == 1
    assert result_size(
        [
            {"type": "text", "text": "Output: привет"},
            {"type": "input_image", "image_url": "PRIVATE_"},
        ]
    ) == (6, True)


def test_current(root, monkeypatch, capsys):
    journal(root, "thread1")
    monkeypatch.setenv("CODEX_THREAD_ID", "thread1")
    monkeypatch.setattr("ai_black_box.actions.time.time", lambda: START / 1000 + 100)
    assert main(["diagnose", "--current", "--input", str(root), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["data"]["calls"] == 1


def test_export_preflight(root, capsys, monkeypatch):
    target = root / "PRIVATE_target.html"
    target.write_bytes(b"original")
    missing = str(root / "PRIVATE_config.json")
    args = ["scan", "--input", str(FIX)]

    def forbidden(*a, **kw):
        pytest.fail("scan started before validation")

    monkeypatch.setattr(Ledger, "__init__", forbidden)
    for params, message in [
        (["--out", str(target)], "Файл уже существует"),
        (["--project-config", missing], "Конфигурация не найдена"),
        (["--out", str(root / "PRIVATE_dir" / "a.html")], "Недоступна запись"),
        (["--out", missing, "--json", missing], "Недопустимое назначение"),
        (
            ["--out", str(target), "--force", "--local-map", missing + ".bad"],
            "Недопустимое назначение",
        ),
        (["--project-config", str(target)], "конфигурацию"),
    ]:
        assert main(args + params) == 5
        captured = capsys.readouterr()
        assert (
            not captured.out
            and "PRIVATE_" not in captured.err
            and message in captured.err
        )
    assert target.read_bytes() == b"original"


@pytest.mark.parametrize("enabled", [False, True])
def test_recheck_all_before_export(root, capsys, monkeypatch, enabled):
    from ai_black_box import report

    html = root / "report.html"
    metrics = root / "PRIVATE_output.json"

    def concurrent(*args, lang, episodes, episode_keys, as_bytes, release_calls):
        assert as_bytes and not release_calls
        assert (episode_keys is not None) is enabled
        assert episodes is enabled
        metrics.write_bytes(b"created during scan")
        return b"html"

    monkeypatch.setattr(report, "render", concurrent)
    args = ["scan", "--input", str(FIX), "--out", str(html), "--json", str(metrics)]
    if enabled:
        args.append("--episodes")
    assert main(args) == 5
    assert not html.exists() and metrics.read_bytes() == b"created during scan"
    assert "PRIVATE_" not in capsys.readouterr().err
