"""Numeric contract for external-usage-v1. Counts are per accepted record."""

INCLUSIVE = {
    "gemini-cli",
    "gemini",
    "openai",
    "openrouter",
    "deepseek",
    "mistral",
    "langchain",
    "otel",
}
SEPARATE = {"anthropic", "claude-code", "opencode", "cursor"}
DETAILS = {
    "gemini": ("thoughts", "tool_prompt", "reported_total"),
    "cohere": ("billed_input", "billed_output"),
    "openai": ("reasoning",),
    "deepseek": ("reasoning", "cache_miss"),
    "openrouter": ("reasoning",),
    "mistral": ("reasoning",),
    "bedrock": ("reported_total",),
}


def cache_mode(source):
    if source in INCLUSIVE:
        return "inclusive"
    if source in SEPARATE:
        return "separate"
    return "unknown"


def describe(source, count, totals, available):
    mode = cache_mode(source)
    formula = {
        "inclusive": "input_reported - cache_read",
        "separate": "input_reported + cache_write",
        "unknown": None,
    }[mode]
    reason = None
    if not count:
        reason = "no_records"
    elif mode == "unknown":
        reason = "unknown_cache_basis"
    elif available["uncached"] != count:
        reason = "missing_cache_read" if mode == "inclusive" else "missing_cache_write"
    details = {}
    for name in DETAILS.get(source, ()):
        n = available[name]
        details[name] = {
            "available": n,
            "total": totals[name] if count and n == count else None,
        }
    # A decimal copy preserves exact counts in clients that parse JSON as binary64.
    exact = {
        k: str(v)
        for k, v in totals.items()
        if count and available[k] == count and v > 2**53 - 1
    }
    return dict(
        cache_mode=mode,
        uncached_formula=formula,
        uncached_reason=reason,
        output_kind="candidates" if source == "gemini" else "reported",
        details=details,
        large_integers=exact,
    )
