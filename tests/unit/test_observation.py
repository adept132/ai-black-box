import pytest
from test_actions import sandbox as sandbox
from test_actions import weekly_fixture
from test_metrics import START

from ai_black_box import actions, experiments
from ai_black_box.cli import main


def prepare(sandbox):
    project, cli = sandbox
    (project.parent / "logs" / "p.jsonl").unlink()
    weekly_fixture(project, 0, 9000)
    key = cli("action", "preview", "trim-output")["data"]["preview_id"]
    eid = cli("action", "apply", key)["data"]["experiment_id"]
    weekly_fixture(project, 1, 300)
    return project, cli, eid


@pytest.mark.parametrize("complete", [True, False])
def test_read_only_window(monkeypatch, sandbox, complete):
    project, cli, eid = prepare(sandbox)
    folder = actions.storage(project)

    def snapshot():
        return {
            p.name: (p.stat().st_mtime_ns, p.read_bytes())
            for p in [*folder.iterdir(), project / "AGENTS.md"]
        }

    saved = snapshot()

    def forbidden(*args, **kwargs):
        pytest.fail("write or recovery")

    for name in ("FileLock", "recover", "write"):
        monkeypatch.setattr(experiments, name, forbidden)
    end = START + 3600000 + actions.WEEK
    monkeypatch.setattr(actions.time, "time", lambda: (end - int(not complete)) / 1000)
    r = cli("experiment", "check", eid, "--read-only")
    assert r["status"] == ("decreased" if complete else "observing")
    data = r["data"]
    assert data["rule_verified"] and data["read_only"]
    assert data["window_complete"] is complete
    assert data["elapsed_ms"] + data["remaining_ms"] == actions.WEEK
    assert data["baseline_cutoff_gap_ms"] == 0
    assert data["baseline_changes"] == []
    assert data["quality_required"] is complete
    assert "quality_unknown" in data["personal"]["blockers"]
    assert not data["personal"]["savings_confirmed"]
    assert snapshot() == saved


def test_changed_baseline(monkeypatch, sandbox):
    project, cli, eid = prepare(sandbox)
    weekly_fixture(project, 0, 300)
    monkeypatch.setattr(
        actions.time, "time", lambda: (START + 3600000 + actions.WEEK) / 1000
    )
    r = cli("experiment", "check", eid, "--read-only")
    assert r["status"] == "incomparable"
    data = r["data"]
    assert "large" in data["baseline_changes"]
    assert "baseline_changed" in data["personal"]["blockers"]
    assert data["delta"] is data["delta_pp"] is data["relative_pct"] is None


def test_changed_state(monkeypatch, sandbox):
    _, cli, eid = prepare(sandbox)
    original = experiments.read
    reads = []

    def changed(*args):
        record = original(*args)
        if reads:
            record["status"] = "cancelled"
        reads.append(True)
        return record

    monkeypatch.setattr(experiments, "read", changed)
    r = cli("experiment", "check", eid, "--read-only")
    assert r["status"] == "conflict" and r["data"]["reasons"] == ["state_changed"]


def test_read_only_rule_and_arguments(sandbox):
    project, cli, eid = prepare(sandbox)
    (project / "AGENTS.md").write_text("edited")
    assert cli("experiment", "check", eid, "--read-only")["status"] == "conflict"
    with pytest.raises(SystemExit):
        cli("experiment", "check", eid, "--read-only", "--quality", "same")


@pytest.mark.parametrize("lang,text", [("ru", "без записи"), ("en", "without saving")])
def test_help(capsys, lang, text):
    with pytest.raises(SystemExit):
        main(["experiment", "check", "--lang", lang, "--help"])
    assert text in capsys.readouterr().out
