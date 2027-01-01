import ast
import json
import runpy
from pathlib import Path

import pytest
import zstandard
from test_actions import sandbox as sandbox
from test_compatibility import journal, record
from test_metrics import example

from ai_black_box import actions, scanner
from ai_black_box.analytics import Ledger
from ai_black_box.report import render

ROOT = Path(__file__).resolve().parents[2]


def test_distribution_boundary():
    for file in (ROOT / "src" / "ai_black_box").rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_bytes())):
            if isinstance(node, ast.ImportFrom):
                imports = [node.module or ""]
            elif isinstance(node, ast.Import):
                imports = [s.name for s in node.names]
            else:
                continue
            assert not {name.split(".")[0] for name in imports} & {
                "tools",
                "tests",
                "playwright",
                "psutil",
                "pytest",
            }


def test_interrupted_atomic_write(tmp_path, monkeypatch):
    path = tmp_path / "state.json"
    path.write_bytes(b"original")

    def interrupted(fd):
        raise OSError

    with monkeypatch.context() as m:
        m.setattr(actions.os, "fsync", interrupted)
        with pytest.raises(OSError):
            actions.atomic(path, b"PRIVATE_CANARY")
    assert list(tmp_path.iterdir()) == [path] and path.read_bytes() == b"original"
    actions.atomic(path, b"retry")
    assert path.read_bytes() == b"retry"


@pytest.mark.parametrize("schema", [2, True, "1", None])
def test_incompatible_state_never_recovered(sandbox, schema):
    project, cli = sandbox
    key = cli("action", "preview", "trim-output")["data"]["preview_id"]
    folder = actions.storage(project)
    path = folder / (key + ".json")
    data = json.loads(path.read_bytes())
    data["schema"] = schema
    path.write_text(json.dumps(data), encoding="utf8")
    assert cli("action", "apply", key)["status"] == "conflict"
    assert not (project / "AGENTS.md").exists()


def test_future_experiment_is_immutable(sandbox):
    project, cli = sandbox
    key = cli("action", "preview", "trim-output")["data"]["preview_id"]
    eid = cli("action", "apply", key)["data"]["experiment_id"]
    folder = actions.storage(project)
    path = folder / (eid + ".json")
    data = json.loads(path.read_bytes())
    data.update(schema=2, status="pending")
    path.write_text(json.dumps(data), encoding="utf8")
    rule = project / "AGENTS.md"
    saved = (path.read_bytes(), rule.read_bytes())
    for args in [("list",), ("check", eid, "--read-only"), ("revert", eid)]:
        assert cli("experiment", *args)["status"] == "conflict"
        assert saved == (path.read_bytes(), rule.read_bytes())


def test_damage_does_not_consume_following_records(tmp_path):
    p = tmp_path / "PRIVATE_DEEP.jsonl"
    journal(p, record("one"))
    with p.open("ab") as f:
        f.write(b'{"type":[]}\n')
        f.write(b"[" * 3000 + b"]" * 3000 + b"\n")
        f.write(b"X" * (scanner.LIMIT + 1) + b"\n")
        f.write(json.dumps(record("two")).encode() + b"\nPRIVATE_TAIL")
    (tmp_path / "broken.jsonl.zst").write_bytes(
        zstandard.ZstdCompressor().compress(b"{}\n")[:-1]
    )
    book = Ledger([tmp_path], 0, 1000, "UTC")
    assert book.code == 3
    assert book.c["invalid_lines"] == 2
    for key in ("incomplete_tail", "oversize", "broken_archive"):
        assert book.c[key] == 1
    report = book.report()
    assert report["totals"]["uncached"] == 200
    assert "PRIVATE_" not in json.dumps(report) + render(report)


def test_deep_and_broken_trees():
    b = example()
    b.parents = {str(i): str(i - 1) if i else None for i in range(10001)}
    b.parents.update(left="right", right="left", alone="missing")
    b.forest()
    assert b.root["10000"] == "0"
    assert b.root["right"] == b.root["left"] and len(b.cycle_breaks) == 1
    assert b.orphans == {"alone"}


def test_regression_guard():
    compare = runpy.run_path(str(ROOT / "tools" / "regression_guard.py"))["compare"]
    x = dict(cold_ms=100, repeat_ms=500, rss_mib=30, digest="a")
    with pytest.raises(ValueError):
        compare([x], [dict(x, digest="b")])
    for key in ("cold_ms", "repeat_ms", "rss_mib"):
        spike = dict(x, **{key: 2000})
        assert compare([x] * 3, [x, x, spike])[key]["ok"]
        assert not compare([x] * 3, [x, spike, spike])[key]["ok"]


def test_public_contract():
    report = example().report()
    assert report["schema_version"] == 2 and report["rules_version"] == 1
    spec = (ROOT / "docs" / "COMPATIBILITY.md").read_text(encoding="utf8")
    header = ",".join(
        k for k in report["calls"][0] if k not in ("pair", "growth")
    ).replace("timestamp_ms", "timestamp_iso")
    assert header in spec
    assert json.loads(spec.split("```json")[1].split("```")[0]) == report["totals"]


def test_private_offline_contract(page, tmp_path):
    report = example().report()
    path = tmp_path / "PRIVATE_HTML.html"
    path.write_text(render(report), encoding="utf8")
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    page.goto(path.as_uri())
    page.click("#previewCard")
    assert "PRIVATE_" not in page.input_value("#md")
    page.keyboard.press("Escape")
    with page.expect_download() as event:
        page.click("#csv")
    data = event.value.path().read_text(encoding="utf8")
    spec = (ROOT / "docs" / "COMPATIBILITY.md").read_text(encoding="utf8")
    assert data.splitlines()[0] == spec.split("```text")[1].strip().splitlines()[0]
    assert len(data.splitlines()) == 8
    assert "PRIVATE_" not in data + path.read_text(encoding="utf8")
    assert all(url.startswith(("file:", "blob:", "data:")) for url in requests)
