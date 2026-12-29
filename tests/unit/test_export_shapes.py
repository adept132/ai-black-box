"""Labelled synthetic compatibility cases. No exports from user applications."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.adapters import summarize
from ai_black_box.cli import main
from ai_black_box.export_shapes import FORMS, HINTS
from ai_black_box.usage_import import render

MARK = "PRIVATE_84"
RAW = {"prompt_tokens": 31, "completion_tokens": 11, "total_tokens": 42}
LC = {"input_tokens": 31, "output_tokens": 11, "total_tokens": 42}
COP = {"inputTokens": 31, "outputTokens": 11}
OT = {"gen_ai.usage.input_tokens": 31, "gen_ai.usage.output_tokens": 11}
CSV = "Date,Input (w/ Cache Write),Input (w/o Cache Write),Cache Read,Output Tokens,Total Tokens,Request ID\n"


def check(source, *docs):
    with TemporaryDirectory() as tmp:
        files = []
        for i, doc in enumerate(docs):
            p = Path(tmp) / f"{MARK}{i}.json"
            p.write_text(
                doc if isinstance(doc, str) else json.dumps(doc), encoding="utf8"
            )
            files.append(p)
        data = summarize(source, files)
    assert MARK not in json.dumps(data)
    for lang in ("ru", "en"):
        assert MARK not in render(data, lang)
    return data


@pytest.mark.parametrize("source", FORMS)
def test_help_for_wrong_shape(source):
    data = check(source, {"unknown": MARK})
    assert data["status"] == "empty" and data["format_hint"] == FORMS[source]
    assert HINTS[source][0] in render(data, "en")


@pytest.mark.parametrize("source", ["cline", "roo", "kilo"])
def test_legacy(source):
    item = dict(
        say="api_req_started",
        requestId=MARK,
        text=json.dumps(dict(tokensIn=31, tokensOut=11)),
    )
    start = dict(item, partial=True, text="unfinished")
    data = check(source, [start, item, item, dict(item, requestId="other")])
    assert data["status"] == "ok" and data["totals"]["output"] == 22
    assert data["coverage"]["duplicates"] == 1
    data = check(source, [item, dict(start, requestId="missing")])
    assert data["status"] == "partial" and data["totals"]["output"] == 11
    assert check(source, [dict(item, text="{}")])["status"] == "empty"


def test_kilo_cli_and_boundaries():
    message = dict(
        info=dict(
            id="x",
            role="assistant",
            tokens=dict(input=19, output=11, cache=dict(read=7, write=5)),
        )
    )
    export = dict(info=dict(id=MARK), messages=[message, message])
    data = check("kilo", [export, dict(export, info=dict(id="other"))])
    assert data["status"] == "ok" and data["totals"]["output"] == 22
    assert data["totals"]["cache_write"] == 10 and data["totals"]["uncached"] is None
    assert check("kilo", dict(messages=[message]))["status"] == "empty"
    assert (
        check(
            "kilo",
            dict(
                info=dict(id="s"),
                messages=[dict(info=dict(message["info"], sessionID="bad"))],
            ),
        )["status"]
        == "empty"
    )


def test_cursor_columns():
    row = "now,5,19,7,11,42,PRIVATE_84\n"
    assert check("cursor", CSV + row * 2)["totals"]["output"] == 11
    assert (
        check("cursor", CSV + row + row.replace(MARK, "new"))["totals"]["output"] == 22
    )
    assert check("cursor", CSV.replace("Cache Read", "Other") + row)["reasons"] == {
        "csv_header": 1
    }


def test_copilot_paths():
    snapshot = dict(modelMetrics={MARK: dict(usage=COP)})
    shutdown = dict(type="session.shutdown", data=snapshot)
    event = dict(type="assistant.usage", data=COP, id=MARK)
    for doc in (snapshot, shutdown):
        assert check("copilot-metrics", doc)["totals"]["output"] == 11
        assert check("copilot", doc)["status"] == "empty"
    assert check("copilot", [event, shutdown])["totals"]["output"] == 11
    assert check("copilot-metrics", [shutdown, shutdown])["status"] == "empty"
    assert check("copilot-metrics", shutdown, snapshot)["status"] == "empty"


def test_snapshot_only():
    q = dict(context_window=dict(total_input_tokens=31, total_output_tokens=11))
    assert check("qwen-status", q)["totals"]["output"] == 11
    assert check("qwen-status", [q, q])["status"] == "empty"
    assert check("qwen-status", q, q)["status"] == "empty"


def test_litellm_final_and_mirrors():
    flat = dict(RAW, request_id=MARK)
    logged = dict(standard_logging_object=flat)
    nested = dict(request_id=MARK, response=dict(usage=RAW))
    data = check("litellm", [flat, logged, nested, dict(flat, request_id="new")])
    assert data["coverage"]["duplicates"] == 2 and data["totals"]["output"] == 22
    assert (
        check("litellm", dict(flat, response=dict(usage=RAW)))["totals"]["output"] == 11
    )
    bad = dict(flat, response=dict(usage=dict(prompt_tokens=1, completion_tokens=2)))
    assert check("litellm", bad)["reasons"] == {"total_mismatch": 1}
    assert check("litellm", dict(flat, status="failure"))["status"] == "empty"


@pytest.mark.parametrize("source", ["litellm", "langchain"])
def test_chunks_and_final(source):
    if source == "litellm":
        chunk = {"object": "chat.completion.chunk", "id": MARK, "usage": None}
        final = dict(id=MARK, usage=RAW)
    else:
        chunk = dict(type="AIMessageChunk", id=MARK, usage_metadata=LC)
        final = dict(type="ai", data=dict(id=MARK, usage_metadata=LC))
    assert check(source, chunk)["status"] == "empty"
    data = check(source, [chunk, final, final])
    assert data["status"] == "ok" and data["totals"]["output"] == 11
    assert check(source, [dict(chunk, id="other"), final])["status"] == "partial"


def span(sid, parent="", trace=MARK, attrs=OT):
    return dict(traceId=trace, spanId=sid, parentSpanId=parent, attributes=attrs)


@pytest.mark.parametrize("version", ["scopeSpans", "instrumentationLibrarySpans"])
def test_otlp_containers(version):
    attrs = [dict(key=k, value=dict(intValue=str(v))) for k, v in OT.items()]
    leaf = span("x", attrs=attrs)
    doc = dict(
        resourceSpans=[{version: [dict(spans=[leaf, leaf, span("x", trace="other")])]}]
    )
    data = check("otel", doc)
    assert data["status"] == "ok" and data["totals"]["output"] == 22
    assert data["coverage"]["duplicates"] == 1


def test_otlp_nested_across_files():
    leaf = span("child", "middle")
    data = check(
        "otel",
        [leaf, span("other", "root")],
        [span("root"), span("middle", "root", attrs={})],
    )
    assert data["status"] == "partial" and data["reasons"] == {"overlapping_span": 1}
    assert data["totals"]["output"] == 22
    assert check("otel", [span("a", "b"), span("b", "a")])["status"] == "empty"
    assert check("otel", [span("a"), span("a", "b")])["status"] == "empty"
    assert (
        check(
            "otel", [span("a"), span("a", attrs={**OT, "gen_ai.usage.input_tokens": 8})]
        )["status"]
        == "empty"
    )


def test_cli_suggests_profile(capsys):
    with TemporaryDirectory() as tmp:
        f = Path(tmp) / (MARK + ".json")
        f.write_text(json.dumps(dict(modelMetrics={MARK: dict(usage=COP)})))
        for lang in ("ru", "en"):
            assert (
                main(
                    [
                        "import-usage",
                        "--source",
                        "copilot",
                        "--input",
                        str(f),
                        "--lang",
                        lang,
                    ]
                )
                == 4
            )
            streams = capsys.readouterr()
            assert "--source copilot-metrics" in streams.err
            assert MARK not in streams.err + streams.out
            assert json.loads(streams.out)["status"] == "empty"


def test_otlp_ambiguous_parent_is_order_independent():
    rows = [
        span("left"),
        span("right"),
        span("child", "left"),
        span("child", "right"),
        span("ok"),
    ]
    for sequence in (rows, rows[::-1]):
        data = check("otel", sequence)
        assert data["status"] == "partial" and data["totals"]["output"] == 11


def test_otlp_legacy_counters_and_mixed_envelope():
    old = {"gen_ai.usage.prompt_tokens": 31, "gen_ai.usage.completion_tokens": 11}
    for row in [old, dict(OT, **old), dict(resourceSpans=[], attributes=OT)]:
        assert check("otel", row)["reasons"] == {"unsupported_shape": 1}


def test_ambiguous_legacy_and_cli():
    row = dict(
        say="api_req_started",
        text=json.dumps({"tokensIn": 99, "tokensOut": 99}),
        info=dict(id="x", role="assistant", tokens=dict(input=31, output=11)),
    )
    assert check("kilo", dict(info=dict(id="s"), messages=[row]))["status"] == "empty"


def test_litellm_conflicting_repeat():
    data = check(
        "litellm",
        [
            dict(RAW, request_id=MARK),
            dict(request_id=MARK, prompt_tokens=2, completion_tokens=3),
            dict(RAW, request_id="new"),
        ],
    )
    assert data["reasons"] == {"conflict": 1} and data["totals"]["output"] == 11
