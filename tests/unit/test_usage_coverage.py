"""Coverage, privacy and keyboard checks for the offline usage report."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box import adapters
from ai_black_box.adapters import summarize
from ai_black_box.cli import main
from ai_black_box.usage_import import diagnostic, render

MARK = "PRIVATE_85"
ROW = {"id": MARK, "usage": {"prompt_tokens": 31, "completion_tokens": 11}}


@pytest.fixture
def folder():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


def write(folder, name, doc):
    path = folder / (MARK + name)
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf8")
    return path


def private(data):
    assert MARK not in json.dumps(data)
    for lang in ("en", "ru"):
        assert MARK not in diagnostic(data, lang) + render(data, lang)


@pytest.mark.parametrize(
    "source,doc",
    [
        ("openai", []),
        ("opencode", {"messages": []}),
        ("gemini-cli", {"messages": []}),
        ("otel", {"resourceSpans": []}),
        ("copilot-metrics", {"modelMetrics": {}}),
        (
            "cursor",
            "Input (w/o Cache Write),Input (w/ Cache Write),Cache Read,Output Tokens,Total Tokens\n",
        ),
    ],
)
def test_empty_window(folder, source, doc):
    data = summarize(source, [write(folder, ".json", doc)])
    assert data["empty_window"] and data["status"] == "ok"
    assert data["files"] == dict(submitted=1, read=1, contributing=0, empty=1)
    assert not data["reasons"] and all(x is None for x in data["totals"].values())
    assert "0 / 0" not in render(data, "en")
    private(data)


@pytest.mark.parametrize(
    "suffix,doc,reason",
    [
        (".json", "", "empty_input"),
        (".jsonl", "  \n\n", "empty_input"),
        (".json", {"unrecognized": MARK}, "unsupported_shape"),
        (".json", "{" + MARK, "invalid_json"),
        (".jsonl", "broken", "invalid_json"),
        (".json", None, "missing_file"),
    ],
)
def test_empty_errors(folder, suffix, doc, reason):
    path = folder / (MARK + suffix) if doc is None else write(folder, suffix, doc)
    data = summarize("openai", [path])
    assert not data["empty_window"] and data["status"] == "empty"
    assert data["reasons"] == {reason: 1}
    private(data)


@pytest.mark.parametrize("suffix", [".json", ".jsonl"])
def test_size(folder, monkeypatch, suffix):
    monkeypatch.setattr(adapters, "LIMIT", 128)
    path = write(folder, suffix, "x" * 129)
    data = summarize("openai", [path])
    assert data["reasons"] == {"size_limit": 1}
    private(data)


def test_mixed_coverage(folder):
    a = write(folder, "a.json", ROW)
    b = write(
        folder,
        "b.json",
        [
            ROW,
            dict(
                usage=dict(
                    prompt_tokens=1,
                    completion_tokens=2,
                    prompt_tokens_details=dict(cached_tokens=0),
                )
            ),
        ],
    )
    c = write(folder, "c.json", [])
    data = summarize("openai", [a, b, c, a, folder / "absent"])
    assert data["files"] == dict(submitted=5, read=3, contributing=2, empty=1)
    assert data["deduplication"] == dict(mode="some", identified=1)
    assert data["status"] == "partial" and data["available"]["uncached"] == 1
    assert data["coverage"]["duplicates"] == 1 and data["coverage"]["valid"] == 2
    assert "Uncached input 1/2" in diagnostic(data, "en")
    private(data)


def test_retraction_across_files(folder):
    docs = [
        ROW,
        dict(ROW, usage=dict(prompt_tokens=1, completion_tokens=9)),
        dict(ROW, id="other"),
    ]
    data = summarize(
        "openai", [write(folder, str(i) + ".json", doc) for i, doc in enumerate(docs)]
    )
    assert data["files"]["contributing"] == 1 and data["files"]["read"] == 3
    assert data["deduplication"] == dict(mode="all", identified=1)
    assert data["totals"]["output"] == 11
    private(data)


def test_spans_retract_file(folder):
    root = dict(
        traceId=MARK,
        spanId="a",
        attributes={"gen_ai.usage.input_tokens": 31, "gen_ai.usage.output_tokens": 11},
    )
    leaf = dict(root, spanId="b", parentSpanId="a")
    data = summarize(
        "otel", [write(folder, "1.json", root), write(folder, "2.json", leaf)]
    )
    assert data["unit"] == "span" and data["files"]["contributing"] == 1
    assert data["deduplication"]["identified"] == 1
    private(data)


def test_rejected_snapshot(folder):
    q = dict(context_window=dict(total_input_tokens=12, total_output_tokens=3))
    data = summarize(
        "qwen-status", [write(folder, "a.json", q), write(folder, "b.json", q)]
    )
    assert data["files"]["contributing"] == 0
    assert data["deduplication"]["mode"] == "snapshot" and data["unit"] == "snapshot"


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_cli_and_keyboard(folder, page, capsys, lang):
    src = folder / "in"
    src.mkdir()
    dest = folder / "out.html"
    path = write(src, ".json", [])
    cmd = [
        "import-usage",
        "--lang",
        lang,
        "--source",
        "openai",
        "--input",
        str(path),
        "--out",
        str(dest),
    ]
    assert main(cmd) == 0
    result = capsys.readouterr()
    assert json.loads(result.out)["empty_window"]
    assert ("пустая" if lang == "ru" else "empty") in result.err
    label = "совместимые API" if lang == "ru" else "compatible"
    assert label in result.err and label in dest.read_text("utf8")
    assert dest.exists() and main(cmd) == 5
    assert not capsys.readouterr().out
    dest.unlink()
    path.write_text("{" + MARK)
    assert main(cmd) == 4 and not dest.exists()
    result = capsys.readouterr()
    assert MARK not in result.err + result.out
    path.write_text(json.dumps([ROW, {}]))
    assert main(cmd) == 3
    result = capsys.readouterr()
    assert MARK not in result.out + result.err + dest.read_text("utf8")
    assert json.loads(result.out)["files"]["contributing"] == 1
    page.set_viewport_size(dict(width=360, height=740))
    page.goto(dest.as_uri())
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.hash") == "#metrics"
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == "metrics"
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == "top"
    page.keyboard.press("Tab")
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == "coverage"
    page.goto("about:blank")
