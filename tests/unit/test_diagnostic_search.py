import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def search(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import diagnostic_search

    return diagnostic_search


def sample():
    return dict(
        documents={
            "one/private.py": ["def start():", "    return 7"],
            "two/private.py": [
                "@decorator",
                "async def receive():",
                "    return 3",
                "value = 1",
            ],
        },
        terms=["start"],
        log='File "two/private.py", line 3',
    )


@pytest.mark.parametrize(
    "log",
    [
        "private.py:2",
        "../one/private.py:2",
        "one/private.py:0",
        "one/private.py:12",
        "outside.py:1",
        "",
        "one/private.py:9999999999999999",
    ],
)
def test_unusable_log_preserves_control(search, log):
    x = search.compare(**(sample() | dict(log=log)))
    assert not x["resolved"]
    m = x["modes"]
    assert m["adaptive"]["spans"] == m["diagnostic"]["spans"]
    assert m["function"]["spans"] == m["combined"]["spans"]


def test_coordinates_and_boundaries(search):
    m = search.compare(**sample())["modes"]
    assert m["adaptive"]["spans"][0][0] == "one/private.py"
    assert m["diagnostic"]["anchored"]
    assert m["diagnostic"]["spans"][0] == ("two/private.py", 0, 4)
    assert m["combined"]["spans"][0] == ("two/private.py", 0, 3)
    assert m["combined"]["boundary"] == "whole"
    assert search.grade(
        m["combined"]["spans"][:1], [("two/private.py", 2, 2), ("two/private.py", 3, 4)]
    ) == dict(file=True, line=True, regions=1, total=2)


def test_ts_and_windows(search):
    data = {"src/mod.tsx": ["func()", "next()", "end()"]}
    log = "missing.ts:3:1\n    at test (C:\\repo\\src\\mod.tsx:2:9)"
    result = search.compare(
        data, ["func"], log, functions=lambda p, lines: [(0, 3), (1, 2)]
    )
    assert result["skipped"] == {"outside": 1}
    assert result["modes"]["combined"]["spans"][0] == ("src/mod.tsx", 1, 2)
    with pytest.raises(ValueError):
        search.compare(data, ["func"], log, functions=lambda p, lines: [(1, 4)])


def test_large_function_and_cost(search):
    data = {"mod.py": ["def start():"] + ["    pass"] * 100}
    m = search.compare(data, ["start"], "mod.py:10", cap=200)["modes"]
    assert m["combined"]["boundary"] == "too_large"
    for row in m.values():
        text = "".join(
            f"{p} L{a + 1}-{b}\n" + "\n".join(data[p][a:b]) + "\n"
            for p, a, b in row["spans"]
        )
        assert len(text) == row["chars"] <= 200
        assert row["reads"] <= 4
        assert len({(p, i) for p, a, b in row["spans"] for i in range(a, b)}) == sum(
            b - a for p, a, b in row["spans"]
        )


def test_cli_private_and_no_reference(search, tmp_path):
    path = tmp_path / "data.json"
    for data in [sample(), sample() | dict(targets=["private"])]:
        path.write_text(json.dumps(data))
        r = subprocess.run([sys.executable, search.__file__, path], capture_output=True)
        assert b"private" not in r.stdout + r.stderr and b"receive" not in r.stdout
        if "targets" in data:
            assert r.returncode == 2 and not r.stdout
        else:
            assert r.returncode == 0 and json.loads(r.stdout)["resolved"]
