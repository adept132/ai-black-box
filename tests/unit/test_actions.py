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
