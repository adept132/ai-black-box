import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def scorer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import failure_progress

    return failure_progress


def run(cases):
    return dict(
        snapshot="seed",
        suite="tests",
        environment="env",
        complete=True,
        code=int(any(v != "pass" for v in cases.values())),
        cases=cases,
    )


def suite(a, b):
    return dict(before=run(a), after=run(b), reference=run(dict.fromkeys(a, "pass")))


def example():
    return dict(
        primary=suite(
            {"secret": {"site": "file.ts:1", "kind": "toEqual"}},
            {"secret": {"site": "file.ts:2", "kind": "toBe"}},
        )
    )


def test_change_is_not_progress(scorer):
    result = scorer.compare(example())
    assert result["state"] == "changed_failure"
    assert not result["primary_passed"]
    assert result["primary"]["kind_changed"] == result["primary"]["site_changed"] == 1
    assert result["primary"]["resolved"] == 0
    assert "secret" not in json.dumps(result)


def test_properties(scorer):
    r = example()
    r["properties"] = {
        "copy": suite({"first": {}, "nested": {}}, {"first": "pass", "nested": {}})
    }
    got = scorer.compare(r)
    assert got["state"] == "partial" and not got["primary_passed"]
    assert got["primary"]["total"] == 1
    assert got["properties"]["resolved"] == 1
    r["properties"]["other"] = r["properties"]["copy"]
    with pytest.raises(ValueError):
        scorer.compare(r)


def test_swapped_and_missing(scorer):
    got = scorer.compare(
        dict(primary=suite(dict(a={}, b="pass"), dict(a="pass", b={})))
    )
    assert got["state"] == "mixed"
    assert got["primary"]["regressed"] == got["primary"]["resolved"] == 1
    assert (
        scorer.compare(dict(primary=suite(dict(a={}), dict(a={}))))["state"]
        == "inconclusive"
    )
    assert (
        scorer.compare(dict(primary=suite(dict(a={}), dict(a="pass"))))["state"]
        == "accepted"
    )


def test_values_and_location(scorer):
    msg = "Error: expect(received).toBe(expected)\nExpected: true\nReceived: false\n    at Object.toBe (/some/test.ts:5:2)"
    a = scorer.diagnostic(msg)
    assert a == dict(site="test.ts:5:2", kind="toBe", expected="true", actual="false")
    b = a | {"expected": "false", "actual": "true"}
    stats = scorer.compare(dict(primary=suite({"k": a}, {"k": b})))["primary"]
    assert stats["expected_changed"] == stats["actual_changed"] == 1
    assert scorer.diagnostic("test_a.py:42: AssertionError")["kind"] == "AssertionError"
    assert (
        scorer.compare(dict(primary=suite({"k": a}, {"k": a})))["state"] == "unchanged"
    )


@pytest.mark.parametrize(
    "bad",
    [
        dict(complete=False),
        dict(code=True),
        dict(code=0),
        dict(snapshot="drift"),
        dict(environment="drift"),
        dict(suite="other"),
        dict(cases={"secret": "skip"}),
        dict(cases={"other": {}}),
        dict(cases={"secret": {"site": 12}}),
    ],
)
def test_rejects_incomplete(scorer, bad):
    r = example()
    r["primary"]["after"].update(bad)
    with pytest.raises(ValueError):
        scorer.compare(r)


def test_reference(scorer):
    r = example()
    r["primary"]["reference"] = r["primary"]["before"]
    with pytest.raises(ValueError):
        scorer.compare(r)


def test_cli(scorer, tmp_path):
    f = tmp_path / "private.json"

    def call(s):
        f.write_text(s, "utf8")
        return subprocess.run(
            [sys.executable, scorer.__file__, f], capture_output=True, text=True
        )

    result = call(json.dumps(example()))
    assert (
        result.returncode == 0 and not result.stderr and "secret" not in result.stdout
    )
    bad = call('{"secret":1,"secret":2}')
    assert bad.returncode != 0 and not bad.stdout and "secret" not in bad.stderr
