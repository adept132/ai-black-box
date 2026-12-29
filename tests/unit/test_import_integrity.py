"""Regression contract for the independent 0.8.0 audit."""

import json
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.adapters import summarize
from ai_black_box.usage_import import render

CHAT = {"prompt_tokens": 31, "completion_tokens": 11}
SECRET = "PRIVATE_</script>"


@pytest.fixture
def folder():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


def test_audit_contract(folder):
    audit = runpy.run_path(
        str(Path(__file__).resolve().parents[2] / "tools/audit_import_080.py")
    )
    assert audit["baseline"](folder, None) == 24
    cases = list(audit["probe"](folder, None))
    assert len(cases) == 48
    assert not [case for case in cases if not case["met"]]


def report(folder, source, *documents):
    paths = []
    for i, doc in enumerate(documents):
        path = folder / f"{i}.jsonl"
        path.write_text(
            "\n".join(x if isinstance(x, str) else json.dumps(x) for x in doc),
            encoding="utf8",
        )
        paths.append(path)
    return summarize(source, paths)


@pytest.mark.parametrize(
    "bad,reason",
    [
        ('{"usage":{"prompt_tokens":1,"prompt_tokens":2}}', "duplicate_key"),
        (dict(usage=dict(CHAT, total_tokens=10)), "total_mismatch"),
        (dict(usage=dict(CHAT, prompt_tokens_details=False)), "details_type"),
        (
            dict(
                usage=dict(input_tokens=31, output_tokens=11, input_tokens_details=[])
            ),
            "details_type",
        ),
        (
            dict(usage=dict(input_tokens=31, output_tokens=11, total_tokens=99)),
            "total_mismatch",
        ),
        (
            dict(usage=dict(CHAT, prompt_tokens_details={"cached_tokens": 32})),
            "cache_range",
        ),
        (
            dict(id=SECRET, object="chat.completion.chunk", usage=None),
            "incomplete_stream",
        ),
        ('{"usage":NaN}', "invalid_json"),
        ("[" * 10000 + "]" * 10000, "invalid_json"),
    ],
)
def test_partial_reasons(folder, bad, reason):
    data = report(folder, "openai", [bad, dict(id="good", usage=CHAT, content=SECRET)])
    assert data["status"] == "partial"
    assert data["totals"]["output"] == 11
    assert data["reasons"] == {reason: 1}
    assert SECRET not in json.dumps(data)
    for lang, title in [
        ("ru", "Причины неполного покрытия"),
        ("en", "Why coverage is partial"),
    ]:
        html = render(data, lang)
        assert title in html and "PRIVATE_" not in html


def test_conflict_never_reinstated(folder):
    first = dict(id=SECRET, usage=CHAT)
    data = report(
        folder,
        "openai",
        [
            first,
            dict(id=SECRET, usage=dict(CHAT, completion_tokens=1)),
            first,
            dict(usage=CHAT),
        ],
    )
    assert data["status"] == "partial" and data["reasons"] == {"conflict": 1}
    assert data["totals"]["output"] == 11
    assert "PRIVATE_" not in json.dumps(data)


def test_gemini_scope_and_retraction(folder):
    first = dict(type="gemini", id=SECRET, tokens=dict(input=31, output=11, cached=7))
    last = dict(first, tokens=dict(input=12, output=3))
    data = report(folder, "gemini-cli", [first, last], [first])
    assert data["status"] == "ok" and data["totals"]["output"] == 14
    assert data["available"]["cache_read"] == 1 and data["totals"]["cache_read"] is None
    for bad in [
        dict(first, tokens={}),
        {"$rewindTo": "x"},
        {"$set": {"messages": []}},
        {"$patch": {}},
    ]:
        data = report(folder, "gemini-cli", [first], [first, bad])
        assert data["status"] == "partial" and data["totals"]["output"] == 11


def test_pi_branch_summary(folder):
    data = report(
        folder,
        "pi",
        [
            dict(type="branch_summary", usage=dict(input=31, output=11)),
            dict(type="compaction"),
        ],
    )
    assert data["status"] == "ok" and data["totals"]["output"] == 11


def test_otlp_ambiguous_type(folder):
    attrs = [
        dict(key="gen_ai.usage." + k + "_tokens", value=dict(intValue="7"))
        for k in ["input", "output"]
    ]
    bad = attrs + [
        dict(
            key="gen_ai.usage.cache_read.input_tokens",
            value=dict(intValue="1", stringValue=SECRET),
        )
    ]
    data = report(
        folder,
        "otel",
        [
            dict(
                resourceSpans=[
                    dict(
                        scopeSpans=[
                            dict(spans=[dict(attributes=a) for a in [attrs, bad]])
                        ]
                    )
                ]
            )
        ],
    )
    assert data["reasons"] == {"otel_type": 1} and data["totals"]["output"] == 7


def test_inner_duplicate(folder):
    data = report(
        folder,
        "cline",
        [dict(say="api_req_started", text='{"tokensIn":1,"tokensIn":4,"tokensOut":2}')],
    )
    assert data["status"] == "empty" and data["reasons"] == {"duplicate_key": 1}
