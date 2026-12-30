"""Render a self-contained, bilingual-by-selection ParcelTown scorecard."""

import argparse
from html import escape
from pathlib import Path

from service_report import aggregate, verify

TASKS = (
    ("Диагностика инцидента", "Incident log"),
    ("Резервирование", "Reservation"),
    ("Цепочка вызовов", "Call chain"),
    ("Порог скидки", "Rebate boundary"),
    ("Ключ хранения", "Storage key"),
    ("Рефакторинг", "Refactor"),
    ("Граничные тесты", "Boundary tests"),
    ("Агрегация времени", "Latency aggregation"),
    ("Поиск политики", "Policy lookup"),
    ("Надбавка", "Surcharge"),
    ("Две правки и передача", "Two edits and handoff"),
    ("Проверка патча", "Patch review"),
)
CSS = """
*{box-sizing:border-box}body{background:#f4f6fa;color:#142743;font:16px/1.5 system-ui;margin:auto;max-width:1040px;padding:clamp(14px,4vw,42px)}
header{font-size:14px;letter-spacing:.07em;color:#45587a}h1{line-height:1.15;font-size:clamp(30px,5vw,48px);margin:.45em 0}
p{max-width:80ch}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(190px,100%),1fr));gap:10px}
article,details{background:white;padding:16px;border-radius:10px;border:1px solid #d6deea}
strong{display:block;font-size:26px;font-variant-numeric:tabular-nums}
details{margin:8px 0;padding:12px}summary{cursor:pointer;font-weight:650}summary:focus-visible{outline:3px solid #2260bd}
span{display:inline-block;padding:2px 7px;background:#edf2fa;border-radius:6px;font-weight:500;margin:3px}
.down{background:#dbf3ed;color:#005545}.up{background:#ffebdc;color:#903517}
div{overflow:auto}table{width:100%;border-collapse:collapse;font-size:14px;font-variant-numeric:tabular-nums}
td,th{text-align:right;white-space:nowrap;padding:8px;border-bottom:1px solid #dce3ee}
td:first-child,th:first-child{text-align:left}small{color:#4a5d78}footer{margin-top:28px}
"""


def render(result, lang):
    def t(ru, en):
        return ru if lang == "ru" else en

    def pct(stat):
        x = stat.get("median")
        if x is None:
            return "—"
        number = f"{x:+.2f}".replace(".", t(",", "."))
        style = "down" if x < 0 else "up" if x > 0 else ""
        return f'<span class="{style}">{number}%</span>'

    def num(x):
        return "—" if x is None else f"{x:,}".replace(",", " ")

    def table(headers, rows):
        head = "".join(f"<th>{escape(x)}</th>" for x in headers)
        body = "".join(
            "<tr>" + "".join(f"<td>{escape(str(x))}</td>" for x in row) + "</tr>"
            for row in rows
        )
        return f'<div tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'

    title = t(
        "Сколько токенов требуют рекомендации?", "How many tokens does advice cost?"
    )
    phase = (
        t("Основная серия", "Main trial")
        if result["phase"] == "main"
        else t("Пилот", "Pilot")
    )
    metrics = dict(
        uncached=t("Вне кеша", "Uncached"),
        input=t("Весь вход", "Total input"),
        output=t("Выход", "Output"),
        ms=t("Время", "Time"),
    )
    arms = result["arms"]
    changes = result["changes_pct"]
    parts = [
        f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ParcelTown · {phase}</title><style>{CSS}</style><body><header>AI BLACK BOX / ParcelTown · {phase}</header><main><h1>{title}</h1>',
        t(
            "<p>A решает задачу по исходному заданию. B получает ещё одну рекомендацию. Сравниваем пары решений одного задания на одинаковых копиях синтетического проекта. Минус означает снижение.</p>",
            "<p>A receives the original task. B gets one extra recommendation. We compare paired solutions on identical copies of a synthetic project. Negative means lower.</p>",
        ),
        "<section>",
    ]
    for key, label in metrics.items():
        stat = changes[key]
        parts.append(
            f"<article>{label}<strong>{pct(stat)}</strong><small>{t('Медиана', 'Median')} · n = {stat['n']}</small></article>"
        )
    parts.append(
        "</section><h2>" + t("Качество и расход", "Quality and usage") + "</h2>"
    )
    parts.append(
        table(
            [
                t("Режим", "Arm"),
                t("Пройдено", "Passed"),
                t("Сбои CLI", "CLI failures"),
                t("Сбои проверки", "Grader errors"),
                metrics["input"],
                metrics["uncached"],
                metrics["output"],
            ],
            (
                [
                    arm,
                    f"{x['passed']}/{x['attempts']}",
                    x["failed_cli"],
                    x["failed_grader"],
                    *[
                        num(x["known_usage"][k])
                        for k in ("input", "uncached", "output")
                    ],
                ]
                for arm, x in arms.items()
            ),
        )
    )
    parts.append(
        f"<p>{t('Регрессии', 'Regressions')} {result['regressions']} · {t('Улучшения', 'Improvements')} {result['improvements']} · {t('Успешные пары', 'Successful pairs')} {result['usable']}/{len(result['pairs'])}</p>"
    )
    parts.append(
        t(
            "<p>В таблице учтены все известные расходы, включая неудачи. Медианы выше рассчитаны только для пар с двумя успешными решениями и ненулевой базой. Время включает переподключения.</p><h2>Задачи</h2>",
            "<p>Totals include all known usage, including failures. Medians above only cover pairs with two passing solutions and a nonzero baseline. Time includes reconnections.</p><h2>Tasks</h2>",
        )
    )
    missing = sum(x["usage"] is None for x in result["per_attempt"])
    if missing:
        parts.append(
            f"<p>{t('Попытки без данных о токенах', 'Attempts missing token counts')} · {missing}. {t('Суммы неполные.', 'Totals are incomplete.')}</p>"
        )
    if any(
        x["task"] == "T07" and x["status"] == "scope" for x in result["per_attempt"]
    ):
        parts.append(
            t(
                "<p>T07 требует нового файла. Отклонение до тестов может отражать отказ в доступе у проверяющего. Качество таких решений неизвестно.</p>",
                "<p>T07 requires a separate file. Rejection before testing may reflect denied grader access. Quality of those solutions is unknown.</p>",
            )
        )
    labels = dict(
        passed=t("Пройдено", "Passed"),
        scope=t("До тестов", "Pre-test rejection"),
        incomplete=t("Неполно", "Incomplete"),
        tests=t("Тесты", "Tests"),
        hidden=t("Скрытые тесты", "Hidden tests"),
        grader_error=t("Сбой проверки", "Grader error"),
        timeout=t("Тайм-аут", "Timeout"),
        cli_failure=t("Сбой CLI", "CLI error"),
    )
    for task, stats in result["per_task"].items():
        name = t(*TASKS[int(task[1:]) - 1])
        parts.append(
            f"<details><summary>{escape(task)} · {name} · {metrics['uncached']} {pct(stats['uncached'])} · {metrics['input']} {pct(stats['input'])}</summary>"
        )
        rows = []
        for x in result["per_attempt"]:
            if x["task"] == task:
                usage = x["usage"] or {}
                rows.append(
                    [
                        str(x["round"]) + x["arm"],
                        labels[x["status"]],
                        *[num(usage.get(k)) for k in ("uncached", "input", "output")],
                        round(x["ms"] / 1000, 1),
                        x["commands"],
                        num(x["chars"]),
                    ]
                )
        parts.append(
            table(
                [
                    t("Пара", "Pair"),
                    t("Итог", "Result"),
                    *list(metrics.values())[:3],
                    t("Сек.", "Sec."),
                    t("Команды", "Commands"),
                    t("Знаки вывода", "Output chars"),
                ],
                rows,
            )
            + "</details>"
        )
    parts.append(
        t(
            "<footer>Пороги для B — вне кеша −15% или ниже, общий вход −10% или ниже, время до +10%, без снижения успешности и новых регрессий. Сохранность диагностики отдельно не измерена. Тесты ограничивают форму правок. T11 выполнена одним агентом. Результаты нельзя переносить на стоимость или другие проекты.</footer>",
            "<footer>Targets for B are at least 15% lower uncached input, 10% lower total input, at most 10% more time, no lower pass rate and no new regressions. Diagnostic retention was unmeasured. Tests restrict edit form. T11 used one agent. Results do not establish monetary savings or benefits on other projects.</footer>",
        )
    )
    return "\n".join(parts) + "</main></body></html>\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("phase", choices=("pilot", "main"))
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = aggregate(verify(args.root, args.phase), args.phase)
    for lang in ("ru", "en"):
        Path(f"{args.destination}.{lang}.html").write_text(
            render(result, lang), encoding="utf8"
        )
