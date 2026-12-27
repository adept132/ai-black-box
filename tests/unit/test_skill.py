import json

from ai_black_box.cli import main


def test_unknown_scope(monkeypatch, capsys):
    monkeypatch.delenv("CODEX_THREAD_ID", raising=False)
    main(["diagnose", "--current", "--json"])
    assert json.loads(capsys.readouterr().out)["status"] == "scope_unknown"
