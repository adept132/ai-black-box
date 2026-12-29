"""Synthetic export profiles, with canaries for input, request and response text."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.adapters import SOURCES, summarize
from ai_black_box.cli import main
from ai_black_box.usage_import import render

SECRET = "PRIVATE_</script>"
ANTHROPIC = {
    "input_tokens": 7,
    "output_tokens": 4,
    "cache_read_input_tokens": 3,
    "cache_creation_input_tokens": 2,
}
CHAT = {
    "prompt_tokens": 12,
    "completion_tokens": 4,
    "prompt_tokens_details": {"cached_tokens": 3},
}
CLIENT = {"tokensIn": 7, "tokensOut": 4, "cacheReads": 3, "cacheWrites": 2}
CAMEL = {"inputTokens": 12, "outputTokens": 4}
OTEL = {
    "gen_ai.usage.input_tokens": 12,
    "gen_ai.usage.output_tokens": 4,
    "gen_ai.usage.cache_read.input_tokens": 3,
}


def fixture(source):
    return {
        "claude-code": {
            "type": "assistant",
            "message": {"id": SECRET, "usage": ANTHROPIC},
        },
        "gemini-cli": {
            "messages": [
                {"type": "user", "content": SECRET},
                {"type": "gemini", "tokens": {"input": 12, "output": 4, "cached": 3}},
            ]
        },
        "opencode": {
            "messages": [
                {
                    "info": {
                        "role": "assistant",
                        "tokens": {
                            "input": 7,
                            "output": 4,
                            "cache": {"read": 3, "write": 2},
                        },
                    }
                }
            ]
        },
        "copilot": {"type": "assistant.usage", "data": CAMEL},
        "copilot-metrics": {"modelMetrics": {SECRET: {"usage": CAMEL}}},
        "pi": {
            "type": "message",
            "message": {
                "role": "assistant",
                "usage": {"input": 7, "output": 4, "cacheRead": 3, "cacheWrite": 2},
            },
        },
        "openclaw": {
            "type": "message",
            "message": {
                "role": "assistant",
                "usage": {"input": 7, "output": 4, "cacheRead": 3, "cacheWrite": 2},
            },
        },
        "langchain": {
            "usage_metadata": {
                "input_tokens": 12,
                "output_tokens": 4,
                "input_token_details": {"cache_read": 3},
            }
        },
        "litellm": CHAT,
        "qwen-status": {
            "context_window": {"total_input_tokens": 12, "total_output_tokens": 4}
        },
        "kilo": {"say": "api_req_started", "text": json.dumps(CLIENT)},
        "cline": {"say": "api_req_started", "text": json.dumps(CLIENT)},
        "roo": {"say": "api_req_started", "text": json.dumps(CLIENT)},
        "cursor": "Date,Input (w/ Cache Write),Input (w/o Cache Write),Cache Read,Output Tokens,Total Tokens,User\n2026-01-01,2,7,3,4,16,PRIVATE_\n",
        "openai": {
            "usage": {
                "input_tokens": 12,
                "output_tokens": 4,
                "input_tokens_details": {"cached_tokens": 3},
            }
        },
        "openrouter": {"usage": CHAT},
        "deepseek": {
            "usage": dict(CHAT, prompt_cache_hit_tokens=3, prompt_cache_miss_tokens=9)
        },
        "mistral": {"usage": CHAT},
        "anthropic": {"usage": ANTHROPIC},
        "gemini": {
            "usageMetadata": {
                "promptTokenCount": 12,
                "candidatesTokenCount": 4,
                "cachedContentTokenCount": 3,
            }
        },
        "bedrock": {"usage": dict(CAMEL, cacheReadInputTokens=3)},
        "ollama": {"done": True, "prompt_eval_count": 12, "eval_count": 4},
        "cohere": {"usage": {"tokens": {"input_tokens": 12, "output_tokens": 4}}},
        "otel": {"attributes": OTEL},
    }[source]


@pytest.fixture
def folder():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


@pytest.mark.parametrize("source", SOURCES)
def test_profiles(folder, source):
    example = fixture(source)
    path = folder / "PRIVATE_.json"
    path.write_text(
        example if source == "cursor" else json.dumps(dict(example, canary=SECRET)),
        encoding="utf8",
    )
    data = summarize(source, [path])
    assert data["status"] == "ok" and data["coverage"]["valid"] == 1
    t = data["totals"]
    assert t["output"] == 4
    if source in (
        "pi",
        "openclaw",
        "litellm",
        "qwen-status",
        "kilo",
        "cline",
        "roo",
        "copilot",
        "copilot-metrics",
        "bedrock",
        "ollama",
        "cohere",
    ):
        assert t["uncached"] is None
    else:
        assert t["uncached"] == 9 and t["input_total"] == 12
    assert "PRIVATE_" not in json.dumps(data) + render(data, "ru") + render(data, "en")


def test_mixed(folder):
    path = folder / "batch.jsonl"
    path.write_text(
        "\n".join(
            json.dumps({"usage": u})
            for u in [
                CHAT,
                dict(CHAT, prompt_tokens=-1),
                dict(CHAT, completion_tokens=True),
                dict(CHAT, prompt_tokens=1),
                dict(prompt_tokens=10, completion_tokens=4),
            ]
        )
        + "\nsecret\n"
    )
    data = summarize("openai", [path])
    assert data["status"] == "partial" and data["coverage"]["invalid"] == 4
    assert data["totals"]["input_total"] == 22
    assert data["totals"]["uncached"] is None and data["available"]["uncached"] == 1


def test_duplicates(folder):
    path = folder / "assistant.jsonl"
    item = fixture("claude-code")
    path.write_text((json.dumps(item) + "\n") * 2)
    data = summarize("claude-code", [path])
    assert data["coverage"]["duplicates"] == 1 and data["totals"]["output"] == 4
    item["message"]["usage"] = dict(ANTHROPIC, output_tokens=15)
    with path.open("a") as f:
        f.write(json.dumps(item))
    data = summarize("claude-code", [path])
    assert (
        data["coverage"]["conflicts"] == 1
        and data["status"] == "empty"
        and data["totals"]["output"] is None
    )


def test_otlp(folder):
    path = folder / "spans.json"
    attrs = [dict(key=k, value=dict(intValue=str(v))) for k, v in OTEL.items()]
    path.write_text(
        json.dumps(
            dict(
                resourceSpans=[dict(scopeSpans=[dict(spans=[dict(attributes=attrs)])])]
            )
        )
    )
    assert summarize("otel", [path])["totals"]["uncached"] == 9


def test_cli(folder, capsys, page):
    src = folder / "input"
    src.mkdir()
    file = src / "PRIVATE_.json"
    cmd = ["import-usage", "--source", "openai", "--input", str(file), "--lang", "en"]
    assert main(cmd) == 4
    assert "PRIVATE_" not in capsys.readouterr().out
    file.write_text(json.dumps(fixture("openai")))
    dest = folder / "usage.html"
    assert main([*cmd, "--out", str(src / "out.html")]) == 5
    assert main([*cmd, "--out", str(dest)]) == 0
    assert json.loads(capsys.readouterr().out)["totals"]["uncached"] == 9
    page.set_viewport_size(dict(width=360, height=760))
    page.goto(dest.as_uri())
    assert "Unavailable" in page.inner_text("table")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.goto("about:blank")
    assert main([*cmd, "--out", str(dest)]) == 5
    assert main([*cmd, "--input", str(file)]) == 3


@pytest.mark.parametrize("source", ["copilot-metrics", "qwen-status"])
def test_no_cumulative_double_count(folder, source):
    paths = [folder / "a.json", folder / "b.json"]
    for path in paths:
        path.write_text(json.dumps(fixture(source)))
    assert summarize(source, paths)["status"] == "empty"
    log = folder / "snapshots.jsonl"
    log.write_text((json.dumps(fixture(source)) + "\n") * 2)
    assert summarize(source, [log])["status"] == "empty"
