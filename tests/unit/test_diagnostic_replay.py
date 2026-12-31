import json
from pathlib import Path

import pytest


@pytest.fixture
def diag(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import diagnostic_replay

    return diagnostic_replay


def row():
    trace = "Traceback\n  File private.py:13\nValueError: invalid"
    return dict(
        code=1,
        raw="noise" * 2000 + trace + "more" * 20,
        failures=[trace],
        failed=1,
        complete=True,
    )


def test_trace_and_exit(diag):
    data = row()
    r = diag.compact(**data)
    assert r.mode == "filtered" and data["failures"][0] in r.text and r.code == 1
    stats = diag.compare([data], 8000)
    assert stats["messages_kept"] == stats["codes_preserved"] == 1
    assert "private" not in json.dumps(stats)
    assert diag.compact(**data, limit=len(r.text) - 1).mode == "expand"
    assert diag.compact(**data, limit=len(r.text)).mode == "filtered"


def test_fallback(diag):
    for update in [
        dict(code=0),
        dict(code=2),
        dict(code=-9),
        dict(failed=2),
        dict(failures=[" "]),
        dict(complete=False),
        dict(raw="short"),
    ]:
        data = row() | update
        r = diag.compact(**data)
        assert r.text == data["raw"] and r.code == data["code"] and r.mode == "original"
    for update in [
        dict(failed=True),
        dict(code=True),
        dict(failed=-1),
        dict(complete=1),
    ]:
        with pytest.raises(ValueError):
            diag.compact(**(row() | update))


def test_multiple_failures(diag):
    data = row()
    data.update(
        raw="noise " * 100,
        failed=2,
        failures=["first failure at line 7", "second failure at line 8"],
    )
    r = diag.compact(**data)
    assert r.mode == "filtered" and all(x in r.text for x in data["failures"])
    assert diag.compact(**data, limit=10).text == data["raw"]


@pytest.mark.parametrize("location", ["other.py:13", "app.tsx:52:7", "a-b.js:1:2"])
def test_extra_console_location(diag, location):
    data = row()
    data["raw"] += f"\n    at console (/src/{location})"
    result = diag.compact(**data)
    assert result.mode == "original" and result.text == data["raw"]
