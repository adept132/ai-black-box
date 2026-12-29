"""Synthetic API accounting boundaries and v1 compatibility."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.adapters import summarize
from ai_black_box.usage_import import render

CHAT = dict(prompt_tokens=31, completion_tokens=11, total_tokens=42)
GEMINI = dict(promptTokenCount=31, candidatesTokenCount=11, cachedContentTokenCount=7)


def report(source, *rows):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "PRIVATE_83.json"
        path.write_text(json.dumps([dict(row, private="PRIVATE_83") for row in rows]))
        result = summarize(source, [path])
    assert result["schema"] == "external-usage-v1"
    assert (
        list(result["totals"])
        == list(result["available"])
        == [
            "input_reported",
            "output",
            "cache_read",
            "cache_write",
            "input_total",
            "uncached",
        ]
    )
    assert "PRIVATE_83" not in json.dumps(result)
    for lang in ("en", "ru"):
        page = render(result, lang)
        assert "PRIVATE_83" not in page and "(U)" in page
    return result


@pytest.mark.parametrize("source", ["openai", "openrouter", "deepseek", "mistral"])
def test_inclusive(source):
    u = dict(
        CHAT,
        prompt_tokens_details=dict(cached_tokens=7),
        completion_tokens_details=dict(reasoning_tokens=8),
    )
    if source == "deepseek":
        u.update(prompt_cache_hit_tokens=7, prompt_cache_miss_tokens=24)
    if source in ("openrouter", "openai"):
        u["prompt_tokens_details"]["cache_write_tokens"] = 5
    data = report(source, dict(usage=u))
    a = data["accounting"]
    assert a["cache_mode"] == "inclusive" and a["uncached_reason"] is None
    assert a["details"]["reasoning"]["total"] == 8
    assert data["totals"]["output"] == 11 and data["totals"]["uncached"] == 24
    assert data["totals"]["input_total"] == 31
    if source in ("openrouter", "openai"):
        assert data["totals"]["cache_write"] == 5
    if source == "deepseek":
        assert a["details"]["cache_miss"]["total"] == 24


def test_responses_zero_and_missing():
    u = dict(
        input_tokens=31,
        output_tokens=11,
        output_tokens_details=dict(reasoning_tokens=0),
    )
    zero = dict(u, input_tokens_details=dict(cached_tokens=0, cache_write_tokens=5))
    data = report("openai", dict(usage=zero))
    assert data["totals"]["uncached"] == 31 and data["totals"]["cache_write"] == 5
    data = report("openai", dict(usage=u), dict(usage=zero))
    assert data["status"] == "ok" and data["available"]["uncached"] == 1
    assert data["totals"]["uncached"] is None
    assert data["accounting"]["uncached_reason"] == "missing_cache_read"
    assert data["accounting"]["details"]["reasoning"] == dict(available=2, total=0)
    assert "omit cache reads" in render(data, "en")
    assert "чтение кеша" in render(data, "ru")


@pytest.mark.parametrize("write,expected", [(5, 24), (0, 19), (None, None)])
def test_separate(write, expected):
    u = dict(input_tokens=19, output_tokens=11, cache_read_input_tokens=7)
    if write is not None:
        u["cache_creation_input_tokens"] = write
    data = report("anthropic", dict(usage=u))
    assert data["totals"]["uncached"] == expected
    assert data["totals"]["input_total"] == (
        expected + 7 if expected is not None else None
    )
    assert data["accounting"]["cache_mode"] == "separate"
    assert data["accounting"]["uncached_reason"] == (
        "missing_cache_write" if write is None else None
    )


def test_gemini_thoughts_and_tools():
    u = dict(
        GEMINI, thoughtsTokenCount=16, toolUsePromptTokenCount=2, totalTokenCount=60
    )
    data = report("gemini", dict(usageMetadata=u))
    assert data["totals"]["output"] == 11 and data["totals"]["uncached"] == 24
    assert data["accounting"]["output_kind"] == "candidates"
    assert {k: v["total"] for k, v in data["accounting"]["details"].items()} == dict(
        thoughts=16, tool_prompt=2, reported_total=60
    )
    data = report("gemini", dict(usageMetadata=u), dict(usageMetadata=GEMINI))
    assert data["accounting"]["details"]["thoughts"] == dict(available=1, total=None)
    assert data["totals"]["output"] == 22


@pytest.mark.parametrize(
    "source,row",
    [
        (
            "bedrock",
            dict(
                usage=dict(
                    inputTokens=19,
                    outputTokens=11,
                    cacheReadInputTokens=7,
                    cacheWriteInputTokens=5,
                    totalTokens=42,
                )
            ),
        ),
        ("ollama", dict(done=True, prompt_eval_count=19, eval_count=11)),
        (
            "cohere",
            dict(
                usage=dict(
                    tokens=dict(input_tokens=19, output_tokens=11),
                    billed_units=dict(input_tokens=1, output_tokens=0),
                )
            ),
        ),
    ],
)
def test_unknown(source, row):
    data = report(source, row)
    assert data["totals"]["input_reported"] == 19 and data["totals"]["output"] == 11
    assert data["totals"]["uncached"] is None and data["totals"]["input_total"] is None
    a = data["accounting"]
    assert (
        a["cache_mode"] == "unknown" and a["uncached_reason"] == "unknown_cache_basis"
    )
    if source == "cohere":
        assert (
            a["details"]["billed_output"]["total"] == 0
            and a["details"]["billed_input"]["total"] == 1
        )
    if source == "bedrock":
        assert a["details"]["reported_total"]["total"] == 42


@pytest.mark.parametrize(
    "source,row",
    [
        (
            "gemini",
            dict(usageMetadata=dict(GEMINI, totalTokenCount=42, thoughtsTokenCount=16)),
        ),
        ("gemini", dict(usageMetadata=dict(GEMINI, thoughtsTokenCount=False))),
        (
            "cohere",
            dict(
                usage=dict(
                    tokens=dict(input_tokens=19, output_tokens=11), billed_units=[]
                )
            ),
        ),
        (
            "openai",
            dict(usage=dict(CHAT, completion_tokens_details=dict(reasoning_tokens=12))),
        ),
        (
            "deepseek",
            dict(
                usage=dict(CHAT, prompt_cache_hit_tokens=7, prompt_cache_miss_tokens=25)
            ),
        ),
        (
            "openrouter",
            dict(
                usage=dict(
                    CHAT,
                    prompt_tokens_details=dict(cached_tokens=29, cache_write_tokens=5),
                )
            ),
        ),
    ],
)
def test_invalid_details(source, row):
    data = report(source, row)
    assert (
        data["status"] == "empty"
        and data["accounting"]["uncached_reason"] == "no_records"
    )


@pytest.mark.parametrize("value", [2**53 - 1, 2**53, 2**53 + 1, 2**63 - 1])
def test_exact_values(value):
    data = report(
        "gemini",
        dict(
            usageMetadata=dict(
                promptTokenCount=value,
                candidatesTokenCount=0,
                cachedContentTokenCount=0,
                totalTokenCount=value,
            )
        ),
    )
    assert data["totals"]["uncached"] == value
    exact = data["accounting"]["large_integers"]
    if value >= 2**53:
        assert exact["uncached"] == exact["reported_total"] == str(value)
    else:
        assert exact == {}


def test_detail_overflow():
    row = dict(usageMetadata=dict(GEMINI, thoughtsTokenCount=2**62))
    data = report("gemini", row, row)
    assert data["status"] == "empty" and data["reasons"] == {"overflow": 1}
    assert data["accounting"]["large_integers"] == {}


def test_bedrock_impossible_total():
    data = report(
        "bedrock", dict(usage=dict(inputTokens=19, outputTokens=11, totalTokens=12))
    )
    assert data["reasons"] == {"total_mismatch": 1}


def test_conflicting_details_retract_all_metrics():
    def response(key, reasoning):
        return dict(
            id=key,
            usage=dict(
                CHAT, completion_tokens_details=dict(reasoning_tokens=reasoning)
            ),
        )

    data = report("openai", response("x", 1), response("x", 2), response("y", 3))
    assert data["status"] == "partial" and data["reasons"] == {"conflict": 1}
    assert data["accounting"]["details"]["reasoning"] == dict(available=1, total=3)
    assert data["totals"]["output"] == 11


def test_separate_missing_read_still_knows_uncached():
    data = report(
        "anthropic",
        dict(
            usage=dict(input_tokens=19, output_tokens=11, cache_creation_input_tokens=5)
        ),
    )
    assert data["totals"]["input_total"] is None
    assert (
        data["totals"]["uncached"] == 24
        and data["accounting"]["uncached_reason"] is None
    )
