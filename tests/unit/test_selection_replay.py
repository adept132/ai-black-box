from pathlib import Path

import pytest


def test_selection(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import selection_replay as s

    a = dict(
        status="fail",
        passed=3,
        failed=["a", "b"],
        code=1,
        skipped=0,
        errors=0,
        cases="set",
        ms=20,
    )
    b = a | dict(passed=5, failed=[], code=0, status="pass")

    def group(row):
        return dict(base_hidden=a, select_hidden=row, fixed_hidden=b)

    inputs = {
        "all_failures": a | dict(passed=0),
        "miss": b | dict(passed=2),
        "partial": a | dict(failed=["a"]),
        "unchanged": a,
        "empty": b | dict(passed=0),
        "drift": a | dict(failed=["z"]),
        "infra": dict(status="timeout"),
    }
    for k, row in inputs.items():
        assert s.classify(group(row)) == k
    assert s.classify(group(a) | dict(fixed_hidden=a)) == "invalid_control"
    assert (
        s.classify(group(a) | dict(fixed_hidden=b | dict(cases="other")))
        == "invalid_control"
    )
    assert s.classify(group(b | dict(passed=0, code=5, status="infra"))) == "empty"
    assert (
        s.summarize({k: group(v) for k, v in inputs.items()})["paired"][
            "selected_failures"
        ]
        == 5
    )
    with pytest.raises(ValueError):
        s.classify(group(a | dict(passed=True)))
