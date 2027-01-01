import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools"


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    import trial_outcomes

    return trial_outcomes


def record(status="empty", **fields):
    return dict(status=status, ms=5, usage=dict(input=12, cached=2, output=3), **fields)


@pytest.mark.parametrize(
    "reason", ["need_context", "no_change", "unsafe_edit", "unknown"]
)
def test_empty_reasons(audit, reason):
    row = audit.trial(record(empty_reason=reason), {}, {})
    assert row["empty"] == row["response_" + reason] == row["tests_not_run"] == 1
    assert not row["invalid"] and not row["accepted"] and not row["infra"]
    assert audit.summarize({"secret": row})["uncached"] == {reason: 10}


def test_unreviewed_and_reviewed(audit):
    rows = {"private": audit.trial(record(explanation="need_context"), {}, {})}
    assert audit.summarize(rows)["responses"] == {"unknown": 1}
    result = audit.summarize(rows, {"private": "need_context"})
    assert result["reviewed"] == 1 and result["responses"] == {"need_context": 1}
    assert audit.summarize(rows)["responses"] == {"unknown": 1}


def test_failures_distinct(audit):
    rows = {
        s: audit.trial(record(s), {}, {})
        for s in ("invalid_edit", "invalid_format", "infra")
    }
    rows["missing"] = audit.trial(dict(record("infra"), usage=None), {}, {})
    result = audit.summarize(rows)
    assert result["responses"] == dict(infra=2, invalid_format=1, invalid_edit=1)
    assert result["missing_usage"] == 1 and result["uncached"]["infra"] == 10
    assert result["tests"] == {"not_run": 4}
    assert sum(r["invalid"] for r in rows.values()) == 2


def test_legacy_panel(audit):
    rows = {}
    for i in range(48):
        rows[str(i)] = dict(
            attempts=1,
            accepted=int(i < 10),
            graded=int(i < 12),
            empty=int(i >= 12),
            uncached=10,
        )
    result = audit.summarize(rows)
    assert result["responses"] == dict(edit=12, unknown=36)
    assert result["tests"] == dict(passed=10, failed=2, not_run=36)
    assert result["uncached"] == dict(edit=120, unknown=360)


@pytest.mark.parametrize(
    "change",
    [
        dict(accepted=1),
        dict(empty=True),
        dict(infra=1),
        dict(uncached=-1),
        dict(response_private=1),
        dict(tests_passed=1),
        dict(attempts=2),
        dict(response_need_context=1, response_unknown=1),
    ],
)
def test_bad_rows(audit, change):
    row = dict(audit.trial(record(), {}, {}))
    row.update(change)
    with pytest.raises(ValueError):
        audit.summarize({"x": row})


@pytest.mark.parametrize(
    "status,reason",
    [
        ("empty", "private"),
        ("infra", "need_context"),
        ("invalid_format", "no_change"),
        ("empty", None),
    ],
)
def test_bad_reason(audit, status, reason):
    with pytest.raises(ValueError):
        audit.trial(record(status, empty_reason=reason), {}, {})


@pytest.mark.parametrize(
    "review", [{"y": "no_change"}, {"x": "unsafe_edit"}, {"x": "private"}]
)
def test_no_override(audit, review):
    with pytest.raises(ValueError):
        audit.summarize(
            {"x": audit.trial(record(empty_reason="need_context"), {}, {})}, review
        )


def test_private_cli(tmp_path):
    path = tmp_path / "private.json"
    review = tmp_path / "review.json"
    path.write_text(
        json.dumps({"private": dict(attempts=1, empty=1, accepted=0, uncached=2)})
    )
    cmd = [
        sys.executable,
        str(TOOLS / "trial_outcomes.py"),
        str(path),
        "--review",
        str(review),
    ]
    review.write_text('{"private":"no_change"}')
    ok = subprocess.run(cmd, capture_output=True, check=True)
    assert json.loads(ok.stdout)["responses"] == {"no_change": 1}
    assert b"private" not in ok.stdout + ok.stderr
    review.write_text('{"private":"no_change","private":"unsafe_edit"}')
    bad = subprocess.run(cmd, capture_output=True)
    assert bad.returncode and not bad.stdout and b"private" not in bad.stderr
