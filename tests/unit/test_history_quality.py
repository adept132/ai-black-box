from pathlib import Path

import pytest


@pytest.fixture
def quality(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import history_quality

    return history_quality


def evidence():
    good = dict(
        status="pass",
        passed=2,
        failed=[],
        skipped=0,
        errors=0,
        code=0,
        diagnostic=[],
        cases="a" * 24,
    )
    bad = good | dict(status="fail", passed=1, failed=["b" * 24], code=1)
    return dict(base_open=good, fixed_open=good, base_hidden=bad, fixed_hidden=good)


def test_controlled_syntax_failure(quality):
    rows = evidence()
    failure = dict(rows["base_hidden"], diagnostic=["SyntaxError"])
    assert quality.evaluate(dict(rows, fixed_hidden=failure)) == "edit_defect"
    assert (
        quality.evaluate(dict(rows, base_hidden=failure, fixed_hidden=failure))
        == "infra"
    )
    assert (
        quality.evaluate(dict(rows, fixed_hidden=dict(failure, cases="d" * 24)))
        == "infra"
    )
    assert (
        quality.evaluate(
            dict(
                rows,
                fixed_hidden=dict(failure, diagnostic=["SyntaxError", "ImportError"]),
            )
        )
        == "infra"
    )


def test_quality(quality):
    rows = evidence()
    assert quality.report(
        {
            "results": {"item": rows},
            "scopes": {
                "item": {
                    "before": {"mod": "a" * 64},
                    "after": {"mod": "b" * 64},
                    "allowed": ["mod"],
                }
            },
        }
    ) == {"distinguished": 1}
    for key, other, outcome in [
        ("base_open", "base_hidden", "baseline_failed"),
        ("fixed_open", "base_hidden", "regression"),
        ("fixed_hidden", "base_hidden", "unresolved"),
        ("base_hidden", "base_open", "not_reproduced"),
    ]:
        assert quality.evaluate(rows | {key: rows[other]}) == outcome
    for changes, outcome in [
        (dict(status="missing"), "missing"),
        (dict(status="timeout"), "timeout"),
        (dict(code=2), "infra"),
        (dict(diagnostic=["ImportError"]), "infra"),
        (dict(skipped=1), "skipped"),
        (dict(cases="d" * 24), "case_drift"),
    ]:
        assert (
            quality.evaluate(rows | dict(base_hidden=rows["base_hidden"] | changes))
            == outcome
        )
    with pytest.raises(ValueError):
        quality.evaluate({})
    with pytest.raises(ValueError):
        quality.evaluate(rows | dict(base_hidden=rows["base_hidden"] | dict(failed=[])))


def test_scope(quality):
    before = {"src/a": "a" * 64, "test/b": "b" * 64}
    fixed = before | {"src/a": "c" * 64}
    assert quality.patch_allowed(before, fixed, ["src/a"])
    for after in (before, {"src/a": "c" * 64}, fixed | {"extra": "c" * 64}):
        assert not quality.patch_allowed(before, after, ["src/a"])
    for k in ["../oops", "/root", "test/B", ".git/a", "C:/tmp"]:
        with pytest.raises(ValueError):
            quality.patch_allowed(before, fixed | {k: "c" * 64}, ["src/a"])


def test_missing_scope_and_infra(quality):
    record = {"results": {"task": evidence()}, "scopes": {}}
    with pytest.raises(ValueError):
        quality.report(record)
    record["scopes"]["task"] = {
        "before": {},
        "after": {"tests/file": "d" * 64},
        "allowed": ["app"],
    }
    assert quality.report(record) == {"scope_violation": 1}
    rows = evidence()
    rows["base_hidden"]["diagnostic"] = ["UndefinedTableError"]
    assert quality.evaluate(rows) == "infra"
