import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from test_metrics import FIX, START

from ai_black_box import actions
from ai_black_box.cli import main


@pytest.fixture
def sandbox(monkeypatch, capsys):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = root / "project"
        project.mkdir()
        (project / ".git").mkdir()
        monkeypatch.setattr(actions, "user_data_path", lambda *a, **kw: root / "state")
        monkeypatch.setattr(actions.time, "time", lambda: START / 1000 + 3600)
        logs = root / "logs"
        logs.mkdir()
        content = (
            (FIX / "parent.jsonl")
            .read_text()
            .replace('"PRIVATE_PATH_XYZ"', json.dumps(str(project)))
        )
        (logs / "p.jsonl").write_text(content, encoding="utf8")

        def cli(*cmd, folder=project):
            main([*cmd, "--project", str(folder), "--json", "--input", str(logs)])
            out = capsys.readouterr().out
            assert len(out.encode()) <= 8192 and "PRIVATE_" not in out
            return json.loads(out)

        # Assertions about storage and link guards use the same canonical root as the CLI.
        yield project.resolve(), cli


def test_preview(sandbox):
    project, cli = sandbox
    assert cli("diagnose")["data"]["calls"] == 6
    assert not (project.parent / "state").exists()
    assert cli("action", "preview", "issue-draft")["status"] == "unsupported_action"
    assert cli("action", "preview", "trim-output")["status"] == "preview"
    assert not (project / "AGENTS.md").exists()


def test_lifecycle(sandbox):
    project, cli = sandbox
    path = project / "AGENTS.md"
    path.write_bytes(b"before")

    def preview():
        return cli("action", "preview", "trim-output")["data"]["preview_id"]

    key = preview()
    path.write_bytes(b"other")
    assert cli("action", "apply", key)["status"] == "conflict"
    key = preview()
    other = project.parent / "other"
    other.mkdir()
    assert cli("action", "apply", key, folder=other)["status"] == "not_found"
    for _ in range(2):
        eid = cli("action", "apply", key)["data"]["experiment_id"]
    assert path.read_bytes().count(eid.encode()) == 2
    assert len(cli("experiment", "list")["data"]["experiments"]) == 1
    interim = cli("experiment", "check", eid)
    assert interim["status"] == "observing"
    assert "early" in interim["data"]["reasons"] and interim["data"]["delta"] is None
    assert "baseline_profile" not in interim["data"]
    stored = actions.read(actions.storage(project), eid, "E")
    assert (
        stored["status"] == "active"
        and "checked" in stored
        and "observed_profile" in stored
    )
    path.write_bytes(path.read_bytes() + b"after")
    assert cli("experiment", "revert", eid)["status"] == "cancelled"
    assert path.read_bytes() == b"otherafter"


def test_recovery(sandbox, monkeypatch):
    from ai_black_box import experiments

    project, cli = sandbox
    key = cli("action", "preview", "trim-output")["data"]["preview_id"]

    def crash(folder, e):
        if e["status"] == "active":
            raise OSError
        actions.write(folder, e)

    monkeypatch.setattr(experiments, "write", crash)
    cli("action", "apply", key)
    monkeypatch.setattr(experiments, "write", actions.write)
    eid = cli("action", "apply", key)["data"]["experiment_id"]
    path = project / "AGENTS.md"
    assert path.read_bytes().count(eid.encode()) == 2
    changed = path.read_bytes().replace(b" -->", b" edit -->")
    path.write_bytes(changed)
    assert cli("experiment", "revert", eid)["status"] == "conflict"
    assert path.read_bytes() == changed


def test_expiry_and_manual(sandbox, monkeypatch):
    project, cli = sandbox
    key = cli("action", "preview", "trim-output")["data"]["preview_id"]
    monkeypatch.setattr(actions.time, "time", lambda: START / 1000 + 7200)
    assert cli("action", "apply", key)["status"] == "expired"
    key = cli("action", "preview", "trim-output", "--manual")["data"]["preview_id"]
    assert cli("action", "apply", key)["status"] == "wrong_mode"
    eid = cli("experiment", "start", key)["data"]["experiment_id"]
    assert cli("experiment", "check", eid)["status"] == "observing"
    assert cli("experiment", "revert", eid)["status"] == "cancelled"
    assert not (project / "AGENTS.md").exists()


def test_new_file_and_link(sandbox, monkeypatch):
    project, cli = sandbox
    path = project / "AGENTS.md"
    with monkeypatch.context() as m:
        m.setattr(actions, "linked", lambda p: p == path)
        assert cli("action", "preview", "trim-output")["status"] == "conflict"
    key = cli("action", "preview", "trim-output")["data"]["preview_id"]
    eid = cli("action", "apply", key)["data"]["experiment_id"]
    path.write_bytes(path.read_bytes() + b"independent")
    assert cli("experiment", "revert", eid)["status"] == "cancelled"
    assert path.read_bytes() == b"independent"


def test_action_cases():
    from ai_black_box.experiments import compare

    for x in json.loads((FIX.parent / "action-cases.json").read_bytes()):
        result = compare(
            x["action"],
            x["before"],
            x["after"],
            x["elapsed_days"] * 86400000,
            x["quality"],
        )
        assert all(result[k] == v for k, v in x["expected"].items())


def test_private_preview_and_refusal(sandbox, capsys):
    project, cli = sandbox
    path = project / "AGENTS.md"
    path.write_bytes(b"existing text")
    args = [
        "action",
        "preview",
        "trim-output",
        "--project",
        str(project),
        "--input",
        str(project.parent / "logs"),
        "--local-preview",
    ]
    assert main(args + ["--json"]) == 2
    assert str(project) not in capsys.readouterr().out
    assert main(args) in (0, 3)
    output = capsys.readouterr().out
    assert str(project.resolve()) in output
    key = output.split("Предпросмотр · ")[1].split()[0]
    assert main([*args, "--lang", "en"]) in (0, 3)
    english = capsys.readouterr().out
    assert "block in Russian" in english and "Preview ·" in english
    assert output.split("-----")[1].replace(key[1:], "") == english.split("-----")[
        1
    ].replace(english.split("Preview · ")[1].split()[0][1:], "")
    assert "existing text" not in output
    assert path.read_bytes() == b"existing text"
    assert cli("experiment", "list")["data"]["experiments"] == []
    path.write_bytes(b"new content")
    assert cli("action", "apply", key)["status"] == "conflict"
    assert path.read_bytes() == b"new content"
    assert main(args) in (0, 3)
    output = capsys.readouterr().out
    key = output.split("Предпросмотр · ")[1].split()[0]
    block = output.split("-----\n")[1]
    assert cli("action", "apply", key)["status"] == "active"
    assert path.read_bytes() == b"new content" + block.encode()


def test_finished_sample_kept(sandbox, monkeypatch):
    project, cli = sandbox
    key = cli("action", "preview", "trim-output")["data"]["preview_id"]
    eid = cli("action", "apply", key)["data"]["experiment_id"]
    monkeypatch.setattr(actions.time, "time", lambda: START / 1000 + 3600 + 7 * 86400)
    result = cli("experiment", "check", eid, "--quality", "same")
    assert result["status"] == "insufficient"
    stored = actions.read(actions.storage(project), eid, "E")
    assert stored["after"]["tasks"] == result["data"]["after"]["tasks"] == 0


def test_external_instructions_links(sandbox):
    project, cli = sandbox
    external = project.parent / "outside"
    external.write_bytes(b"keep original")
    target = project / "AGENTS.md"
    target.hardlink_to(external)
    assert cli("action", "preview", "trim-output")["status"] == "conflict"
    assert external.read_bytes() == b"keep original"


def test_symlink_instructions(sandbox):
    project, cli = sandbox
    external = project.parent / "outside"
    external.write_bytes(b"keep original")
    try:
        (project / "AGENTS.md").symlink_to(external)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows requires symlink privilege")
        raise
    assert cli("action", "preview", "trim-output")["status"] == "conflict"
    assert external.read_bytes() == b"keep original"


def test_short_windows_project_path(sandbox):
    import os

    from ai_black_box.projects import directory

    project, _ = sandbox
    assert directory(str(project)) == project.resolve()
    if os.name == "nt":
        import ctypes

        buf = ctypes.create_unicode_buffer(32768)
        length = ctypes.windll.kernel32.GetShortPathNameW(str(project), buf, len(buf))
        if 0 < length < len(buf):
            assert directory(buf.value) == project.resolve()


def test_plan_is_read_only(sandbox):
    project, cli = sandbox
    plan = cli("experiment", "plan", "trim-output")
    assert plan["status"] == "insufficient"
    assert "few_tasks" in plan["data"]["reasons"]
    assert not (project.parent / "state").exists()
    assert not (project / "AGENTS.md").exists()
    assert cli("experiment", "plan", "issue-draft")["status"] == "unsupported_action"


@pytest.mark.parametrize("change", ["missing", "edited", "duplicate", "override"])
def test_check_requires_intact_rule(sandbox, change):
    project, cli = sandbox
    key = cli("action", "preview", "trim-output")["data"]["preview_id"]
    eid = cli("action", "apply", key)["data"]["experiment_id"]
    assert cli("experiment", "plan", "trim-output")["status"] == "busy"
    target = project / "AGENTS.md"
    raw = target.read_bytes()
    if change == "missing":
        target.unlink()
    elif change == "edited":
        target.write_bytes(raw.replace(b"Black", b"Other"))
    elif change == "duplicate":
        target.write_bytes(raw + raw)
    else:
        (project / "AGENTS.override.md").write_bytes(b"override")
    result = cli("experiment", "check", eid)
    assert result["status"] == "conflict" and "delta" not in result["data"]
    if change != "override":
        assert cli("experiment", "revert", eid)["status"] == "conflict"
    assert actions.read(actions.storage(project), eid, "E")["status"] == "active"


def weekly_fixture(project, day, chars):
    from datetime import UTC, datetime

    events = []

    def emit(second, kind, **payload):
        ts = datetime.fromtimestamp(START / 1000 + 86400 * day + second, UTC)
        events.append(
            json.dumps(dict(timestamp=ts.isoformat(), type=kind, payload=payload))
        )

    node = f"node{day}"
    emit(0, "session_meta", id=node, cwd=str(project))
    for i in range(10):
        turn = f"t{day}-{i}"
        t = i * 10
        emit(t, "event_msg", type="task_started", turn_id=turn)
        emit(t, "turn_context", turn_id=turn, model="PRIVATE_MODEL")
        for j in (1, 3):
            if j == 3:
                emit(
                    t + 2,
                    "response_item",
                    type="function_call_output",
                    output="x" * chars,
                )
            emit(
                t + j,
                "token_usage_record",
                thread_id=node,
                turn_id=turn,
                response_id=f"{turn}-{j}",
                usage=dict(
                    input_tokens=10000, cached_input_tokens=500, output_tokens=30
                ),
            )
        emit(t + 4, "event_msg", type="task_complete", turn_id=turn)
    (project.parent / "logs" / f"p{day}.jsonl").write_text(
        "\n".join(events) + "\n", encoding="utf8"
    )


def test_weekly_observation(sandbox, monkeypatch):
    project, cli = sandbox
    (project.parent / "logs" / "p.jsonl").unlink()
    weekly_fixture(project, 0, 9000)
    plan = cli("experiment", "plan", "trim-output")
    assert plan["status"] == "ready", plan
    assert plan["data"]["baseline"] == 100
    path = project / "AGENTS.md"
    path.write_bytes(b"original\r\n")
    preview = cli("action", "preview", "trim-output")["data"]
    eid = cli("action", "apply", preview["preview_id"])["data"]["experiment_id"]
    weekly_fixture(project, 1, 300)
    end = START + 3600000 + actions.WEEK
    monkeypatch.setattr(actions.time, "time", lambda: (end - 1) / 1000)
    interim = cli("experiment", "check", eid)
    assert interim["status"] == "observing" and interim["data"]["remaining_ms"] == 1
    assert interim["data"]["delta"] is None
    monkeypatch.setattr(actions.time, "time", lambda: end / 1000)
    final = cli("experiment", "check", eid)
    assert final["status"] == "decreased", final
    assert final["data"]["rule_verified"] and final["data"]["quality_required"]
    assert final["data"]["delta_pp"] == -100
    assert final["data"]["baseline_start"] == end - 2 * actions.WEEK
    assert final["data"]["observed_end"] == end
    assert "quality_unknown" in final["data"]["personal"]["blockers"]
    assert final["data"]["personal"]["median_u_delta"] is None
    rated = cli("experiment", "check", eid, "--quality", "same")
    assert rated["data"]["personal"]["blockers"] == []
    assert cli("experiment", "check", eid)["data"]["quality"] == "same"
    reset = cli("experiment", "check", eid, "--quality", "unknown")
    assert reset["data"]["quality_required"]
    alert = cli("experiment", "check", eid, "--quality", "worse")
    assert alert["status"] == "quality_warning" and alert["data"]["delta"] is None
    assert alert["data"]["personal"]["usage"] == "blocked"
    path.write_bytes(path.read_bytes() + b"independent")
    result = cli("experiment", "revert", eid)
    assert result["status"] == "cancelled" and result["data"]["rollback_verified"]
    assert path.read_bytes() == b"original\r\nindependent"
    assert cli("experiment", "check", eid)["status"] == "cancelled"


def test_expired_during_scan(sandbox, monkeypatch):
    from ai_black_box import experiments

    project, cli = sandbox
    key = cli("action", "preview", "trim-output")["data"]["preview_id"]
    original = experiments.Ledger

    def slow_scan(*args, **kwargs):
        book = original(*args, **kwargs)
        monkeypatch.setattr(actions.time, "time", lambda: START / 1000 + 5401)
        return book

    monkeypatch.setattr(experiments, "Ledger", slow_scan)
    assert cli("action", "apply", key)["status"] == "expired"
    assert not (project / "AGENTS.md").exists()


def test_change_during_check(sandbox, monkeypatch):
    from ai_black_box import experiments

    project, cli = sandbox
    key = cli("action", "preview", "trim-output")["data"]["preview_id"]
    eid = cli("action", "apply", key)["data"]["experiment_id"]
    original = experiments.Ledger

    def edited(*args, **kwargs):
        book = original(*args, **kwargs)
        (project / "AGENTS.md").write_bytes(b"user change")
        return book

    monkeypatch.setattr(experiments, "Ledger", edited)
    assert cli("experiment", "check", eid)["status"] == "conflict"
    assert "checked" not in actions.read(actions.storage(project), eid, "E")


def test_session_tree_scope(sandbox):
    project, cli = sandbox
    logs = project.parent / "logs"

    def header(name, **fields):
        (logs / (name + ".jsonl")).write_text(
            json.dumps(
                dict(
                    type="session_meta",
                    timestamp="2026-01-01T00:00:00Z",
                    payload=dict(id=name, **fields),
                )
            )
            + "\n"
        )

    header("z", parent_thread_id="p")
    header("a", source={"subagent": {"thread_spawn": {"parent_thread_id": "z"}}})
    header("other", cwd=str(project.parent))
    header("foreign", cwd=str(project), parent_thread_id="other")
    with (logs / "other.jsonl").open("a") as stream:
        stream.write("invalid\n")
    plan = cli("experiment", "plan", "trim-output", "--project-sessions")
    assert plan["coverage"]["root_sessions"] == 1
    assert plan["coverage"]["descendant_sessions"] == 2
    assert plan["coverage"]["excluded_files"] == 2
    assert plan["coverage"]["invalid_lines"] == 0
    assert plan["coverage"]["files_read"] == 3
    assert not (project.parent / "state").exists()
    key = cli("action", "preview", "trim-output", "--project-sessions")["data"][
        "preview_id"
    ]
    assert cli("action", "apply", key)["status"] == "conflict"
    assert not (project / "AGENTS.md").exists()
    eid = cli("action", "apply", key, "--project-sessions")["data"]["experiment_id"]
    assert cli("experiment", "check", eid)["status"] == "incomparable"
    header("new", parent_thread_id="a")
    checked = cli("experiment", "check", eid, "--project-sessions")
    assert checked["coverage"]["descendant_sessions"] == 3
    assert checked["status"] == "observing"
    assert cli("experiment", "revert", eid)["data"]["rollback_verified"]


def test_incomplete_session_tree(sandbox):
    project, cli = sandbox
    logs = project.parent / "logs"
    (logs / "corrupt.jsonl").write_bytes(b"invalid\n")
    result = cli("experiment", "plan", "trim-output", "--project-sessions")
    assert result["coverage"]["unknown_headers"] == 1
    assert "partial" in result["data"]["reasons"]


def test_session_cycle_cannot_pass_as_complete(sandbox):
    project, cli = sandbox
    logs = project.parent / "logs"
    for node, parent in (("a", "b"), ("b", "a"), ("c", "missing")):
        payload = dict(id=node, cwd=str(project), parent_thread_id=parent)
        (logs / (node + ".jsonl")).write_text(
            json.dumps(dict(type="session_meta", payload=payload)) + "\n"
        )
    result = cli("experiment", "plan", "trim-output", "--project-sessions")
    assert result["coverage"]["unlinked_sessions"] == 3
    assert "partial" in result["data"]["reasons"]
