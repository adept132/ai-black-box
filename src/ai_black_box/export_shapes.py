"""Accepted export shapes and safe recovery hints. Never infer a provider from content."""

from .agent_history import Invalid, identifier

LEGACY = ("cline", "roo", "kilo")
HINTS = {
    "cursor": (
        "Export token CSV with both input columns, Cache Read, Output Tokens and Total Tokens.",
        "Выгрузите CSV с двумя столбцами входа, Cache Read, Output Tokens и Total Tokens.",
    ),
    "copilot": (
        "Capture assistant.usage events. For one modelMetrics snapshot use --source copilot-metrics.",
        "Запишите события assistant.usage. Для одного снимка modelMetrics выберите --source copilot-metrics.",
    ),
    "copilot-metrics": (
        "Use one modelMetrics or session.shutdown snapshot. For assistant.usage events use --source copilot.",
        "Выберите один снимок modelMetrics или session.shutdown. Для событий assistant.usage используйте --source copilot.",
    ),
    "qwen-status": (
        "Supply one status snapshot with context_window totals.",
        "Укажите один снимок статуса с итогами context_window.",
    ),
    "litellm": (
        "Supply final prompt_tokens and completion_tokens, flat or in response.usage.",
        "Передайте итоговые prompt_tokens и completion_tokens на верхнем уровне или в response.usage.",
    ),
    "langchain": (
        "Export final AIMessage records with usage_metadata. Merge chunks before export.",
        "Выгрузите итоговые AIMessage с usage_metadata. Объедините фрагменты до экспорта.",
    ),
    "otel": (
        "Use OTLP JSON spans with gen_ai.usage.input_tokens and gen_ai.usage.output_tokens. Export one level of usage spans.",
        "Выберите один уровень spans OTLP JSON с gen_ai.usage.input_tokens и gen_ai.usage.output_tokens.",
    ),
}
for profile in LEGACY:
    HINTS[profile] = (
        "Use completed api_req_started entries from ui_messages.json.",
        "Укажите завершённые записи api_req_started из ui_messages.json.",
    )
HINTS["kilo"] = (
    "Use legacy ui_messages.json or kilo export JSON with messages[].info.tokens.",
    "Выберите legacy ui_messages.json или JSON из kilo export с messages[].info.tokens.",
)


FORMS = {
    "cursor": ["token_csv"],
    "copilot": ["assistant.usage"],
    "copilot-metrics": ["modelMetrics", "session.shutdown"],
    "qwen-status": ["context_window"],
    "litellm": ["prompt_tokens", "usage", "response.usage", "standard_logging_object"],
    "langchain": ["usage_metadata", "ai.data.usage_metadata"],
    "otel": ["attributes", "scopeSpans", "instrumentationLibrarySpans"],
    "cline": ["api_req_started"],
    "roo": ["api_req_started"],
    "kilo": ["api_req_started", "messages[].info.tokens"],
}


def otlp_spans(document):
    def array(obj, key):
        if not isinstance(obj, dict) or not isinstance(obj.get(key), list):
            raise Invalid("unsupported_shape")
        return obj[key]

    for resource in array(document, "resourceSpans"):
        if not isinstance(resource, dict) or ("scopeSpans" in resource) == (
            "instrumentationLibrarySpans" in resource
        ):
            yield Invalid("unsupported_shape")
            continue
        name = (
            "scopeSpans" if "scopeSpans" in resource else "instrumentationLibrarySpans"
        )
        for scope in array(resource, name):
            yield from array(scope, "spans")


def external_key(source, row, scope):
    if source == "kilo" and "info" in row:
        info = row["info"]
        if not isinstance(info, dict) or "say" in row:
            raise Invalid("unsupported_shape")
        if info.get("role") == "assistant":
            if not isinstance(scope, str):
                raise Invalid("unsupported_shape")
            return scope, identifier(info.get("id"))
        return None
    if source in LEGACY and row.get("say") == "api_req_started":
        field = "requestId" if "requestId" in row else "id"
    elif source == "litellm":
        field = "request_id" if "request_id" in row else "id"
    elif source == "langchain":
        field = "id"
    elif source == "cursor":
        field = "Request ID"
        if not row.get(field):
            return None
    else:
        return None
    if field in row:
        return identifier(row[field])
    return None


def intermediate(source, row):
    if source in LEGACY:
        return row.get("partial") is True and row.get("say") == "api_req_started"
    if source == "langchain":
        return (
            row.get("type") in ("AIMessageChunk", "ai_chunk") or "chunk_position" in row
        )
    if source == "litellm":
        return row.get("object") == "chat.completion.chunk" and row.get("usage") is None
    return False


class SpanTree:
    """Remove potentially overlapping ancestors after reading all selected files."""

    def __init__(self):
        self.parents = {}
        self.invalid = set()

    def register(self, row):
        if not any(k in row for k in ("traceId", "spanId", "parentSpanId")):
            return None
        trace = identifier(row.get("traceId")).lower()
        span = identifier(row.get("spanId")).lower()
        parent = row.get("parentSpanId")
        key = trace, span
        parent = (
            (trace, identifier(parent).lower()) if parent not in (None, "") else None
        )
        if key in self.parents and self.parents[key] != parent:
            self.invalid.add(key)
            if parent is not None:
                self.invalid.add(parent)
        else:
            self.parents[key] = parent
        return key

    def overlaps(self, seen):
        # A chain may include spans without usage. Visit each parent link at most once.
        ancestors = set()
        for key in seen.keys() | self.invalid:
            parent = self.parents.get(key)
            while parent is not None and parent not in ancestors:
                ancestors.add(parent)
                parent = self.parents.get(parent)
        return ancestors | self.invalid
