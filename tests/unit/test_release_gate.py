import json
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def gate(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    return runpy.run_path(str(ROOT / "tools/release_gate.py"))


def evidence(gate):
    rows = gate["cases"]()
    return dict(
        tests={"passed": 100},
        cases={
            k: "passed" if mode == "auto" else "pending_" + mode
            for k, (mode, _) in rows.items()
        },
    )


def decision():
    return dict(
        tag="v1.0.0",
        open_blockers=[],
        decisions={
            key: dict(outcome="verified", evidence="synthetic record")
            for key in (
                "T12",
                "T13",
                "T14",
                "T21",
                "installation",
                "accessibility",
                "product",
                "privacy",
                "performance",
            )
        },
    )


def test_candidate_does_not_authorize_stable(gate):
    report = evidence(gate)
    verify = gate["verify"]
    assert verify("v1.0.0-rc.3", report, None) == "candidate"
    for tag in ("v1.0.0", "v1.0.0-rc.3-extra"):
        with pytest.raises(ValueError):
            verify(tag, report, None)
    review = decision()
    assert verify("v1.0.0", report, review) == "stable"
    for bad in (
        dict(review, tag="v0.16.10"),
        dict(review, open_blockers=["data loss"]),
    ):
        with pytest.raises(ValueError):
            verify("v1.0.0", report, bad)


def test_unresolved_or_skipped_evidence(gate):
    report = evidence(gate)
    review = decision()
    verify = gate["verify"]
    item = review["decisions"]["T21"]
    item["outcome"] = "owner_accepted_risk"
    with pytest.raises(KeyError):
        verify("v1.0.0", report, review)
    item["risk"] = "synthetic risk"
    assert verify("v1.0.0", report, review) == "stable"
    report["cases"]["T20"] = "skipped"
    report["tests"]["skipped"] = 1
    with pytest.raises(KeyError):
        verify("v1.0.0", report, review)
    review["decisions"].update(T20=item, skipped_tests=item)
    assert verify("v1.0.0", report, review) == "stable"
    report["tests"]["failure"] = 1
    for tag in ("v1.0.0-rc.3", "v1.0.0"):
        with pytest.raises(ValueError):
            verify(tag, report, review)


def test_missing_and_duplicate_review(gate, tmp_path, capsys):
    data = tmp_path / "summary.json"
    data.write_text(json.dumps(evidence(gate)), encoding="utf8")
    path = tmp_path / "PRIVATE.json"
    main = gate["main"]
    assert main("v1.0.0", data, path) == 1
    path.write_text('{"tag":"PRIVATE","tag":"v1.0.0"}', encoding="utf8")
    assert main("v1.0.0", data, path) == 1
    assert "PRIVATE" not in capsys.readouterr().err
    path.write_text(json.dumps(decision()), encoding="utf8")
    assert main("v1.0.0", data, path) == 0
