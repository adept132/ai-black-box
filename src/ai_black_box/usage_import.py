"""Offline summary for explicitly selected, non-Codex exports."""

import json
import os
import sys
from html import escape
from pathlib import Path
from tempfile import NamedTemporaryFile

from .adapters import SOURCES, summarize
from .export_shapes import HINTS

REASONS = {
    "incomplete_tail": [
        "Incomplete final JSONL record",
        "Незавершённая последняя запись JSONL",
    ],
    "csv_field_limit": [
        "CSV field exceeds 1,048,576 characters",
        "Поле CSV длиннее 1 048 576 символов",
    ],
    "empty_input": ["File contains no data", "В файле нет данных"],
    "missing_file": ["File not found", "Файл не найден"],
    "invalid_csv": [
        "Invalid CSV encoding or syntax",
        "Нарушена кодировка или структура CSV",
    ],
    "unsupported_shape": [
        "Unsupported export format",
        "Неподдерживаемый формат выгрузки",
    ],
    "unfinished": [
        "Incomplete or failed request",
        "Незавершённый или неудачный запрос",
    ],
    "overlapping_span": [
        "Excluded a parent span or an ambiguous trace link",
        "Исключена родительская операция или неоднозначная связь в трассировке",
    ],
    "session_mismatch": [
        "Session identifiers disagree",
        "Идентификаторы сессии расходятся",
    ],
    "history_version": [
        "Unsupported session version",
        "Неподдерживаемая версия сессии",
    ],
    "duplicate_key": ["Duplicate field", "Повтор поля"],
    "invalid_json": ["Malformed JSON", "Некорректный JSON"],
    "details_type": ["Invalid token details", "Неверный формат детализации токенов"],
    "cache_range": ["Cache exceeds input", "Кеш превышает вход"],
    "cache_mismatch": ["Cache counters disagree", "Счётчики кеша расходятся"],
    "total_mismatch": [
        "Total disagrees with components",
        "Итог расходится с составляющими",
    ],
    "csv_width": ["Wrong CSV column count", "Неверное число столбцов CSV"],
    "csv_header": ["Invalid CSV header", "Ошибка заголовка CSV"],
    "otel_type": ["Expected an OTLP integer", "Ожидалось целое число OTLP"],
    "invalid_record": ["Missing or invalid data", "Пропущенные или неверные данные"],
    "snapshot_count": [
        "Expected one cumulative snapshot",
        "Нужен один накопительный снимок",
    ],
    "size_limit": ["Size limit exceeded", "Превышен лимит размера"],
    "file_error": [
        "Unreadable or incompatible file",
        "Нечитаемый или несовместимый файл",
    ],
    "duplicate_file": ["Repeated file", "Повтор файла"],
    "invalid_id": [
        "Missing or invalid message ID",
        "Отсутствует или неверен ID сообщения",
    ],
    "conflict": ["Conflicting usage for one ID", "Разный расход для одного ID"],
    "overflow": ["Total exceeds supported range", "Итог превышает допустимый диапазон"],
    "history_edit": [
        "Unsupported history change",
        "Неподдерживаемое изменение истории",
    ],
    "incomplete_stream": ["Stream without final usage", "Поток без итогового расхода"],
}


def register(commands, language):
    def tr(en, ru):
        return en if language == "en" else ru

    profiles = commands.add_parser(
        "import-profiles",
        help=tr(
            "List verification levels and supported exports",
            "Уровни проверки и форматы выгрузок",
        ),
    )
    profiles.add_argument(
        "--source",
        choices=tuple(SOURCES),
        help=tr("Filter by profile", "Фильтр по профилю"),
    )
    cmd = commands.add_parser(
        "import-usage",
        help=tr(
            "Read external token usage exports offline",
            "Локальный импорт расхода токенов из других источников",
        ),
    )
    cmd.add_argument(
        "--source",
        choices=tuple(SOURCES),
        required=True,
        help=tr("Export format", "Формат выгрузки"),
    )
    cmd.add_argument(
        "--input",
        action="append",
        required=True,
        type=Path,
        help=tr(
            "Local file. Repeat for disjoint exports of one format",
            "Локальный файл. Повторите для непересекающихся выгрузок одного формата",
        ),
    )
    cmd.add_argument(
        "--out",
        help=tr(
            "Optional new HTML file outside input folders. Numeric JSON goes to stdout",
            "Новый HTML вне папок источников. Числовой JSON выводится в терминал",
        ),
    )


UNITS = {
    "csv_row": ("CSV row", "строка CSV"),
    "model_in_snapshot": ("model in snapshot", "модель в снимке"),
    "snapshot": ("snapshot", "снимок"),
    "span": ("span", "операция трассировки"),
    "usage_event": ("usage event", "событие расхода"),
    "message": ("message", "сообщение"),
    "request_record": ("request record", "запись запроса"),
    "response": ("response", "ответ"),
}

MODES = {
    "all": (
        "All accepted records checked by ID",
        "Все принятые записи проверены по ID",
    ),
    "some": ("Only records with IDs checked", "По ID проверена только часть записей"),
    "none": ("No record IDs checked", "Проверка по ID не выполнялась"),
    "snapshot": ("Single snapshot only", "Допускается только один снимок"),
}


def overview(data, lang):
    def tr(en, ru):
        return en if lang == "en" else ru

    files = data["files"]
    n = data["coverage"]["valid"]
    check = data["deduplication"]
    status = (
        tr("Valid empty selection", "Корректная пустая выборка")
        if data["empty_window"]
        else {
            "ok": tr("Import complete", "Импорт завершён"),
            "partial": tr("Partial coverage", "Неполное покрытие"),
            "empty": tr("No usable records", "Нет пригодных записей"),
        }[data["status"]]
    )
    source = data["source"]
    name = SOURCES[source]
    if lang == "ru":
        name = {
            "openai": "OpenAI, Azure OpenAI и совместимые API",
            "qwen-status": "Снимок статуса Qwen Code",
            "kilo": "Kilo Code (старый формат и CLI)",
            "copilot-metrics": "Метрики GitHub Copilot",
        }.get(source, name)
    level = tr(
        "Experimental profile · synthetic checks only",
        "Экспериментальный профиль · только синтетические проверки",
    )
    profile = f"{name} ({source}) · {level}"
    unit = tr("Counting unit", "Единица учёта") + " — " + tr(*UNITS[data["unit"]])
    scope = tr(
        f"Files read {files['read']} of {files['submitted']} · contributing {files['contributing']} · empty selections {files['empty']}",
        f"Прочитано файлов {files['read']} из {files['submitted']} · с вкладом в итог {files['contributing']} · пустых выборок {files['empty']}",
    )
    mode = tr(*MODES[check["mode"]])
    if n and check["mode"] != "snapshot":
        mode += f" ({check['identified']} / {n})"
    return status, profile, unit, scope, mode


def metric_rows(data, lang):
    def tr(en, ru):
        return en if lang == "en" else ru

    labels = {
        "input_reported": tr("Reported input", "Вход по источнику"),
        "output": tr("Output", "Выход"),
        "cache_read": tr("Cache read", "Чтение кеша"),
        "cache_write": tr("Cache write", "Запись в кеш"),
        "input_total": tr("Total input", "Полный вход"),
        "uncached": tr("Uncached input", "Вход вне кеша"),
    }
    accounting = data.get("accounting", {})
    if accounting.get("output_kind") == "candidates":
        labels["output"] = tr("Output candidates", "Выход кандидатов")
    for key, label in labels.items():
        yield label, data["totals"][key], data["available"][key]
    if accounting:
        detail_labels = {
            "thoughts": tr("Thoughts", "Мысли"),
            "tool_prompt": tr("Tool prompts", "Вход инструментов"),
            "reported_total": tr("Provider total", "Итог провайдера"),
            "reasoning": tr("Reasoning within output", "Рассуждения в составе выхода"),
            "billed_input": tr("Billed input", "Тарифицируемый вход"),
            "billed_output": tr("Billed output", "Тарифицируемый выход"),
            "cache_miss": tr("Reported cache misses", "Промахи кеша по источнику"),
        }
        for key, detail in accounting["details"].items():
            yield detail_labels[key], detail["total"], detail["available"]


def diagnostic(data, lang):
    en = lang == "en"
    status, profile, unit, scope, mode = overview(data, lang)
    lines = [f"{status} · {profile}", unit, scope, mode]
    n = data["coverage"]["valid"]
    if n:
        lines.append(
            ("Coverage by metric" if en else "Охват метрик")
            + " — "
            + " · ".join(
                f"{label} {available}/{n}"
                for label, _, available in metric_rows(data, lang)
            )
        )
    for code, num in data["reasons"].items():
        lines.append(f"{REASONS[code][0 if en else 1]} ({num})")
    if data.get("format_hint"):
        lines.append(HINTS[data["source"]][0 if en else 1])
    return "\n".join(lines)


def render(data, lang):
    def tr(en, ru):
        return en if lang == "en" else ru

    title = tr("Token usage", "Расход токенов")
    accounting = data.get("accounting")
    explanation = ""
    if accounting:
        mode = accounting["cache_mode"]
        if mode == "inclusive":
            explanation = tr(
                "Reported input includes the cache. Uncached input (U) = reported input − cache read. Cache writes are already included.",
                "Вход включает кеш. Вход вне кеша (U) = вход по источнику − чтение кеша. Запись кеша уже учтена.",
            )
        elif mode == "separate":
            explanation = tr(
                "The source reports cache separately. Uncached input (U) = reported input + cache write. Total input = U + cache read.",
                "Источник учитывает кеш отдельно. Вход вне кеша (U) = вход по источнику + запись кеша. Полный вход = U + чтение кеша.",
            )
        else:
            explanation = tr(
                "Uncached input (U) is unavailable. How this profile counts cached input is unknown.",
                "Вход вне кеша (U) недоступен. Неизвестно, как этот профиль учитывает кеш во входе.",
            )
        reason = accounting["uncached_reason"]
        if reason == "missing_cache_read":
            explanation += tr(
                " U is unavailable because some records omit cache reads.",
                " U недоступен, поскольку не во всех записях указано чтение кеша.",
            )
        if reason == "missing_cache_write":
            explanation += tr(
                " U is unavailable because some records omit cache writes.",
                " U недоступен, поскольку не во всех записях указана запись кеша.",
            )
        explanation = f"<p>{explanation}</p>"
    coverage = [
        tr("Accepted", "Принято"),
        tr("Invalid", "Ошибок"),
        tr("Ignored", "Пропущено"),
        tr("Duplicates", "Повторы"),
        tr("Conflicts", "Конфликты"),
        tr("Unreadable or incompatible files", "Нечитаемые или несовместимые файлы"),
    ]

    def fmt(v):
        return f"{v:,}".replace(",", " " if lang == "ru" else ",")

    count = data["coverage"]["valid"]
    rows = ""
    for label, value, available in metric_rows(data, lang):
        value = tr("Unavailable", "Нет данных") if value is None else fmt(value)
        rows += f"<tr><th scope='row'>{label}</th><td>{value}</td><td>{fmt(available)} / {fmt(count)}</td></tr>"
    stats = "".join(
        f"<div>{k}<br><strong>{fmt(v)}</strong></div>"
        for k, v in zip(coverage, data["coverage"].values(), strict=True)
    )
    warnings = "".join(
        f"<li>{tr(*REASONS[code])} ({fmt(n)})</li>"
        for code, n in data["reasons"].items()
    )
    if warnings:
        warnings = f"<h2>{tr('Why coverage is partial', 'Причины неполного покрытия')}</h2><ul>{warnings}</ul>"
    if data.get("format_hint"):
        warnings += f"<p>{escape(tr(*HINTS[data['source']]))}</p>"
    status, profile, unit, scope, mode = overview(data, lang)
    if not count:
        explanation = tr(
            "<p>Uncached input (U) is unavailable without accepted records.</p>",
            "<p>Без принятых записей вход вне кеша (U) недоступен.</p>",
        )
        rows = f"""<tr><td colspan="3">{tr("No records to total", "Нет записей для расчёта")}</td></tr>"""
    return f"""<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>{title} · AI Black Box</title>
<style>
body{{overflow-wrap:anywhere;margin:auto;max-width:800px;padding:4vw;font:16px/1.5 system-ui;background:#f3f7f7;color:#132d3b}}
header{{padding:18px;background:#132d3b;color:white;border-radius:12px}}header b{{color:#55e6c5}}
nav{{display:flex;gap:1rem;flex-wrap:wrap}}a{{display:inline-block;padding:8px 0;color:#075e61}}
:focus-visible{{outline:3px solid #a74809;outline-offset:3px}}
.scope{{background:white;border-left:4px solid #0b736c;padding:8px 16px;margin:12px 0}}.scope p{{margin:6px 0}}
caption{{font-weight:bold;text-align:left;padding:8px}}
table{{background:white;border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
td,th{{text-align:right;border-bottom:1px solid #cad7db;padding:12px}}th:first-child{{text-align:left}}
section{{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:10px}}div{{background:white;padding:12px;border-radius:8px}}
strong{{font-size:1.4em}}@media(max-width:540px){{td,th{{padding:7px 4px;overflow-wrap:anywhere}}table{{font-size:14px;table-layout:fixed}}}}
</style><header><b>AI Black Box</b> · {status}</header><main>
<h1 id="top" tabindex="-1">{title}</h1>
<nav aria-label="{tr("Report sections", "Разделы отчёта")}"><a href="#metrics">{tr("Metrics", "Метрики")}</a><a href="#coverage">{tr("Coverage", "Покрытие")}</a></nav>
<div class="scope"><b>{escape(profile)}</b><p>{unit}</p><p>{scope}</p><p>{mode}</p></div>
{warnings}{explanation}
<table id="metrics" tabindex="-1"><caption>{tr("Metric coverage across accepted records", "Охват метрик по принятым записям")}</caption><thead><tr><th>{tr("Metric", "Метрика")}</th><th>{tr("Tokens", "Токены")}</th><th>{tr("Records", "Записи")}</th></tr></thead><tbody>{rows}</tbody></table>
<p>{tr("Only complete columns have totals. Native input and cache accounting differ across sources. Do not add the rows.", "Итог показан только при полном покрытии столбца. Источники по-разному учитывают вход и кеш. Строки нельзя складывать.")}</p>
<h2 id="coverage" tabindex="-1">{tr("Coverage", "Покрытие")}</h2><section>{stats}</section>
<p>{tr("All submitted records, without date filters. Project grouping, delegation, context growth and savings are unavailable for this import.", "Все переданные записи без фильтра по датам. Для этого импорта недоступны группировка по проектам, делегирование, рост контекста и оценка экономии.")}</p><a href="#top">{tr("Back to top", "К началу")}</a></main></html>"""


def write_report(dest, html):
    """Publish only closed, complete files. Never replace a racing writer."""
    staged = NamedTemporaryFile(
        dir=dest.parent,
        prefix=".abb-",
        suffix=".tmp",
        mode="w",
        encoding="utf8",
        delete=False,
    )
    path = Path(staged.name)
    try:
        with staged:
            staged.write(html)
            staged.flush()
            os.fsync(staged.fileno())
        if os.name == "nt":
            path.rename(dest)
        else:
            os.link(path, dest)
    finally:
        path.unlink(missing_ok=True)


def run(args):
    from argparse import Namespace

    from .cli import validate_output
    from .scanner import roots

    en = args.lang == "en"
    try:
        data = summarize(args.source, args.input)
        if args.out and data["status"] != "empty":
            if Path(args.out).suffix.lower() not in (".html", ".htm"):
                raise ValueError
            dest = validate_output(
                args.out, args.input + roots(Namespace(home=None, input=None)), False
            )
            write_report(dest, render(data, args.lang))
    except KeyboardInterrupt:
        print("Import interrupted." if en else "Импорт прерван.", file=sys.stderr)
        return 130
    except (ValueError, OSError, RuntimeError):
        print(
            "Choose a new HTML destination outside input folders."
            if en
            else "Выберите новый файл HTML вне папок источников.",
            file=sys.stderr,
        )
        return 5
    print(diagnostic(data, args.lang), file=sys.stderr)
    print(json.dumps(data))
    return {"empty": 4, "partial": 3, "ok": 0}[data["status"]]
