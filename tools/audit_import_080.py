"""Synthetic, offline audit of the 0.8.0 import contract. Never reads user logs."""

import argparse
import json
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil

from ai_black_box.adapters import SOURCES, summarize
from ai_black_box.usage_import import render

CANARY = "SYNTHETIC_PRIVATE"
# Independent reference: 19 ordinary + 5 written + 7 read, 11 output.
SPLIT = {"claude-code", "anthropic", "opencode", "cursor"}
INCLUSIVE = {
    "openai",
    "openrouter",
    "mistral",
    "deepseek",
    "gemini",
    "gemini-cli",
    "otel",
    "langchain",
}
FIELDS = (
    "input_reported",
    "output",
    "cache_read",
    "cache_write",
    "input_total",
    "uncached",
)
PI = dict(input=19, output=11, cacheRead=7, cacheWrite=5)
CHAT = dict(
    prompt_tokens=31,
    completion_tokens=11,
    total_tokens=42,
    prompt_tokens_details={"cached_tokens": 7},
)
A = dict(
    input_tokens=19,
    output_tokens=11,
    cache_read_input_tokens=7,
    cache_creation_input_tokens=5,
)
G = dict(promptTokenCount=31, candidatesTokenCount=11, cachedContentTokenCount=7)
C = dict(inputTokens=19, outputTokens=11, cacheReadTokens=7, cacheWriteTokens=5)
HEAD = "Date,Input (w/ Cache Write),Input (w/o Cache Write),Cache Read,Output Tokens,Total Tokens"
CSV = HEAD + "\n2026-01-01,5,19,7,11,42\n"
OTEL = {
    "gen_ai.usage.input_tokens": 31,
    "gen_ai.usage.output_tokens": 11,
    "gen_ai.usage.cache_read.input_tokens": 7,
    "gen_ai.usage.cache_creation.input_tokens": 5,
}


def samples():
    shared = {
        "say": "api_req_started",
        "text": json.dumps(
            dict(tokensIn=19, tokensOut=11, cacheReads=7, cacheWrites=5)
        ),
    }
    pi = dict(type="message", message=dict(role="assistant", usage=PI))
    return {
        "claude-code": dict(type="assistant", message=dict(id="x", usage=A)),
        "anthropic": dict(type="message", usage=A),
        "cursor": CSV,
        "opencode": {
            "messages": [
                {
                    "info": {
                        "role": "assistant",
                        "tokens": dict(
                            input=19, output=11, cache={"read": 7, "write": 5}
                        ),
                    }
                }
            ]
        },
        "pi": pi,
        "openclaw": pi,
        "cline": shared,
        "roo": shared,
        "kilo": shared,
        "copilot": dict(type="assistant.usage", data=C),
        "copilot-metrics": {"modelMetrics": {"a": {"usage": C}}},
        "gemini": {"usageMetadata": G},
        "gemini-cli": {
            "messages": [
                dict(
                    type="gemini", tokens=dict(input=31, output=11, cached=7, total=42)
                )
            ]
        },
        "langchain": {
            "usage_metadata": dict(
                input_tokens=31,
                output_tokens=11,
                input_token_details={"cache_read": 7, "cache_creation": 5},
            )
        },
        "litellm": dict(prompt_tokens=19, completion_tokens=11),
        "qwen-status": {
            "context_window": {"total_input_tokens": 19, "total_output_tokens": 11}
        },
        "openai": {
            "usage": dict(
                input_tokens=31,
                output_tokens=11,
                input_tokens_details={"cached_tokens": 7},
            )
        },
        "openrouter": {"usage": CHAT},
        "mistral": {"usage": CHAT},
        "deepseek": {
            "usage": dict(CHAT, prompt_cache_hit_tokens=7, prompt_cache_miss_tokens=24)
        },
        "bedrock": {
            "usage": dict(
                inputTokens=19,
                outputTokens=11,
                cacheReadInputTokens=7,
                cacheWriteInputTokens=5,
            )
        },
        "ollama": dict(done=True, prompt_eval_count=19, eval_count=11),
        "cohere": {"usage": {"tokens": {"input_tokens": 19, "output_tokens": 11}}},
        "otel": {"attributes": OTEL},
    }


def expected(source):
    if source in SPLIT:
        return (19, 11, 7, 5, 31, 24)
    if source in INCLUSIVE:
        return (31, 11, 7, 5 if source in ("otel", "langchain") else None, 31, 24)
    if source in ("ollama", "qwen-status", "litellm", "cohere"):
        return (19, 11, None, None, None, None)
    return (19, 11, 7, 5, None, None)


def write(folder, name, doc):
    path = folder / name
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf8")
    return path


def baseline(folder, exe):
    cases = samples()
    assert set(cases) == set(SOURCES)
    for i, (source, doc) in enumerate(cases.items()):
        doc = (
            doc.replace("2026-01-01", CANARY)
            if source == "cursor"
            else dict(doc, extra=CANARY + "</script>")
        )
        path = write(folder, CANARY + (".csv" if source == "cursor" else ".json"), doc)
        report = summarize(source, [path])
        assert report["status"] == "ok" and report["coverage"]["valid"] == 1, source
        assert tuple(report["totals"][k] for k in FIELDS) == expected(source), source
        assert CANARY not in json.dumps(report) + render(report, "ru") + render(
            report, "en"
        )
        if exe:
            out = folder.parent / f"{i}.html"
            proc = subprocess.run(
                [
                    exe,
                    "import-usage",
                    "--source",
                    source,
                    "--input",
                    path,
                    "--out",
                    out,
                    "--lang",
                    "en" if i % 2 else "ru",
                ],
                capture_output=True,
                timeout=60,
                check=True,
            )
            assert json.loads(proc.stdout) == report
            assert CANARY.encode() not in proc.stderr + out.read_bytes()
        path.unlink()
    return len(cases)


def probe(folder, exe):
    cases = samples()

    def check(
        tag,
        source,
        doc,
        expected_status="partial",
        field=None,
        goal=None,
        suffix=".json",
    ):
        path = write(folder, "case" + suffix, doc)
        data = summarize(source, [path])
        actual = data["status"]
        if exe:
            proc = subprocess.run(
                [exe, "import-usage", "--source", source, "--input", path],
                capture_output=True,
                timeout=60,
            )
            assert proc.returncode == {"ok": 0, "partial": 3, "empty": 4}[actual], tag
            assert json.loads(proc.stdout) == data, tag

        result = data["totals"].get(field)
        yield dict(
            case=tag,
            source=source,
            status=actual,
            valid=data["coverage"]["valid"],
            ignored=data["coverage"]["ignored"],
            metric=field,
            value=result,
            expected=goal if field else expected_status,
            met=result == goal if field else actual == expected_status,
        )

    yield from check(
        "pi-side-usage",
        "pi",
        [
            cases["pi"],
            dict(
                type="usage",
                kind="cache_warm",
                usage=dict(PI, input=0, output=0, cacheRead=101),
            ),
        ],
        field="cache_read",
        goal=108,
    )
    yield from check(
        "pi-compaction",
        "pi",
        [cases["pi"], dict(type="compaction", usage=PI)],
        field="output",
        goal=22,
    )
    yield from check(
        "openrouter-write",
        "openrouter",
        {
            "usage": dict(
                CHAT, prompt_tokens_details=dict(cached_tokens=7, cache_write_tokens=5)
            )
        },
        field="cache_write",
        goal=5,
    )
    yield from check(
        "deepseek-contradiction",
        "deepseek",
        {"usage": dict(CHAT, prompt_cache_hit_tokens=9, prompt_cache_miss_tokens=22)},
        "empty",
    )
    yield from check(
        "inconsistent-total", "openai", {"usage": dict(CHAT, total_tokens=420)}, "empty"
    )
    yield from check(
        "duplicate-key",
        "openai",
        '{"usage":{"prompt_tokens":31,"prompt_tokens":999,"completion_tokens":11}}',
        "empty",
    )
    yield from check(
        "bad-details",
        "openai",
        {"usage": dict(CHAT, prompt_tokens_details=False)},
        "empty",
    )
    yield from check(
        "missing-cache",
        "openai",
        {"usage": dict(prompt_tokens=31, completion_tokens=11)},
        field="uncached",
        goal=None,
    )
    yield from check(
        "explicit-zero",
        "openai",
        {"usage": dict(CHAT, prompt_tokens_details={"cached_tokens": 0})},
        field="uncached",
        goal=31,
    )
    yield from check(
        "stream-repeated-id",
        "openai",
        [dict(id="id1", usage=CHAT)] * 2,
        field="output",
        goal=11,
    )
    yield from check(
        "double-claude",
        "claude-code",
        [cases["claude-code"]] * 2,
        field="output",
        goal=11,
    )
    yield from check(
        "claude-without-id",
        "claude-code",
        [cases["claude-code"], dict(type="assistant", message=dict(usage=A))],
    )
    yield from check(
        "gemini-revision",
        "gemini-cli",
        {
            "messages": [
                dict(type="gemini", id="x", tokens=dict(input=31, output=v, cached=7))
                for v in (1, 11)
            ]
        },
        field="output",
        goal=11,
    )
    yield from check(
        "container-array", "opencode", [cases["opencode"]], field="output", goal=11
    )
    yield from check("qwen-mixed", "qwen-status", [cases["qwen-status"], {}], "empty")
    yield from check(
        "copilot-mixed",
        "copilot-metrics",
        {"modelMetrics": {"a": {"usage": C}, "b": {}}},
    )
    yield from check(
        "copilot-only-events",
        "copilot",
        [{"type": "session.start"}, {"type": "session.idle"}],
        "empty",
    )
    yield from check(
        "cursor-extra-cell", "cursor", CSV.replace(",42", ",42,99"), "empty"
    )
    yield from check("cursor-wrong-total", "cursor", CSV.replace(",42", ",77"), "empty")
    yield from check(
        "ollama-mid",
        "ollama",
        [dict(cases["ollama"], done=False), cases["ollama"]],
        field="output",
        goal=11,
    )
    yield from check(
        "otel-invalid-type",
        "otel",
        {
            "attributes": [
                {
                    "key": k,
                    "value": {"stringValue": str(v)}
                    if "cache_read" in k
                    else {"intValue": str(v)},
                }
                for k, v in OTEL.items()
            ]
        },
        "empty",
    )
    yield from check(
        "otel-repeated-key",
        "otel",
        {
            "attributes": [
                {"key": k, "value": {"intValue": str(v)}}
                for k, v in [*OTEL.items(), ("gen_ai.usage.input_tokens", 444)]
            ]
        },
        "empty",
    )
    yield from check(
        "otel-cache-range",
        "otel",
        {"attributes": {**OTEL, "gen_ai.usage.cache_creation.input_tokens": 99}},
        "empty",
    )
    yield from check(
        "nonfinite",
        "openai",
        '{"usage":{"prompt_tokens":NaN,"completion_tokens":1}}',
        "empty",
    )
    yield from check(
        "too-big-total",
        "litellm",
        [dict(prompt_tokens=2**63 - 1, completion_tokens=1)] * 2,
        "empty",
    )
    yield from check(
        "gap-jsonl",
        "openai",
        json.dumps(cases["openai"]) + "\n{bad\n" + json.dumps(cases["openai"]),
        suffix=".jsonl",
    )
    gemini = [dict(sessionId="S", projectHash="P")] + [
        dict(
            type="gemini",
            id="same",
            timestamp="2026-01-01T00:00:00Z",
            content="ok",
            tokens=dict(input=31, output=v, cached=7, total=31 + v),
        )
        for v in (1, 11)
    ]
    yield from check(
        "gemini-jsonl-revision",
        "gemini-cli",
        "\n".join(map(json.dumps, gemini)),
        field="output",
        goal=11,
        suffix=".jsonl",
    )
    yield from check(
        "pi-usage-only",
        "pi",
        dict(type="usage", kind="cache_warm", usage=PI),
        field="cache_read",
        goal=7,
    )
    yield from check(
        "qwen-multiple", "qwen-status", [cases["qwen-status"]] * 2, "empty"
    )
    yield from check(
        "chat-stream",
        "openai",
        [
            dict(object="chat.completion.chunk", usage=None),
            dict(object="chat.completion.chunk", usage=CHAT),
        ],
        "ok",
    )
    yield from check(
        "negative", "openai", dict(usage=dict(CHAT, completion_tokens=-1)), "empty"
    )
    yield from check(
        "missing-input", "openai", dict(usage={"completion_tokens": 11}), "empty"
    )
    yield from check(
        "gemini-candidates",
        "gemini",
        {"usageMetadata": dict(G, thoughtsTokenCount=16, totalTokenCount=58)},
        field="output",
        goal=11,
    )
    yield from check(
        "cohere-billed",
        "cohere",
        {
            "usage": {
                "tokens": dict(input_tokens=19, output_tokens=11),
                "billed_units": dict(input_tokens=1, output_tokens=2),
            }
        },
        field="input_reported",
        goal=19,
    )
    yield from check(
        "mixed-missing",
        "openai",
        [dict(usage=CHAT), dict(usage=dict(prompt_tokens=31, completion_tokens=11))],
        field="uncached",
        goal=None,
    )
    yield from check(
        "cache-overflow", "openai", dict(usage=dict(CHAT, prompt_tokens=6)), "empty"
    )

    yield from check(
        "partial-stream",
        "openai",
        "{}\n" + json.dumps(cases["openai"]),
        suffix=".jsonl",
    )
    yield from check(
        "partial-claude-conflict",
        "claude-code",
        [
            cases["claude-code"],
            dict(
                type="assistant", message=dict(id="x", usage=dict(A, output_tokens=22))
            ),
            dict(type="assistant", message=dict(id="other", usage=A)),
        ],
    )
    yield from check(
        "unknown-only",
        "gemini-cli",
        [{"type": "new-kind", "tokens": {"input": 9}}],
        "empty",
    )
    yield from check(
        "missing-write",
        "anthropic",
        {
            "usage": {
                "input_tokens": 19,
                "output_tokens": 11,
                "cache_read_input_tokens": 7,
            }
        },
        field="uncached",
        goal=None,
    )
    yield from check("invalid-csv-extra", "cursor", CSV + "bad,5,19,7,11,42,99\n")
    yield from check(
        "otel-no-cache",
        "otel",
        {
            "attributes": {
                "gen_ai.usage.input_tokens": 31,
                "gen_ai.usage.output_tokens": 11,
            }
        },
        field="uncached",
        goal=None,
    )
    yield from check(
        "qwen-two-jsonl",
        "qwen-status",
        (json.dumps(cases["qwen-status"]) + "\n") * 2,
        "empty",
        suffix=".jsonl",
    )
    yield from check(
        "copilot-metrics-list",
        "copilot-metrics",
        [cases["copilot-metrics"]] * 2,
        "empty",
    )
    yield from check(
        "bad-boolean", "litellm", dict(prompt_tokens=True, completion_tokens=9), "empty"
    )
    yield from check(
        "copilot-recorded-usage",
        "copilot",
        [{"type": "session.start"}, cases["copilot"]],
        field="output",
        goal=11,
    )
    yield from check(
        "blank-line",
        "openai",
        "\n" + json.dumps(cases["openai"]) + "\n",
        "ok",
        suffix=".ndjson",
    )
    yield from check(
        "duplicate-header", "cursor", CSV.replace("Date", "Total Tokens"), "empty"
    )


def check_destinations(exe, folder):
    """Validate exit codes and private output using only temporary files."""

    def check(cmd, code):
        proc = subprocess.run(
            [exe, "import-usage", *cmd], capture_output=True, timeout=30
        )
        assert proc.returncode == code
        assert CANARY.encode() not in proc.stdout + proc.stderr
        if code in (0, 3, 4):
            json.loads(proc.stdout)
        else:
            assert not proc.stdout

    file = write(folder, CANARY + "-case.json", dict(usage=CHAT, note=CANARY))
    original = file.read_bytes()
    params = ["--source", "openai", "--input", file]
    old = folder.parent / "old.html"
    old.write_bytes(b"old")
    check([*params, "--out", old], 5)
    assert old.read_bytes() == b"old"
    check([*params, "--out", folder / "new.html"], 5)
    assert not (folder / "new.html").exists()
    check([*params, "--input", file], 3)
    check(["--source", "openai", "--input", folder / (CANARY + "-missing")], 4)
    check(["--source", CANARY, "--input", file], 2)
    dest = folder.parent / "result.html"
    check([*params, "--out", dest], 0)
    assert CANARY.encode() not in dest.read_bytes() and file.read_bytes() == original
    return 6


def measure(exe, folder):
    """One process per run. This is a smoke measurement, not a performance SLA."""

    def run(source, path):
        start = time.perf_counter()
        with subprocess.Popen(
            [exe, "import-usage", "--source", source, "--input", path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ) as p:
            proc = psutil.Process(p.pid)
            peak = 0
            while p.poll() is None:
                try:
                    mem = proc.memory_info()
                    peak = max(peak, getattr(mem, "peak_wset", mem.rss))
                except psutil.Error:
                    break
                time.sleep(0.01)
            out, err = p.communicate(timeout=120)
        return dict(
            source=source,
            format=path.suffix,
            bytes=path.stat().st_size,
            code=p.returncode,
            accepted=json.loads(out)["coverage"]["valid"],
            seconds=round(time.perf_counter() - start, 2),
            peak_mib=round(peak / (2**20), 1),
        )

    for count in (100000, 500000):
        line = b'{"usage":{"prompt_tokens":31,"completion_tokens":11,"prompt_tokens_details":{"cached_tokens":7}}}'
        for suffix in ("jsonl", "json"):
            path = folder / ("data." + suffix)
            with path.open("wb") as f:
                if suffix == "json":
                    f.write(b"[")
                for i in range(count):
                    if i:
                        f.write(b"," if suffix == "json" else b"\n")
                    f.write(line)
                if suffix == "json":
                    f.write(b"]")
            yield run("openai", path)
    path = folder / "claude.jsonl"
    with path.open("wb") as f:
        for i in range(100000):
            f.write(
                b'{"type":"assistant","message":{"id":"%s","usage":{"input_tokens":7,"output_tokens":3}}}\n'
                % str(i).encode()
            )
    yield run("claude-code", path)
    path = write(folder, "long.csv", HEAD + "\n" + "1" * 140000 + ",5,19,7,11,42\n")
    yield run("cursor", path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--exe", type=Path, help="Cross-check all cases against a local executable"
    )
    parser.add_argument(
        "--scale",
        action="store_true",
        help="Measure the supplied executable on synthetic exports up to 500k rows",
    )
    args = parser.parse_args()
    if args.scale and not args.exe:
        parser.error("--scale requires --exe")
    with TemporaryDirectory() as base:
        folder = Path(base) / "data"
        folder.mkdir()
        n = baseline(folder, args.exe)
        results = list(probe(folder, args.exe))
        print(
            json.dumps(
                dict(
                    profiles=n,
                    cli_checks=check_destinations(args.exe, folder) if args.exe else 0,
                    checks=len(results),
                    differences=sum(not r["met"] for r in results),
                    cases=results,
                    scale=list(measure(args.exe, folder)) if args.scale else [],
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
