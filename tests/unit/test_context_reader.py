import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import context_reader

    return context_reader.Context


def docs():
    return {
        "private.py": [
            "def launch_demo(value: Detail):",
            "    item = transform(value)",
            "    raise MissingError(item)",
        ],
        "types.py": ["class Detail:", "    value: int"],
        "a.py": ["def transform(value):", "    return value"],
        "caller.py": ["launch_demo(x)"],
        "handler.py": ["except MissingError as error:", "    show(error)"],
    }


@pytest.mark.parametrize(
    "kind,name,path",
    [
        ("definition", "transform", "a.py"),
        ("caller", "launch_demo", "caller.py"),
        ("type", "Detail", "types.py"),
        ("handler", "MissingError", "handler.py"),
    ],
)
def test_edges(reader, kind, name, path):
    c = reader(docs(), ["launch", "demo"])
    assert c.request()["path"] == "private.py"
    step = c.request(kind, name)
    assert step["path"] == path and step["reason"] == kind
    assert c.finish()["status"] == "sufficient"


def test_ts_and_terms(reader):
    c = reader(
        {
            "a.ts": ["const resetFormat = true;"],
            "b.ts": ["function setFormat(v: Entry) {"],
            "data.ts": ["export interface Entry {}"],
        },
        ["set", "format"],
    )
    assert c.request()["path"] == "b.ts"
    assert c.request("type", "Entry")["path"] == "data.ts"
    assert (
        reader({"a.ts": ["const resetFormat = true;"]}, ["set"]).run()["missing"]
        == "query_match"
    )


def test_no_hint(reader):
    c = reader(docs(), ["launch", "demo"])
    c.request()
    assert c.request("definition", "not_in_input") is None
    assert c.status == "no_new_lines" and c.missing == "definition"
    with pytest.raises(ValueError):
        c.request()


def test_coverage(reader):
    lines = ["def collect():"] + ["    row = " + str(i) for i in range(900)]
    c = reader({"file.py": lines}, ["collect"])
    steps = [c.request()] + [c.request("continue") for _ in range(3)]
    assert c.attempts == 4 and c.status in {"request_limit", "budget_limit"}
    end = 0
    for item in steps:
        assert item["start"] == end + 1
        end = item["end"]
        assert (
            item["text"]
            == f"file.py L{item['start']}-{end}\n"
            + "\n".join(lines[item["start"] - 1 : end])
            + "\n"
        )
    assert sum(len(s["text"]) for s in steps) == c.used <= 8000
    assert c.finish()["missing"] is None


def test_alternative(reader):
    c = reader({"a.ts": ["const alpha = 0;"], "b.ts": ["alpha()"]}, ["alpha"])
    c.request()
    assert c.request("alternative")["path"] == "b.ts"
    assert c.request("alternative") is None
    assert c.status == "no_new_lines"


def test_budget(reader):
    c = reader({"a.py": ["collect"]}, ["collect"], budget=7)
    assert c.run()["status"] == "budget_limit" and not c.steps
    assert reader({"a.py": ["значение"]}, ["значение"]).request()["characters"] == len(
        "a.py L1-1\nзначение\n"
    )
    for v in [True, 0, 8001]:
        with pytest.raises(ValueError):
            reader(docs(), ["demo"], v)


@pytest.mark.parametrize("path", ["../x", "C:/x", "/abs", "header\nx"])
def test_reject(reader, path):
    with pytest.raises(ValueError):
        reader({path: ["x"]}, ["x"])


def test_cli(reader, tmp_path):
    f = tmp_path / "local.json"

    def call(*flags):
        return subprocess.run(
            [sys.executable, sys.modules["context_reader"].__file__, f, *flags],
            capture_output=True,
        )

    f.write_text(json.dumps(dict(documents=docs(), terms=["launch", "demo"])), "utf8")
    result = call()
    assert (
        not result.returncode
        and b"private" not in result.stdout
        and b"launch" not in result.stdout
    )
    assert b"private.py" in call("--include-source").stdout
    f.write_text('{"private":1,"private":2}', "utf8")
    bad = call()
    assert bad.returncode and not bad.stdout and b"private" not in bad.stderr


def test_reconsider_after_two_windows(reader):
    docs = {
        "a.py": ["def unique_problem():"] + ["    more_data()"] * 900,
        "b.py": ["problem()"],
    }
    session = reader(docs, ["unique", "problem"])
    assert [session.request()["path"] for _ in range(3)] == ["a.py", "a.py", "b.py"]
    manual = reader(docs, ["unique", "problem"])
    manual.request()
    assert (
        manual.request("continue")["path"]
        == manual.request("continue")["path"]
        == "a.py"
    )


def test_raise_is_not_a_handler(reader):
    c = reader(
        {
            "a.py": ["def widget(): raise MissingError()"],
            "b.py": ["raise MissingError()"],
        },
        ["widget"],
    )
    c.request()
    assert c.request("handler", "MissingError") is None


def test_unrelated_handler_line(reader):
    c = reader(
        {
            "a.py": ["def start(): return None"],
            "b.py": ["case None:", "    pass"],
            "c.ts": ["catch (err) { setLoadError(true) }"],
        },
        ["start"],
    )
    c.request()
    assert not c.handlers
    assert c.request("handler") is None


@pytest.mark.parametrize(
    "handler",
    [
        "except (KeyError, app.MissingError):",
        "if (e instanceof MissingError) {",
        "catch (e: MissingError) {",
    ],
)
def test_matching_handler(reader, handler):
    c = reader(
        {"a.py": ["def start(): raise MissingError()"], "b.py": [handler]}, ["start"]
    )
    c.request()
    assert c.request("handler", "MissingError")["path"] == "b.py"


def test_call_boundary(reader):
    c = reader(
        {"a.ts": ["const id = " + "a" * 8000, "42bad()", "obj.valid()", "$next()"]},
        ["id"],
    )
    assert set(c.calls) == {"valid", "$next"}
