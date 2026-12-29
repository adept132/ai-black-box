"""Offline verification register. No producer release is inferred from a schema."""

FORMS = {
    "claude-code": (
        "assistant → message.id + message.usage",
        "Requires message ID",
        "Нужен ID сообщения",
    ),
    "gemini-cli": (
        "messages[] / JSONL → gemini.tokens, $set, $rewindTo, $patch",
        "Retained history only",
        "Только сохранённая история",
    ),
    "opencode": (
        "messages[].info.tokens",
        "Assistant messages only",
        "Только сообщения ассистента",
    ),
    "copilot": (
        "assistant.usage → data.inputTokens/outputTokens",
        "Only captured events",
        "Только записанные события",
    ),
    "copilot-metrics": (
        "modelMetrics / session.shutdown.data.modelMetrics",
        "One snapshot across models",
        "Один снимок по моделям",
    ),
    "pi": (
        "session v1–3 → message, usage, compaction, branch_summary",
        "All supplied branches count",
        "Учитываются все переданные ветки",
    ),
    "openclaw": (
        "message → assistant.usage",
        "No separate compaction usage",
        "Расход сжатия отдельно не учитывается",
    ),
    "kilo": (
        "ui_messages / kilo export → messages[].info.tokens",
        "Keep legacy and CLI exports separate",
        "Не объединяйте legacy и CLI одной задачи",
    ),
    "langchain": (
        "AIMessage.usage_metadata / ai.data.usage_metadata",
        "Merge chunks first",
        "Предварительно объедините фрагменты",
    ),
    "litellm": (
        "prompt_tokens + completion_tokens / usage / response.usage / standard_logging_object",
        "No retry inference",
        "Повторные попытки не определяются автоматически",
    ),
    "qwen-status": (
        "context_window.total_input_tokens/total_output_tokens",
        "Single cumulative snapshot",
        "Один накопительный снимок",
    ),
    "cline": (
        "ui_messages → api_req_started.text → tokensIn/tokensOut",
        "Completed entries only",
        "Только завершённые записи",
    ),
    "roo": (
        "ui_messages → api_req_started.text → tokensIn/tokensOut",
        "No other editor containers",
        "Другие контейнеры редактора не проверены",
    ),
    "cursor": (
        "CSV → Input (w/ Cache Write), Input (w/o Cache Write), Cache Read, Output Tokens, Total Tokens",
        "Exact column names and consistent total required",
        "Нужны точные названия столбцов и согласованный итог",
    ),
    "openai": (
        "Responses / Chat Completions → usage",
        "Compatible APIs may differ",
        "Совместимые API могут отличаться",
    ),
    "openrouter": (
        "usage.prompt_tokens_details.cache_write_tokens",
        "Writes are already included",
        "Запись кеша уже включена",
    ),
    "deepseek": (
        "usage.prompt_cache_hit_tokens / prompt_cache_miss_tokens",
        "Cache counts must agree",
        "Счётчики кеша должны согласовываться",
    ),
    "mistral": (
        "usage.prompt_tokens_details.cached_tokens",
        "Absent cache is unknown",
        "Пропуск кеша не означает ноль",
    ),
    "anthropic": (
        "usage.input_tokens / output_tokens / cache_creation_input_tokens",
        "Uncached input requires write count",
        "Для входа вне кеша нужна запись кеша",
    ),
    "gemini": (
        "usageMetadata → promptTokenCount / candidatesTokenCount",
        "Thoughts are separate",
        "Мысли учитываются отдельно",
    ),
    "bedrock": (
        "Converse → usage.inputTokens/outputTokens",
        "Cache inclusion unknown",
        "Состав входа по кешу неизвестен",
    ),
    "ollama": (
        "prompt_eval_count / eval_count",
        "Final responses only",
        "Только итоговые ответы",
    ),
    "cohere": (
        "usage.tokens / billed_units",
        "Billed and actual counts differ",
        "Тарификация и фактический расход разделены",
    ),
    "otel": (
        "gen_ai.usage.* / OTLP resourceSpans → scopeSpans or instrumentationLibrarySpans",
        "Nested usage may exclude parent totals",
        "При вложенности родительские суммы могут исключаться",
    ),
}


def evidence():
    return {"level": "experimental", "producer_version": None, "evidence": "synthetic"}


def catalog(lang):
    return {
        "schema": "import-profiles-v1",
        "profiles": [
            dict(
                source=source,
                shape=shape,
                limitation=en if lang == "en" else ru,
                **evidence(),
            )
            for source, (shape, en, ru) in FORMS.items()
        ],
    }
