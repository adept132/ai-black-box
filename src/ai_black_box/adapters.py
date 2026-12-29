"""Explicit readers for local usage exports. Only numeric fields cross the adapter boundary."""

import csv
import io
import json
from collections import Counter
from dataclasses import dataclass
from threading import Lock

from .agent_history import (
    Envelope,
    Invalid,
    agent_rows,
    event_key,
    gemini_rows,
    identifier,
)
from .export_shapes import (
    FORMS,
    LEGACY,
    SpanTree,
    external_key,
    intermediate,
    otlp_spans,
)
from .import_profiles import evidence
from .scanner import LIMIT, linked
from .usage_accounting import cache_mode, describe

SOURCES = {
    "claude-code": "Claude Code",
    "gemini-cli": "Gemini CLI",
    "opencode": "OpenCode",
    "copilot": "GitHub Copilot SDK",
    "copilot-metrics": "GitHub Copilot metrics",
    "pi": "Pi",
    "openclaw": "OpenClaw",
    "kilo": "Kilo Code (legacy / CLI)",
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


@dataclass(frozen=True)
class DetailedUsage(Usage):
    thoughts: int | None = None
    tool_prompt: int | None = None
    reported_total: int | None = None
    billed_input: int | None = None
    billed_output: int | None = None
    reasoning: int | None = None
    cache_miss: int | None = None


def usage(source, inp, out, read=None, write=None, **details):
    mode = cache_mode(source)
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
    if details:
        checked = {k: num(v) for k, v in details.items() if v is not None}
        if checked.get("reasoning", 0) > o:
            raise Invalid("total_mismatch")
        if (
            source == "bedrock"
            and "reported_total" in checked
            and checked["reported_total"] < i + o
        ):
            raise Invalid("total_mismatch")
        if source == "gemini" and "reported_total" in checked:
            minimum = i + o + checked.get("thoughts", 0) + checked.get("tool_prompt", 0)
            if checked["reported_total"] < minimum or (
                "thoughts" in checked
                and "tool_prompt" in checked
                and checked["reported_total"] != minimum
            ):
                raise Invalid("total_mismatch")
        return DetailedUsage(i, o, r, w, total, u, **checked)
    return Usage(i, o, r, w, total, u)


def check_total(u, inp, out):
    if "total_tokens" in u and num(u["total_tokens"]) != num(u[inp]) + num(u[out]):
        raise Invalid("total_mismatch")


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
            source,
            u["input_tokens"],
            u["output_tokens"],
            u.get("cache_read_input_tokens"),
            u.get("cache_creation_input_tokens"),
        )
    if source == "gemini-cli":
        if kind != "gemini":
            return None
        u = obj(row["tokens"])
        return usage(source, u["input"], u["output"], u.get("cached"))
    if source == "opencode" or (source == "kilo" and "info" in row):
        info = obj(row.get("info", row))
        if info.get("role") != "assistant":
            return None
        u = obj(info["tokens"])
        c = obj(u.get("cache", {}))
        return usage(source, u["input"], u["output"], c.get("read"), c.get("write"))
    if source == "copilot":
        if kind != "assistant.usage":
            return None
        u = obj(row["data"])
        return usage(
            source,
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
                source, u["input"], u["output"], u.get("cacheRead"), u.get("cacheWrite")
            )
        if kind != "message":
            return None
        message = obj(row["message"])
        if message.get("role") != "assistant":
            return None
        u = obj(message["usage"])
        return usage(
            source, u["input"], u["output"], u.get("cacheRead"), u.get("cacheWrite")
        )
    if source == "langchain":
        if kind in ("human", "system", "tool") and "usage_metadata" not in row:
            return None
        if kind not in (None, "ai", "AIMessage") or "usage_metadata" not in row:
            raise Invalid("unsupported_shape")
        u = obj(row["usage_metadata"])
        check_total(u, "input_tokens", "output_tokens")
        details = details_map(u, "input_token_details")
        return usage(
            source,
            u["input_tokens"],
            u["output_tokens"],
            details.get("cache_read"),
            details.get("cache_creation"),
        )
    if source == "litellm":
        if row.get("status") in ("failure", "failed", "error"):
            raise Invalid("unfinished")
        options = []
        if "prompt_tokens" in row or "completion_tokens" in row:
            options.append(row)
        if "usage" in row and row["usage"] is not None:
            options.append(obj(row["usage"]))
        response = row.get("response")
        if isinstance(response, dict) and response.get("usage") is not None:
            options.append(obj(response["usage"]))
        if not options:
            raise Invalid("unsupported_shape")
        results = set()
        for u in options:
            check_total(u, "prompt_tokens", "completion_tokens")
            results.add(usage(source, u["prompt_tokens"], u["completion_tokens"]))
        if len(results) != 1:
            raise Invalid("total_mismatch")
        return results.pop()
    if source == "qwen-status":
        u = obj(row["context_window"])
        return usage(source, u["total_input_tokens"], u["total_output_tokens"])
    if source in LEGACY:
        if row.get("say") != "api_req_started":
            return None
        u = obj(decode(row["text"]))
        if not {"tokensIn", "tokensOut"} <= u.keys():
            raise Invalid("unfinished")
        return usage(
            source,
            u["tokensIn"],
            u["tokensOut"],
            u.get("cacheReads"),
            u.get("cacheWrites"),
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
            source,
            cell("Input (w/o Cache Write)"),
            cell("Output Tokens"),
            cell("Cache Read"),
            cell("Input (w/ Cache Write)"),
        )
        if u.input_total + u.output != cell("Total Tokens"):
            raise Invalid("total_mismatch")
        return u
    if source == "gemini":
        u = obj(row["usageMetadata"])
        return usage(
            source,
            u["promptTokenCount"],
            u["candidatesTokenCount"],
            u.get("cachedContentTokenCount"),
            thoughts=u.get("thoughtsTokenCount"),
            tool_prompt=u.get("toolUsePromptTokenCount"),
            reported_total=u.get("totalTokenCount"),
        )
    if source == "ollama":
        if row.get("done") is False:
            return None
        return usage(source, row["prompt_eval_count"], row["eval_count"])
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
        if "gen_ai.usage.prompt_tokens" in u or "gen_ai.usage.completion_tokens" in u:
            raise Invalid("unsupported_shape")
        if not any(k.startswith("gen_ai.usage.") for k in u):
            return None
        return usage(
            source,
            u["gen_ai.usage.input_tokens"],
            u["gen_ai.usage.output_tokens"],
            u.get("gen_ai.usage.cache_read.input_tokens"),
            u.get("gen_ai.usage.cache_creation.input_tokens"),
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
            source,
            u["inputTokens"],
            u["outputTokens"],
            u.get("cacheReadInputTokens"),
            u.get("cacheWriteInputTokens"),
            reported_total=u.get("totalTokens"),
        )
    if source == "copilot-metrics":
        return usage(
            source,
            u["inputTokens"],
            u["outputTokens"],
            u.get("cacheReadTokens"),
            u.get("cacheWriteTokens"),
        )
    if source == "cohere":
        t = obj(u["tokens"])
        billed = details_map(u, "billed_units")
        return usage(
            source,
            t["input_tokens"],
            t["output_tokens"],
            billed_input=billed.get("input_tokens"),
            billed_output=billed.get("output_tokens"),
        )
    if source == "openai" and "input_tokens" in u:
        if "prompt_tokens" in u or "completion_tokens" in u:
            raise Invalid("invalid_record")
        details = details_map(u, "input_tokens_details")
        result = usage(
            source,
            u["input_tokens"],
            u["output_tokens"],
            details.get("cached_tokens"),
            details.get("cache_write_tokens"),
            reasoning=details_map(u, "output_tokens_details").get("reasoning_tokens"),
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
        source,
        u["prompt_tokens"],
        u["completion_tokens"],
        r,
        details.get("cache_write_tokens")
        if source in ("openrouter", "openai")
        else None,
        reasoning=details_map(u, "completion_tokens_details").get("reasoning_tokens"),
        cache_miss=u.get("prompt_cache_miss_tokens") if source == "deepseek" else None,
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
        if not isinstance(document, dict):
            raise Invalid("snapshot_count")
        if document.get("type") == "session.shutdown":
            if "modelMetrics" in document:
                raise Invalid("unsupported_shape")
            document = obj(document["data"])
        yield from obj(document["modelMetrics"]).values()
    elif source in ("opencode", "gemini-cli", "kilo"):
        for envelope in document if isinstance(document, list) else [document]:
            if isinstance(envelope, dict) and "messages" in envelope:
                if not isinstance(envelope["messages"], list):
                    yield Invalid("invalid_record")
                else:
                    session = envelope.get("sessionId")
                    if source in ("opencode", "kilo"):
                        info = envelope.get("info")
                        session = (
                            info.get("id")
                            if isinstance(info, dict)
                            else envelope.get("sessionID", envelope.get("id"))
                        )
                    if source == "kilo" and not isinstance(session, str):
                        yield Invalid("unsupported_shape")
                    else:
                        yield Envelope(session, envelope["messages"])
            else:
                yield envelope
    elif source == "otel":
        for export in document if isinstance(document, list) else [document]:
            if isinstance(export, dict) and "resourceSpans" in export:
                if "attributes" in export or "spanId" in export:
                    yield Invalid("unsupported_shape")
                else:
                    yield from otlp_spans(export)
            else:
                yield export
    elif isinstance(document, list):
        if source == "qwen-status" and len(document) != 1:
            raise Invalid("snapshot_count")
        yield from document
    else:
        yield document


@dataclass
class FileState:
    empty_window: bool = False
    has_rows: bool = False

    def document(self, source, document):
        # An explicit empty collection has different semantics from a blank file.
        if (document == [] and source not in ("qwen-status", "copilot-metrics")) or (
            isinstance(document, dict)
            and (
                (
                    source in ("gemini-cli", "opencode")
                    and document.get("messages") == []
                )
                or (source == "copilot-metrics" and document.get("modelMetrics") == {})
                or (
                    source == "otel"
                    and document.get("resourceSpans") == []
                    and not document.keys() & {"attributes", "spanId"}
                )
            )
        ):
            self.empty_window = True
            return
        self.has_rows = True
        yield from records(source, document)


CSV_LIMIT = 1024**2
_CSV_LOCK = Lock()


def csv_next(reader):
    # csv.field_size_limit is process-wide. Restore before yielding to callers.
    with _CSV_LOCK:
        previous = csv.field_size_limit(CSV_LIMIT)
        try:
            return next(reader, None)
        except csv.Error as exc:
            if "field larger" in str(exc):
                raise Invalid("csv_field_limit") from exc
            raise
        finally:
            csv.field_size_limit(previous)


def truncated(line, exc):
    if line.endswith(b"\n") or str(exc) != "invalid_json":
        return False
    cause = exc.__cause__
    if isinstance(cause, UnicodeDecodeError):
        return cause.reason == "unexpected end of data"
    return isinstance(cause, json.JSONDecodeError) and (
        cause.pos >= len(cause.doc.rstrip())
        or cause.msg.startswith("Unterminated string")
    )


def read_file(source, path, state):
    if linked(path) or not path.is_file():
        raise Invalid("file_error")
    with path.open("rb") as f:
        if source not in (
            "cursor",
            "copilot-metrics",
            "qwen-status",
        ) and path.suffix.lower() in (".jsonl", ".ndjson"):
            content = False
            while line := f.readline(LIMIT + 1):
                if len(line) > LIMIT:
                    content = True
                    while line and not line.endswith(b"\n"):
                        line = f.readline(LIMIT + 1)
                    yield Invalid("size_limit")
                elif line.removeprefix(b"\xef\xbb\xbf").strip():
                    content = True
                    try:
                        yield from state.document(source, decode(line))
                    except Invalid as exc:
                        yield (
                            Invalid("incomplete_tail") if truncated(line, exc) else exc
                        )
                    except (KeyError, TypeError, ValueError):
                        yield Invalid("invalid_record")
            if not content:
                raise Invalid("empty_input")
        else:
            raw = f.read(LIMIT + 1)
            if len(raw) > LIMIT:
                raise Invalid("size_limit")
            if not raw.removeprefix(b"\xef\xbb\xbf").strip():
                raise Invalid("empty_input")
            if source == "cursor":
                reader = csv.DictReader(
                    io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True
                )
                first = csv_next(reader)
                if not reader.fieldnames or len(set(reader.fieldnames)) != len(
                    reader.fieldnames
                ):
                    raise Invalid("csv_header")
                if not {
                    "Input (w/o Cache Write)",
                    "Input (w/ Cache Write)",
                    "Cache Read",
                    "Output Tokens",
                    "Total Tokens",
                } <= set(reader.fieldnames):
                    raise Invalid("csv_header")
                state.empty_window = True
                row = first
                while row is not None:
                    state.has_rows = True
                    yield row
                    row = csv_next(reader)
            else:
                yield from state.document(source, decode(raw))


def unit(source):
    if source == "cursor":
        return "csv_row"
    if source == "copilot-metrics":
        return "model_in_snapshot"
    if source == "qwen-status":
        return "snapshot"
    if source == "otel":
        return "span"
    if source in ("pi", "copilot"):
        return "usage_event"
    if source in ("claude-code", "opencode", "gemini-cli", "langchain", "openclaw"):
        return "message"
    if source in LEGACY or source == "litellm":
        return "request_record"
    return "response"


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
    spans = SpanTree()

    contributions = Counter()
    empty_files = 0

    def add(item, sign, origin):
        contributions[origin] += sign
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
        contributions.clear()
        seen.clear()

    for ordinal, path in enumerate(paths):
        state = FileState()
        pending = set()
        try:
            stat = path.stat()
            identity = stat.st_dev, stat.st_ino
            if identity in files:
                raise Invalid("duplicate_file")
            files.add(identity)
            recognized = False
            rows = read_file(source, path, state)
            if source == "gemini-cli":
                scoped = gemini_rows(rows, counters)
            elif source == "kilo":
                scoped = agent_rows("opencode", rows)
            elif source in ("claude-code", "pi", "openclaw", "copilot", "opencode"):
                scoped = agent_rows(source, rows)
            else:
                scoped = ((None, row) for row in rows)
            for scope, row in scoped:
                key = None
                try:
                    if isinstance(row, Invalid):
                        raise row
                    obj(row)
                    if source == "litellm" and "standard_logging_object" in row:
                        if "usage" in row or "prompt_tokens" in row:
                            raise Invalid("unsupported_shape")
                        row = obj(row["standard_logging_object"])
                    if (
                        source == "langchain"
                        and row.get("type") == "ai"
                        and "data" in row
                    ):
                        if "usage_metadata" in row:
                            raise Invalid("unsupported_shape")
                        row = obj(row["data"])
                    key = event_key(source, row, scope)
                    if source == "otel":
                        key = spans.register(row)
                    elif source in FORMS and source != "copilot":
                        key = external_key(source, row, scope)
                        if intermediate(source, row):
                            pending.add(key)
                            counters["ignored"] += 1
                            continue
                    if source == "gemini-cli" and "id" in row:
                        key = scope, identifier(row["id"])
                    if source == "openai":
                        if "id" in row:
                            key = identifier(row["id"])
                        if row.get("object") == "chat.completion.chunk":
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
                        pending.discard(key)
                        if key in seen:
                            old = seen[key][0] if seen[key] is not None else None
                            if old is None or old == item:
                                counters["duplicates"] += 1
                                continue
                            add(seen[key][0], -1, seen[key][1])
                            seen[key] = None
                            counters["conflicts"] += 1
                            reasons["conflict"] += 1
                            continue
                        seen[key] = (item, ordinal)
                    add(item, 1, ordinal)
                except (KeyError, TypeError, ValueError, AttributeError) as exc:
                    if key is not None:
                        if seen.get(key) is not None:
                            add(seen[key][0], -1, seen[key][1])
                        seen[key] = None
                    recognized = True
                    counters["invalid"] += 1
                    reasons[
                        str(exc)
                        if isinstance(exc, Invalid)
                        else "unsupported_shape"
                        if isinstance(exc, KeyError)
                        else "invalid_record"
                    ] += 1
            if pending:
                reasons["incomplete_stream"] += len(pending)
                recognized = True
            if not recognized:
                if state.empty_window and not state.has_rows:
                    empty_files += 1
                else:
                    raise Invalid("unsupported_shape")
        except (OSError, ValueError, csv.Error, KeyError, TypeError) as exc:
            counters["unreadable"] += 1
            if isinstance(exc, Invalid):
                reason = str(exc)
            elif isinstance(exc, FileNotFoundError):
                reason = "missing_file"
            elif isinstance(exc, (csv.Error, UnicodeError)):
                reason = "invalid_csv"
            elif isinstance(exc, (KeyError, TypeError)) or type(exc) is ValueError:
                reason = "unsupported_shape"
            else:
                reason = "file_error"
            reasons[reason] += 1
    if source == "otel":
        for key in spans.overlaps(seen):
            if seen.get(key) is not None:
                add(seen[key][0], -1, seen[key][1])
                seen[key] = None
                counters["invalid"] += 1
                reasons["overlapping_span"] += 1
    if source in ("copilot-metrics", "qwen-status") and len(paths) != 1:
        discard("snapshot_count")
    if any(value > MAX for value in totals.values()):
        discard("overflow")
    count = counters["valid"]
    empty_window = bool(empty_files) and not count and not reasons
    status = (
        "ok"
        if empty_window
        else "empty"
        if not count
        else "partial"
        if reasons
        else "ok"
    )
    identified = sum(value is not None for value in seen.values())
    mode = (
        "snapshot"
        if source in ("copilot-metrics", "qwen-status")
        else "none"
        if not identified
        else "all"
        if identified == count
        else "some"
    )
    fields = Usage.__annotations__
    return dict(
        schema="external-usage-v1",
        verification=evidence(),
        unit=unit(source),
        empty_window=empty_window,
        files=dict(
            submitted=len(paths),
            read=len(paths) - counters["unreadable"],
            contributing=sum(n > 0 for n in contributions.values()),
            empty=empty_files,
        ),
        deduplication=dict(mode=mode, identified=identified),
        **({"format_hint": FORMS[source]} if source in FORMS and reasons else {}),
        accounting=describe(source, count, totals, coverage),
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
