"""Render a local, aggregate-only report for a trim-output observation."""

import argparse
import json
import sys
from pathlib import Path

from ai_black_box.actions import WEEK


def require(ok):
    if not ok:
        raise ValueError("Inconsistent evidence")


def number(x, maximum=2**53 - 1):
    require(type(x) in (int, float) and 0 <= x <= maximum)
    return x


def count(x):
    require(type(x) is int)
    return number(x)


def window(row):
    result = {
        k: count(row[k]) for k in ("tasks", "eligible", "large", "excluded_tasks")
    }
    require(result["large"] <= result["eligible"])
    for k in ("median_u", "median_output", "child_share"):
        val = row[k]
        result[k] = (
            None if val is None else number(val, 1 if k == "child_share" else 2**53 - 1)
        )
    result["coverage"] = number(row["coverage"], 1)
    result["partial"] = row["partial"] is not False
    return result


def evidence(replay, check):
    require(replay["schema"] == 1)
    metrics = {
        k: count(replay[k])
        for k in (
            "tasks",
            "eligible",
            "transitions",
            "original",
            "kept",
            "strict",
            "guarded",
        )
    }
    for k in (
        "refs",
        "retained",
        "prefix",
        "wins",
        "ties",
        "losses",
        "shortened",
        "unchanged",
        "no_reference",
        "missed_outputs",
        "strict_shortened",
    ):
        metrics[k] = count(replay.get(k, 0))
    metrics["control_differences"] = count(replay["control_differences"])
    if "control_compaction_zero" in replay:
        zeros = count(replay["control_compaction_zero"])
        require(zeros <= metrics["control_differences"])
        metrics["control_compaction_zero"] = zeros
    r = metrics
    require(0 < r["kept"] <= r["guarded"] <= r["strict"] <= r["original"])
    require(max(r["retained"], r["prefix"]) <= r["refs"] <= r["original"])
    require(r["wins"] + r["ties"] + r["losses"] == r["shortened"])
    require(
        r["shortened"]
        == r["no_reference"] + r["missed_outputs"] + r["strict_shortened"]
    )
    d = check["data"]
    require(
        d["action"] == "trim-output"
        and d["project_sessions"] is True
        and d["manual"] is False
    )
    require(count(d["due"]) - count(d["start"]) == WEEK)
    require(d["rule_verified"] is True)
    a, b = window(d["before"]), window(d["after"])
    require(
        (a["tasks"], a["eligible"], a["large"])
        == (r["tasks"], r["eligible"], r["transitions"])
    )
    status = check["status"]
    q = d["quality"]
    require(q in ("unknown", "same", "better", "worse"))
    remaining = count(d["remaining_ms"])
    require(remaining <= WEEK)
    if remaining:
        require(status == "observing" and d["status"] == "active")
        return metrics, a, None, "pending", "unknown"
    require(d["status"] == "finished")
    if status in ("insufficient", "incomparable", "quality_warning"):
        return metrics, a, b, status, q
    require(status in ("increased", "unchanged", "decreased"))
    require(not d["reasons"] and not check["warnings"] and q != "worse")
    require(
        all(
            not w["partial"]
            and min(w["eligible"], w["tasks"]) >= 10
            and w["median_u"] is not None
            for w in (a, b)
        )
    )
    require(abs(a["coverage"] - b["coverage"]) <= 0.10000001)
    require(max(a["tasks"], b["tasks"]) <= 2 * min(a["tasks"], b["tasks"]))
    for k in ("models_pp", "sizes_pp"):
        number(d[k], 25)
    diff = b["large"] * a["eligible"] - a["large"] * b["eligible"]
    require(
        status
        == ("increased" if diff > 0 else "decreased" if diff < 0 else "unchanged")
    )
    return metrics, a, b, "review" if q == "unknown" else status, q


def render(replay, check, lang):
    r, a, b, state, q = evidence(replay, check)
    ru = lang == "ru"

    def t(left, right):
        return left if ru else right

    def fmt(n):
        if n is None:
            return "—"
        x = f"{n:,.2f}".rstrip("0").rstrip(".")
        return x.replace(",", "\u202f").replace(".", ",") if ru else x

    def pct(x, y):
        return fmt(100 * x / y) + "%" if y else "—"

    labels = {
        "pending": t("Наблюдение продолжается", "Observation in progress"),
        "review": t("Нужна оценка качества", "Quality review pending"),
        "quality_warning": t("Качество ухудшилось", "Quality declined"),
        "insufficient": t("Мало данных", "Insufficient data"),
        "incomparable": t("Выборки несопоставимы", "Incomparable samples"),
        "increased": t("Доля крупных выводов выросла", "Large-output share increased"),
        "unchanged": t(
            "Доля крупных выводов не изменилась", "Large-output share unchanged"
        ),
        "decreased": t(
            "Доля крупных выводов снизилась", "Large-output share decreased"
        ),
    }
    quality = {
        "unknown": t("ещё не оценено", "unrated"),
        "same": t("без изменений", "unchanged"),
        "worse": t("хуже", "worse"),
        "better": t("лучше", "better"),
    }
    title = t("Проверка фильтрации вывода", "Testing output filtering")
    rows = []

    def row(label, fn):
        rows.append(
            f"<tr><th>{label}</th><td>{fn(a)}</td><td>{fn(b) if b else '—'}</td></tr>"
        )

    row(
        t("Доля крупных выводов", "Large-output share"),
        lambda w: pct(w["large"], w["eligible"]),
    )
    for key, label in (
        ("large", t("Крупных выводов", "Large outputs")),
        ("eligible", t("Переходов", "Transitions")),
        ("tasks", t("Задач", "Tasks")),
        ("excluded_tasks", t("Исключено задач", "Excluded tasks")),
        ("median_u", t("Вход вне кеша¹", "Uncached input¹")),
        ("median_output", t("Выход¹", "Output¹")),
    ):
        row(label, lambda w, k=key: fmt(w[k]))
    row(
        t("Доля субагентов", "Child share"),
        lambda w: pct(w["child_share"], 1) if w["child_share"] is not None else "—",
    )
    row(t("Файлы прочитаны", "Files read"), lambda w: pct(w["coverage"], 1))
    bars = []
    for key, label in (
        ("original", t("Полный текст", "Full text")),
        ("kept", t("По ключевым словам", "Keyword filter")),
        ("guarded", t("Возврат при потере", "Restore on loss")),
        ("strict", t("Строгий режим", "Strict mode")),
    ):
        size = r[key]
        reduction = (
            ""
            if size == r["original"]
            else " · −" + pct(r["original"] - size, r["original"])
        )
        bars.append(
            f'<div class="bar"><b>{label}</b><span>{fmt(size)}{reduction}</span></div><meter min="0" max="{r["original"]}" value="{size}"></meter>'
        )
    split = ""
    if "control_compaction_zero" in r:
        zero = r["control_compaction_zero"]
        other = r["control_differences"] - zero
        split = t(
            f"Нулевых после сжатия при неизменном итоге — {fmt(zero)}, прочих — {fmt(other)}.",
            f"Zeros after compaction with unchanged totals — {fmt(zero)}, other mismatches — {fmt(other)}.",
        )
    return f"""<!doctype html><html lang="{"ru" if ru else "en"}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>
*{{box-sizing:border-box}}body{{background:#f5f5ee;color:#143432;font:16px/1.55 system-ui;max-width:1150px;margin:auto;padding:4vw}}header{{border-top:5px solid #196259;padding-top:14px;font:700 14px monospace}}h1{{font-size:clamp(29px,4vw,50px);line-height:1.1}}main{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}section{{background:white;padding:clamp(14px,2vw,26px);border:1px solid #d1ded8;border-radius:12px}}h2{{margin:0;font-size:21px}}table{{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}}td,th{{text-align:right;border-bottom:1px solid #dae2de;padding:6px 0}}th:first-child{{text-align:left;font-weight:500}}.bar{{display:flex;justify-content:space-between;flex-wrap:wrap;gap:6px;margin-top:16px}}meter{{width:100%;height:16px;accent-color:#18716c}}meter::-webkit-meter-optimum-value{{background:#18716c}}aside{{background:#fff0d7;color:#653c14;padding:12px;margin:16px 0}}summary{{cursor:pointer;font-weight:650}}footer{{margin-top:18px}}@media(max-width:850px){{main{{grid-template-columns:1fr}}}}@media(max-width:420px){{body{{font-size:14px}}}}
</style><header>AI BLACK BOX / 0.10.3</header><h1>{title}</h1><main>
<section><h2>01 · {t("Проверка на истории", "Offline replay")}</h2>
<p>{t("Объём текста в символах. Полосы показывают, сколько осталось после отбора строк.", "Characters before and after line selection.")}</p>{"".join(bars)}
<aside>{t("Строк диагностики у фильтра", "Diagnostic lines retained")} <b>{r["retained"]} / {r["refs"]}</b> · {t("При обрезании до того же размера", "Equal-length prefix")} <b>{r["prefix"]} / {r["refs"]}</b></aside>
<p>{t("По сравнению с обрезанием фильтр сохранил больше / столько же / меньше строк диагностики", "Outputs with more, equal and fewer retained lines than the prefix")} — {fmt(r["wins"])} / {fmt(r["ties"])} / {fmt(r["losses"])}.</p>
<p>{t("Сокращённые ответы без контрольных строк", "Shortened without reference lines")} — {fmt(r["no_reference"])}. {t("Ответы с потерей контрольных строк", "With losses")} — {fmt(r["missed_outputs"])}. {t("Сокращено в строгом режиме", "Shortened in strict mode")} — {fmt(r["strict_shortened"])}.</p></section>
<section><h2>02 · {labels[state]}</h2><p>{t("Два окна по 168 часов. Качество по отзыву владельца", "Two 168-hour windows. Owner review")} — {quality[q]}.</p>
<table><thead><tr><th>{t("Показатель", "Metric")}</th><th>{t("До", "Before")}</th><th>{t("После", "After")}</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
<p>¹ {t("Медиана токенов на задачу. Прочерк означает отсутствие итогового значения.", "Median tokens per task. Dashes indicate unavailable final values.")}</p></section></main>
<footer><details open><summary>{t("Методика и ограничения", "Method and limitations")}</summary>
<p>{t("Один проект. Порог — 8 000 символов. При совпадении ключевых слов отбираются целые строки с контекстом в пределах 20% текста. При потере распознанной строки возвращается полный вывод. Строгий режим сохраняет его и при отсутствии контрольных строк. Эти два варианта проверены после первого расчёта на тех же данных.", "One project. Threshold of 8,000 characters. Keyword hits and adjacent lines fit a 20% budget. Restore full output on missing a diagnostic. Strict mode also restores it without reference lines. Both variants were evaluated after the initial run on the same data.")}</p>
<p>{t("Расхождения со вспомогательным счётчиком за исходную неделю", "Auxiliary counter mismatches during the baseline week")} — {fmt(r["control_differences"])}. {split} {t("В расчёте используются записи token_usage_record.", "Calculations use token_usage_record events.")}</p>
<p>{t("Шаблоны не выявляют все ошибки. Число символов не измеряет расход токенов. Повтор на истории не меняет работу агента. Сравнение недель само по себе не устанавливает причину изменений.", "Patterns can miss errors. Character counts cannot establish token savings. Replay does not affect agent behaviour. Weekly comparisons alone cannot establish causation.")}</p></details></footer></html>"""


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("replay", type=Path)
    p.add_argument("check", type=Path)
    p.add_argument("--lang", choices=["en", "ru"], default="en")
    args = p.parse_args()
    try:
        html = render(
            json.loads(args.replay.read_bytes()),
            json.loads(args.check.read_bytes()),
            args.lang,
        )
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OSError,
        OverflowError,
        RecursionError,
    ):
        p.error("Check the replay and observation inputs")
    sys.stdout.buffer.write(html.encode("utf8"))


if __name__ == "__main__":
    main()
