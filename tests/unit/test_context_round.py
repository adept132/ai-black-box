import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools"


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    import context_round

    return context_round


def snapshot():
    return dict(
        documents={
            "private.py": [
                "start()",
                "def start():",
                "    secret()",
                "def secret():",
                "    pass",
            ],
            "b.py": ["x"] * 2500,
        },
        spans=[["private.py", 0, 1]],
        log="b.py:2 b.py:2000",
    )


def need(**changes):
    return dict(
        dict(
            status="empty",
            empty_reason="need_context",
            ms=30,
            usage=dict(input=100, cached=20, output=10),
        ),
        **changes,
    )


def loc(line):
    return dict(fact="location", path="b.py", line=line)


def grade(ok):
    return dict(
        status="pass" if ok else "fail",
        code=int(not ok),
        skipped=0,
        errors=0,
        passed=1 + int(ok),
        failed=[] if ok else ["a" * 24],
        cases="c" * 24,
        diagnostic=[],
    )


def test_two_steps_with_full_cost(api):
    calls = []

    def invoke(i, initial, extra):
        calls.append(i)
        assert initial == "private.py L1-1\nstart()\n"
        if i == 1:
            assert not extra
            return need(context_requests=[loc(2), loc(2000)])
        assert extra.count("b.py L") == 2 and 1980 <= len(extra) <= 2000
        return dict(
            status="graded",
            result=grade(True),
            ms=51,
            repeated_input=77,
            usage=dict(input=220, cached=100, output=15),
        )

    result = api.run(snapshot(), invoke, base=grade(False), reference=grade(True))
    assert calls == [1, 2] and result["accepted"]
    assert result["totals"] == dict(
        input=320, cached=120, uncached=200, output=25, repeated_input=77, ms=81
    )
    assert (
        result["total_ms"] >= 81
        and result["delivered_chars"]
        == result["initial_chars"] * 2 + result["extra_chars"]
    )
    assert all(
        s not in json.dumps(result) for s in ["private", "secret", "start()", "b.py"]
    )


def test_no_third_step_or_unearned_credit(api):
    first = need(context_request=loc(2))
    result = api.replay(snapshot(), dict(steps=[first, first]))
    assert result["stop"] == "limit" and not result["accepted"]
    assert result["totals"]["repeated_input"] is None
    assert result["totals"]["input"] == 200
    with pytest.raises(ValueError):
        api.replay(snapshot(), dict(steps=[first] * 3))


def test_second_anchor_cannot_use_new_context(api):
    req = need(
        context_requests=[
            dict(fact="definition", symbol="start"),
            dict(fact="definition", symbol="secret"),
        ]
    )
    result = api.replay(snapshot(), dict(steps=[req, need(empty_reason="unsafe_edit")]))
    assert [x["code"] for x in result["decisions"]] == ["added", "unseen"]
    assert not result["accepted"]


def test_reservations_exclude_overlaps(api):
    data = snapshot()
    data["log"] = "b.py:2 b.py:301"
    data["documents"]["b.py"] = [str(i) for i in range(500)]

    def invoke(i, initial, extra):
        if i == 1:
            return need(context_requests=[loc(2), loc(301)])
        lines = [s for s in extra.splitlines() if s.isdigit()]
        assert len(set(lines)) == len(lines) and len(lines) > 300
        return need(empty_reason="no_change")

    result = api.run(data, invoke)
    assert len(result["decisions"]) == 2 and result["extra_chars"] <= 2000


def test_identical_requests_and_infra(api):
    req = need(context_requests=[loc(2), loc(2)])
    result = api.replay(
        snapshot(), dict(steps=[req, dict(status="infra", usage=None, ms=145)])
    )
    assert [x["code"] for x in result["decisions"]] == ["added", "already_shown"]
    assert result["missing_usage"] == 1 and result["totals"]["input"] is None
    assert result["steps"][0]["uncached"] == 80 and result["totals"]["ms"] == 175


@pytest.mark.parametrize(
    "row,stop",
    [
        (need(), "missing"),
        (need(empty_reason="no_change"), "final"),
        (need(context_request=loc(4)), "no_addition"),
        (
            need(context_request=dict(fact="location", path="private.py", line=1)),
            "no_addition",
        ),
        (
            dict(
                status="invalid_format", ms=1, usage=dict(input=1, cached=0, output=0)
            ),
            "final",
        ),
    ],
)
def test_one_step(api, row, stop):
    result = api.replay(snapshot(), dict(steps=[row]))
    assert result["stop"] == stop and not result["extra_chars"]
    with pytest.raises(ValueError):
        api.replay(snapshot(), dict(steps=[row, row]))


def test_header_included_and_overlap_rejected(api):
    data = snapshot()
    data["documents"]["private.py"] = ["x" * (4000 - len("private.py L1-1\n\n"))]
    assert api.replay(data, dict(steps=[need()]))["initial_chars"] == 4000
    data["documents"]["private.py"][0] += "x"
    with pytest.raises(ValueError):
        api.replay(data, dict(steps=[need()]))
    data = snapshot()
    data["spans"] *= 2
    with pytest.raises(ValueError):
        api.replay(data, dict(steps=[need()]))


@pytest.mark.parametrize(
    "row",
    [
        need(context_requests=[loc(2)] * 3),
        need(context_requests=[]),
        need(context_request=loc(2), context_requests=[loc(2)]),
        need(context_request=loc(2), empty_reason="unsafe_edit"),
        need(edits=[{}]),
        need(repeated_input=1),
        need(context_request=loc(2)),
    ],
)
def test_invalid_receipts(api, row):
    with pytest.raises(ValueError):
        api.replay(snapshot(), dict(steps=[row]))


def test_cli_privacy(tmp_path):
    a, b = tmp_path / "view", tmp_path / "receipt"
    a.write_text(json.dumps(snapshot()))
    b.write_text(json.dumps(dict(steps=[need(context_request=loc(2)), need()])))
    cmd = [sys.executable, str(TOOLS / "context_round.py"), str(a), str(b)]
    result = subprocess.run(cmd, capture_output=True, check=True)
    assert json.loads(result.stdout)["stop"] == "limit"
    assert not result.stderr and b"private" not in result.stdout
    b.write_text('{"secret":1,"secret":2}')
    bad = subprocess.run(cmd, capture_output=True)
    assert bad.returncode == 2 and not bad.stdout and b"secret" not in bad.stderr


def test_full_budget_and_replay_total(api):
    data = dict(
        documents={
            "a.py": ["a" * (4000 - len("a.py L1-1\n\n"))],
            "b.py": ["b" * (2000 - len("b.py L1-1\n\n"))],
        },
        spans=[["a.py", 0, 1]],
        log="b.py:1",
    )
    req = need(context_request=loc(1))
    result = api.replay(data, dict(steps=[req, need(repeated_input=80)]))
    assert result["initial_chars"] == 4000 and result["extra_chars"] == 2000
    assert result["delivered_chars"] == 10000 and result["totals"]["input"] == 200
    data["documents"]["b.py"][0] += "!"
    result = api.replay(data, dict(steps=[req]))
    assert (
        result["stop"] == "no_addition" and result["decisions"][0]["code"] == "budget"
    )


def test_attempts_cannot_expand_permissions(api):
    data = snapshot()
    req = need(
        context_requests=[dict(fact="location", path="../hidden.py", line=1), loc(2)]
    )
    result = api.replay(data, dict(steps=[req, need()]))
    assert [x["code"] for x in result["decisions"]] == ["invalid", "added"]
    assert "hidden" not in json.dumps(result)
    with pytest.raises(ValueError):
        api.replay(data, dict(steps=[req, need(repeated_input=101)]))
