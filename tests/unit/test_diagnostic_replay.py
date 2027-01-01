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


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("one/mod.py:3", "two/mod.py:3"),
        (r"C:\one\mod.tsx:3:4", r"D:\one\mod.tsx:3:4"),
        ("one/mod.py:3", "mod.py:3"),
        ("pkg/a.js:1:2", "pkg/a.js:1:3"),
        ('File "dir one/mod.py", line 2', 'File "dir two/mod.py", line 2'),
        ("a.py:1", "a.py:1"),
    ],
)
def test_distinct_coordinates(diag, left, right):
    from diagnostic_trials import diagnostic_loss

    raw = "noise\n" * 100 + left + "\n" + right
    assert diagnostic_loss(raw, [left], left)["locations"] == 1
    r = diag.compact(1, raw, [left], failed=1, complete=True)
    assert r.mode == "original" and r.text == raw


def test_ambiguous_and_unambiguous(diag):
    for location in ["one/a.py:1\nmod.py:3\none/mod.py:3", "dir with spaces/mod.py:3"]:
        raw = "...\n" * 100 + location
        msg = location.replace("dir with ", "")
        assert diag.compact(1, raw, [msg], failed=1, complete=True).mode == "original"
    msg = "one/mod.py:3\ntwo/mod.py:3"
    assert (
        diag.compact(1, "noise\n" * 100 + msg, [msg], failed=1, complete=True).mode
        == "filtered"
    )


def test_selective_delivery(diag):
    raw = "extra\r\none/mod.py:3\r\nmore\r\nmore\r\n" + "private" * 100
    data = dict(
        raw=raw, failures=["one/mod.py:3\nmore"], code=1, complete=True, failed=1
    )
    result = diag.compact(**data)
    session = diag.LineReplay(raw, result, data["failures"])
    assert session.request(1, 3) == "1 | extra\r\n3 | more\r\n"
    assert session.request(1, 3) == ""
    assert session.request(2, 4) == "4 | more\r\n"
    for args in [(True, 3), (0, 1), (4, 3), (1, 6)]:
        with pytest.raises(ValueError):
            session.request(*args)
    stats = diag.compare([dict(data, requests=[[1, 3], [1, 3], [2, 4]])], 8000)
    assert stats["repeat_requests"] == stats["empty_requests"] == 1
    assert stats["delivered_lines"] == 3 and stats["skipped_lines"] == 6
    assert stats["delivered_chars"] == len(result.text) + stats["extra_chars"]
    assert "private" not in json.dumps(stats)
    stats = diag.compare([dict(data, complete=False, requests=[[1, 5]])], 8000)
    assert stats["delivered_chars"] == len(raw) and stats["extra_chars"] == 0
