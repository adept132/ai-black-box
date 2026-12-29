"""Explicit readers for local usage exports. Only numeric fields cross the adapter boundary."""

import csv
import io
import json
from collections import Counter
from dataclasses import dataclass

from .scanner import LIMIT, linked

SOURCES = {
    "claude-code": "Claude Code",
    "gemini-cli": "Gemini CLI",
    "opencode": "OpenCode",
    "copilot": "GitHub Copilot SDK",
    "copilot-metrics": "GitHub Copilot metrics",
    "pi": "Pi",
    "openclaw": "OpenClaw",
    "kilo": "Kilo Code (legacy)",
    "langchain": "LangChain",
    "litellm": "LiteLLM",
    "qwen-status": "Qwen Code status snapshot",
    "cline": "Cline",
    "roo": "Roo Code",
    "cursor": "Cursor CSV",
    "openai": "OpenAI / Azure OpenAI / compatible",
    "openrouter": "OpenRouter",
    "deepseek": "DeepSeek",
    "mistral": "Mistral",
    "anthropic": "Anthropic Messages",
    "gemini": "Gemini API / Vertex AI",
    "bedrock": "Amazon Bedrock Converse",
    "ollama": "Ollama",
    "cohere": "Cohere",
    "otel": "OpenTelemetry GenAI",
}
MAX = 2**63 - 1


class Invalid(ValueError):
    """Only fixed reason codes may cross the import boundary."""


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise Invalid("duplicate_key")
    return result


def reject_constant(_):
    raise Invalid("invalid_json")


DECODER = json.JSONDecoder(object_pairs_hook=unique, parse_constant=reject_constant)


def decode(raw):
    try:
        if isinstance(raw, bytes):
            raw = raw.removeprefix(b"\xef\xbb\xbf").decode()
        if not isinstance(raw, str):
            raise Invalid("invalid_json")
        return DECODER.decode(raw)
    except Invalid:
        raise
    except (ValueError, RecursionError) as exc:
        raise Invalid("invalid_json") from exc


def details_map(u, name):
    value = u.get(name)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise Invalid("details_type")
    return value


def obj(v):
    if not isinstance(v, dict):
        raise ValueError
    return v


def num(v):
    if type(v) is not int or not 0 <= v <= MAX:
        raise ValueError
    return v


@dataclass(frozen=True)
class Usage:
    input_reported: int
    output: int
    cache_read: int | None = None
    cache_write: int | None = None
    input_total: int | None = None
    uncached: int | None = None


def usage(inp, out, read=None, write=None, *, mode="native"):
    i, o = num(inp), num(out)
    r = num(read) if read is not None else None
    w = num(write) if write is not None else None
    total = u = None
    if mode == "inclusive":
        total = i
        if (r or 0) + (w or 0) > i:
            raise Invalid("cache_range")
        if r is not None:
            u = num(i - r)
    if mode == "separate" and w is not None:
        u = num(i + w)
        if r is not None:
            total = num(u + r)
    return Usage(i, o, r, w, total, u)


def parse(source, row):
    """Return None for non-usage events, raise for a malformed candidate."""
    obj(row)
    kind = row.get("type")
    if source in ("claude-code", "anthropic"):
        if source == "claude-code":
            if kind != "assistant":
                return None
            row = obj(row["message"])
        u = obj(row["usage"])
        return usage(
            u["input_tokens"],
            u["output_tokens"],
            u.get("cache_read_input_tokens"),
            u.get("cache_creation_input_tokens"),
            mode="separate",
        )
    if source == "gemini-cli":
        if kind != "gemini":
            return None
        u = obj(row["tokens"])
        return usage(u["input"], u["output"], u.get("cached"), mode="inclusive")
    if source == "opencode":
        info = obj(row.get("info", row))
        if info.get("role") != "assistant":
            return None
        u = obj(info["tokens"])
        c = obj(u.get("cache", {}))
        return usage(
            u["input"], u["output"], c.get("read"), c.get("write"), mode="separate"
        )
    if source == "copilot":
        if kind != "assistant.usage":
            return None
        u = obj(row["data"])
        return usage(
            u["inputTokens"],
            u["outputTokens"],
            u.get("cacheReadTokens"),
            u.get("cacheWriteTokens"),
        )
    if source in ("pi", "openclaw"):
        if source == "pi" and (
            kind == "usage"
            or (kind in ("compaction", "branch_summary") and "usage" in row)
        ):
            u = obj(row["usage"])
            return usage(
                u["input"], u["output"], u.get("cacheRead"), u.get("cacheWrite")
            )
        if kind != "message":
            return None
        message = obj(row["message"])
        if message.get("role") != "assistant":
            return None
        u = obj(message["usage"])
        return usage(u["input"], u["output"], u.get("cacheRead"), u.get("cacheWrite"))
    if source == "langchain":
        u = obj(row["usage_metadata"])
        details = details_map(u, "input_token_details")
        return usage(
            u["input_tokens"],
            u["output_tokens"],
            details.get("cache_read"),
            details.get("cache_creation"),
            mode="inclusive",
        )
    if source == "litellm":
        return usage(row["prompt_tokens"], row["completion_tokens"])
    if source == "qwen-status":
        u = obj(row["context_window"])
        return usage(u["total_input_tokens"], u["total_output_tokens"])
    if source in ("cline", "roo", "kilo"):
        if row.get("say") != "api_req_started":
            return None
        u = obj(decode(row["text"]))
        return usage(
            u["tokensIn"], u["tokensOut"], u.get("cacheReads"), u.get("cacheWrites")
        )
    if source == "cursor":
        if None in row or None in row.values():
            raise Invalid("csv_width")

        def cell(name):
            value = row[name].strip()
            if not value.isascii() or not value.isdecimal():
                raise ValueError
            return num(int(value))

        u = usage(
            cell("Input (w/o Cache Write)"),
            cell("Output Tokens"),
            cell("Cache Read"),
            cell("Input (w/ Cache Write)"),
            mode="separate",
        )
        if u.input_total + u.output != cell("Total Tokens"):
            raise Invalid("total_mismatch")
        return u
    if source == "gemini":
        u = obj(row["usageMetadata"])
        return usage(
            u["promptTokenCount"],
            u["candidatesTokenCount"],
            u.get("cachedContentTokenCount"),
            mode="inclusive",
        )
    if source == "ollama":
        if row.get("done") is False:
            return None
        return usage(row["prompt_eval_count"], row["eval_count"])
    if source == "otel":
        attrs = row.get("attributes", row)
        if isinstance(attrs, list):
            u = {}
            for attr in attrs:
                k = obj(attr)["key"]
                if not isinstance(k, str):
                    raise Invalid("otel_type")
                if k.startswith("gen_ai.usage.") and "tokens" in k:
                    if k in u:
                        raise Invalid("duplicate_key")
                    value = attr.get("value")
                    if not isinstance(value, dict) or value.keys() != {"intValue"}:
                        raise Invalid("otel_type")
                    v = value["intValue"]
                    if isinstance(v, str) and v.isascii() and v.isdecimal():
                        v = int(v)
                    if type(v) is not int:
                        raise Invalid("otel_type")
                    u[k] = v
        else:
            u = obj(attrs)
        if not any(k.startswith("gen_ai.usage.") for k in u):
            return None
        return usage(
            u["gen_ai.usage.input_tokens"],
            u["gen_ai.usage.output_tokens"],
            u.get("gen_ai.usage.cache_read.input_tokens"),
            u.get("gen_ai.usage.cache_creation.input_tokens"),
            mode="inclusive",
        )
    if (
        source == "openai"
        and row.get("object") == "chat.completion.chunk"
        and row.get("usage") is None
    ):
        return None
    u = obj(row["usage"])
    if source == "bedrock":
        return usage(
            u["inputTokens"],
            u["outputTokens"],
            u.get("cacheReadInputTokens"),
            u.get("cacheWriteInputTokens"),
        )
    if source == "copilot-metrics":
        return usage(
            u["inputTokens"],
            u["outputTokens"],
            u.get("cacheReadTokens"),
            u.get("cacheWriteTokens"),
        )
    if source == "cohere":
        t = obj(u["tokens"])
        return usage(t["input_tokens"], t["output_tokens"])
    if source == "openai" and "input_tokens" in u:
        if "prompt_tokens" in u or "completion_tokens" in u:
            raise Invalid("invalid_record")
        result = usage(
            u["input_tokens"],
            u["output_tokens"],
            details_map(u, "input_tokens_details").get("cached_tokens"),
            mode="inclusive",
        )
        if (
            "total_tokens" in u
            and num(u["total_tokens"]) != result.input_reported + result.output
        ):
            raise Invalid("total_mismatch")
        return result
    if source not in ("openai", "mistral", "deepseek", "openrouter"):
        raise ValueError
    details = details_map(u, "prompt_tokens_details")
    r = details.get("cached_tokens")
    if source == "deepseek" and "prompt_cache_hit_tokens" in u:
        hit = num(u["prompt_cache_hit_tokens"])
        if r is not None and num(r) != hit:
            raise Invalid("cache_mismatch")
        r = hit
    result = usage(
        u["prompt_tokens"],
        u["completion_tokens"],
        r,
        details.get("cache_write_tokens") if source == "openrouter" else None,
        mode="inclusive",
    )
    if (
        source == "deepseek"
        and "prompt_cache_miss_tokens" in u
        and num(u["prompt_cache_miss_tokens"]) != result.uncached
    ):
        raise Invalid("cache_mismatch")
    if (
        "total_tokens" in u
        and num(u["total_tokens"]) != result.input_reported + result.output
    ):
        raise Invalid("total_mismatch")
    return result


def records(source, document):
    if source == "copilot-metrics":
        yield from obj(obj(document)["modelMetrics"]).values()
    elif source in ("opencode", "gemini-cli"):
        for envelope in document if isinstance(document, list) else [document]:
            if isinstance(envelope, dict) and "messages" in envelope:
                if not isinstance(envelope["messages"], list):
                    yield Invalid("invalid_record")
                else:
                    yield from envelope["messages"]
            else:
                yield envelope
    elif isinstance(document, list):
        if source == "qwen-status" and len(document) != 1:
            raise Invalid("snapshot_count")
        yield from document
    elif source == "otel" and "resourceSpans" in obj(document):
        for resource in document["resourceSpans"]:
            for scope in obj(resource)["scopeSpans"]:
                yield from obj(scope)["spans"]
    else:
        yield document


def read_file(source, path):
    if linked(path) or not path.is_file():
        raise ValueError
    with path.open("rb") as f:
        if source not in (
            "cursor",
            "copilot-metrics",
            "qwen-status",
        ) and path.suffix.lower() in (".jsonl", ".ndjson"):
            while line := f.readline(LIMIT + 1):
                if len(line) > LIMIT:
                    while line and not line.endswith(b"\n"):
                        line = f.readline(LIMIT + 1)
                    yield Invalid("size_limit")
                elif line.strip():
                    try:
                        yield from records(source, decode(line))
                    except Invalid as exc:
                        yield exc
                    except (KeyError, TypeError, ValueError):
                        yield Invalid("invalid_record")
        else:
            raw = f.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise Invalid("size_limit")
            if source == "cursor":
                reader = csv.DictReader(
                    io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
                )
                if not reader.fieldnames or len(set(reader.fieldnames)) != len(
                    reader.fieldnames
                ):
                    raise Invalid("csv_header")
                yield from reader
            else:
                yield from records(source, decode(raw))


def summarize(source, paths):
    if source not in SOURCES:
        raise ValueError
    counters = Counter(
        valid=0, invalid=0, ignored=0, duplicates=0, conflicts=0, unreadable=0
    )
    totals = Counter()
    coverage = Counter()
    seen = {}
    files = set()

    def add(item, sign):
        counters["valid"] += sign
        for key, value in vars(item).items():
            if value is not None:
                totals[key] += sign * value
                coverage[key] += sign

    reasons = Counter()

    def discard(code):
        reasons[code] += 1
        counters["invalid"] += counters["valid"]
        counters["valid"] = 0
        coverage.clear()

    for path in paths:
        if source == "gemini-cli":
            seen.clear()
            checkpoint = totals.copy(), coverage.copy(), counters["valid"]
        pending = set()
        try:
            stat = path.stat()
            identity = stat.st_dev, stat.st_ino
            if identity in files:
                raise Invalid("duplicate_file")
            files.add(identity)
            recognized = False
            for row in read_file(source, path):
                key = None
                try:
                    if isinstance(row, Invalid):
                        raise row
                    obj(row)
                    if source == "gemini-cli" and (
                        "$patch" in row
                        or "$rewindTo" in row
                        or (
                            isinstance(row.get("$set"), dict)
                            and "messages" in row["$set"]
                        )
                    ):
                        # Until replay is supported, no contribution from this file is reliable.
                        totals, coverage, counters["valid"] = checkpoint
                        reasons["history_edit"] += 1
                        counters["unreadable"] += 1
                        recognized = True
                        break
                    if source == "claude-code" and row.get("type") == "assistant":
                        mid = obj(row["message"]).get("id")
                        if not isinstance(mid, str) or not mid.strip():
                            raise Invalid("invalid_id")
                        key = mid
                    elif source == "openai" or (
                        source == "gemini-cli" and row.get("type") == "gemini"
                    ):
                        mid = row.get("id")
                        if "id" in row:
                            if not isinstance(mid, str) or not mid.strip():
                                raise Invalid("invalid_id")
                            key = mid
                        if (
                            source == "openai"
                            and row.get("object") == "chat.completion.chunk"
                        ):
                            if row.get("usage") is None:
                                pending.add(key)
                            else:
                                pending.discard(key)
                    item = parse(source, row)
                    if item is None:
                        counters["ignored"] += 1
                        continue
                    recognized = True
                    if key is not None:
                        if key in seen:
                            old = seen[key]
                            if old is None or old == item:
                                counters["duplicates"] += 1
                                continue
                            add(old, -1)
                            if source != "gemini-cli":
                                seen[key] = None
                                counters["conflicts"] += 1
                                reasons["conflict"] += 1
                                continue
                            # Gemini CLI appends complete revisions to the same file.
                            counters["duplicates"] += 1
                        seen[key] = item
                    add(item, 1)
                except (KeyError, TypeError, ValueError, AttributeError) as exc:
                    if key is not None:
                        if seen.get(key) is not None:
                            add(seen[key], -1)
                        seen[key] = None
                    recognized = True
                    counters["invalid"] += 1
                    reasons[
                        str(exc) if isinstance(exc, Invalid) else "invalid_record"
                    ] += 1
            if pending:
                reasons["incomplete_stream"] += len(pending)
                recognized = True
            if not recognized:
                raise Invalid("file_error")
        except (OSError, ValueError, csv.Error, KeyError, TypeError) as exc:
            counters["unreadable"] += 1
            reasons[str(exc) if isinstance(exc, Invalid) else "file_error"] += 1
    if source in ("copilot-metrics", "qwen-status") and len(paths) != 1:
        discard("snapshot_count")
    if any(value > MAX for value in totals.values()):
        discard("overflow")
    count = counters["valid"]
    status = "empty" if not count else "partial" if reasons else "ok"
    fields = Usage.__annotations__
    return dict(
        schema="external-usage-v1",
        source=source,
        status=status,
        coverage=dict(counters),
        reasons=dict(reasons),
        totals={
            k: totals[k] if count and coverage[k] == count else None for k in fields
        },
        available={k: coverage[k] for k in fields},
        unsupported=["projects", "delegation", "growth", "savings"],
    )
