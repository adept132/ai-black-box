"""Labelled agent histories. All identifiers and token counts are synthetic."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.adapters import summarize
from ai_black_box.usage_import import render

SECRET = "PRIVATE_SESSION_82"
AGENTS = ["claude-code", "opencode", "openclaw", "copilot", "pi"]


def read(source, *files):
    with TemporaryDirectory() as tmp:
        paths = []
        for i, rows in enumerate(files):
            path = Path(tmp) / f"{i}.jsonl"
            path.write_text("\n".join(map(json.dumps, rows)), encoding="utf8")
            paths.append(path)
        result = summarize(source, paths)
        assert SECRET not in json.dumps(result)
        for lang in ("en", "ru"):
            assert SECRET not in render(result, lang)
        return result


def event(source, mid="x", output=11):
    ids = {"id": mid} if mid is not None else {}
    usage = {"input": 31, "output": output, "cacheRead": 7}
    if source == "claude-code":
        return dict(
            type="assistant",
            message=dict(**ids, usage=dict(input_tokens=31, output_tokens=output)),
        )
    if source == "opencode":
        return dict(info=dict(**ids, role="assistant", tokens=usage))
    if source == "copilot":
        return dict(
            type="assistant.usage",
            **ids,
            data=dict(inputTokens=31, outputTokens=output),
        )
    return dict(type="message", **ids, message=dict(role="assistant", usage=usage))


def session(source, *events, sid=SECRET):
    if source == "claude-code":
        return [dict(e, sessionId=sid) for e in events]
    if source == "opencode":
        return [dict(info={"id": sid}, messages=list(events))]
    if source == "copilot":
        return [dict(type="session.start", data={"sessionId": sid}), *events]
    return [dict(type="session", id=sid, version=3), *events]


@pytest.mark.parametrize("source", AGENTS)
def test_session_scope(source):
    x = event(source)
    y = event(source, "y")
    first = session(source, x, x, y)
    second = session(source, x, sid="two")
    data = read(source, first + second, session(source, x))
    assert data["status"] == "ok"
    assert data["coverage"]["duplicates"] == 2
    assert data["totals"]["output"] == 33
    data = read(source, [x], [x])
    assert data["totals"]["output"] == 22


@pytest.mark.parametrize("source", AGENTS)
def test_quarantine_one_key(source):
    x = event(source)
    data = read(
        source,
        session(
            source,
            x,
            event(source, "x", 99),
            x,
            event(source, None),
            event(source, "y"),
        ),
    )
    assert data["status"] == "partial"
    assert data["reasons"] == {"conflict": 1, "invalid_id": 1}
    assert data["totals"]["output"] == 11
    assert data["coverage"]["valid"] == 1


def test_opencode_array():
    x = event("opencode")
    bad = dict(info=dict(x["info"], sessionID="wrong"))
    data = read(
        "opencode", [session("opencode", x, bad) + session("opencode", x, sid="other")]
    )
    assert data["reasons"] == {"session_mismatch": 1}
    assert data["totals"]["output"] == 22


@pytest.mark.parametrize("version", [1, 2, 3])
def test_pi_versions(version):
    x = event("pi", None if version == 1 else "m")
    warm = dict(
        type="usage",
        kind="cache_warm",
        id="u",
        usage=dict(input=0, output=0, cacheRead=101),
    )
    header = dict(type="session", version=version, id=SECRET)
    data = read("pi", [header, x, warm])
    assert data["status"] == "ok" and data["totals"]["cache_read"] == 108
    for kind in ("branch_summary", "compaction"):
        summary = dict(type=kind, id="s", usage=dict(input=31, output=11, cacheRead=7))
        data = read("pi", [header, x, summary, dict(type=kind, id="unused")])
        assert data["status"] == "ok" and data["totals"]["output"] == 22
        assert read("openclaw", [summary])["status"] == "empty"


def test_version_recovery():
    x = event("pi")
    rows = [dict(type="session", version=4, id="unknown"), x, *session("pi", x)]
    data = read("pi", rows)
    assert data["reasons"] == {"history_version": 1}
    assert data["totals"]["output"] == 11


def g(mid, output=11):
    return dict(type="gemini", id=mid, tokens=dict(input=31, output=output, cached=7))


def test_revision_rewind():
    rows = [
        dict(sessionId=SECRET),
        g("a", 1),
        g("a"),
        dict(type="user", id="u"),
        g("b", 8),
        {"$rewindTo": "u"},
    ]
    data = read("gemini-cli", rows)
    assert data["status"] == "ok" and data["totals"]["output"] == 11
    assert data["coverage"]["valid"] == 1
    data = read("gemini-cli", [g("a"), g("b"), {"$rewindTo": "b"}, g("b", 4)])
    assert data["totals"]["output"] == 15


def test_snapshot_replaces_history_and_reorders():
    rows = [
        g("old", 99),
        {"$set": {"messages": [g("a"), g("b", 3), g("c", 4)]}},
        {
            "$patch": {
                "updates": [{"id": "a", "content": SECRET}],
                "removeIds": ["c"],
                "orderIds": ["a"],
            }
        },
        {"$rewindTo": "a"},
    ]
    data = read("gemini-cli", rows)
    assert data["status"] == "ok" and data["totals"]["output"] == 3


@pytest.mark.parametrize(
    "edit",
    [
        {"$patch": {"id": "a", "tokens": {}}},
        {"$rewindTo": "missing"},
        {"$patch": {"orderIds": ["a", "a"]}},
    ],
)
def test_bad_edit_isolated(edit):
    data = read(
        "gemini-cli",
        [dict(sessionId=SECRET), g("a", 99), edit, dict(sessionId="safe"), g("a")],
    )
    assert data["status"] == "partial" and data["totals"]["output"] == 11


def test_gemini_session_envelopes():
    rows = [
        dict(sessionId=SECRET, messages=[g("a", 1), g("a")]),
        dict(sessionId="other", messages=[g("a")]),
    ]
    data = read("gemini-cli", [rows], [rows[0]])
    assert data["status"] == "ok" and data["totals"]["output"] == 22


def test_set_session_boundaries_and_invalid_revision():
    rows = [
        {"$set": {"sessionId": "first"}},
        g("a"),
        {"$set": {"sessionId": SECRET}},
        g("a"),
        g("bad"),
        dict(type="gemini", id="bad", tokens=None),
    ]
    data = read("gemini-cli", rows)
    assert data["status"] == "partial"
    assert data["totals"]["output"] == 22


def test_bad_session_header_does_not_merge_events():
    x = event("copilot")
    data = read(
        "copilot",
        [dict(type="session.start", data={"sessionId": []}), x, *session("copilot", x)],
    )
    assert data["status"] == "partial" and data["totals"]["output"] == 11


def test_pi_conflicting_session_marker():
    data = read(
        "pi", session("pi", event("pi"), dict(event("pi", "y"), sessionId="other"))
    )
    assert data["reasons"] == {"session_mismatch": 1}
    assert data["totals"]["output"] == 11
