"""Export aggregate-only service experiment results from completed local runs."""

import argparse
import json
from pathlib import Path
from statistics import median

from service_analysis import ADVICE, compare, pilot_ready, rows, spread
from service_fixture import trial_prompt
from service_trials import read_events, sha

KEYS = ("input", "uncached", "cached_input", "output", "ms", "commands", "chars")


def require(ok):
    if not ok:
        raise ValueError("Inconsistent trial records")


def verify(root, phase):
    data = rows(root, phase)
    for index, row in enumerate(data, 1):
        run = root / phase / f"{index:02}"
        meta = json.loads((run / "started.json").read_bytes())
        require(all(row[k] == v for k, v in meta.items()))
        task = row["task"]
        instruction = trial_prompt(task, row["settings"].get("protocol", 1)) + (
            "\n" + ADVICE[task] if row["arm"] == "B" else ""
        )
        require(row["instruction"] == sha(instruction.encode()))
        require(row["seed"] == row["repeat"] + (20 if phase == "main" else 0))
        require(type(row["passed"]) is bool and type(row["infrastructure"]) is bool)
        require(type(row["ms"]) is int and row["ms"] >= 0)
        if row["infrastructure"]:
            require(not row["passed"])
            continue
        live = read_events(run / "events.jsonl")
        require(row["exit"] == 0 and all(live[k] == row[k] for k in live))
        require(
            row["passed"]
            == bool(
                row["scope"]
                and row["complete"]
                and row["public"] == 160
                and row["expected"] > 0
                and row["hidden"] == row["expected"]
            )
        )
    return data


def value(row, key):
    return row["usage"][key] if key in row["usage"] else row[key]


def aggregate(data, phase):
    result = compare(data)
    result["phase"] = phase
    valid = [p for p in result["pairs"] if "change" in p]
    for p in valid:
        p["change"] = {
            k: round(x, 4) if x is not None else None for k, x in p["change"].items()
        }
    result["per_task"] = {}
    for task in sorted({x["task"] for x in data}):
        taskset = [p for p in valid if p["task"] == task]
        result["per_task"][task] = {
            k: spread(p["change"][k] for p in taskset) for k in KEYS
        }
    result["by_order"] = {
        order: spread(p["change"]["uncached"] for p in valid if p["order"] == order)
        for order in ("AB", "BA")
    }
    result["uncached_lower"] = sum((p["change"]["uncached"] or 0) < 0 for p in valid)
    result["cache_reversals"] = sum(
        (p["change"]["uncached"] or 0) * (p["change"]["input"] or 0) < 0 for p in valid
    )
    result["per_attempt"] = []
    for i, x in enumerate(data, 1):
        status = (
            "grader_error"
            if x.get("grader_error")
            else ("timeout" if x["exit"] == 124 else "cli_failure")
            if x["infrastructure"]
            else (
                "passed"
                if x["passed"]
                else "scope"
                if not x["scope"]
                else "incomplete"
                if not x["complete"]
                else "tests"
                if x["public"] != 160
                else "hidden"
            )
        )
        result["per_attempt"].append(
            dict(
                order=i,
                task=x["task"],
                round=x["repeat"],
                arm=x["arm"],
                status=status,
                ms=x["ms"],
                usage={k: x["usage"][k] for k in KEYS[:4]} if x["usage"] else None,
                **{
                    k: x.get(k)
                    for k in (
                        "errors",
                        "commands",
                        "chars",
                        "public",
                        "hidden",
                        "expected",
                    )
                },
            )
        )
    for arm in "AB":
        sample = [x for x in data if x["arm"] == arm and x["usage"]]
        result["arms"][arm]["known_usage"] = {
            k: sum(value(x, k) for x in sample) for k in KEYS[:4]
        }
    if phase == "pilot":
        result["pilot_ready"] = pilot_ready(result)

    def threshold(k, limit):
        values = [p["change"][k] for p in valid if p["change"][k] is not None]
        return (
            median(values) <= limit
            if values and len(values) == len(result["pairs"])
            else None
        )

    result["criteria"] = dict(
        uncached=threshold("uncached", -15),
        total_input=threshold("input", -10),
        duration=threshold("ms", 10),
        success=result["arms"]["B"]["passed"] >= result["arms"]["A"]["passed"],
        no_regressions=not result["regressions"]
        if not result["infrastructure_pairs"]
        else None,
        diagnostic_retention=None,
    )
    return result


def markdown(result):
    def display(val):
        return "—" if val is None else f"{val:+.2f}%"

    def line(scope, metrics):
        return (
            "| "
            + scope
            + " | "
            + str(metrics["uncached"]["n"])
            + " | "
            + " | ".join(display(metrics[k].get("median")) for k in KEYS)
            + " |"
        )

    a, b = result["arms"].values()
    lines = [
        "# ParcelTown · " + result["phase"],
        "",
        f"Passed / Пройдено · A {a['passed']}/{a['attempts']} · B {b['passed']}/{b['attempts']}",
        f"Grader errors / Сбои проверки · A {a['failed_grader']} · B {b['failed_grader']}",
        f"CLI failures / Сбои · A {a['failed_cli']} · B {b['failed_cli']}",
        f"Regressions / Регрессии · {result['regressions']} · Improvements / Улучшения · {result['improvements']}",
        "",
        "Median paired changes B vs A, successful pairs only. Negative means lower. / Медианы парных изменений B к A только по успешно решённым парам. Минус означает снижение.",
        "",
        "| Task | n | Input | Uncached | Cached | Output | Time | Commands | Characters |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        line("All", result["changes_pct"]),
    ]
    lines.extend(line(t, v) for t, v in result["per_task"].items())
    lines += ["", "| Order | n | Median uncached |", "|---|---:|---:|"]
    for order, d in result["by_order"].items():
        lines.append(f"| {order} | {d['n']} | {display(d.get('median'))} |")
    lines += [
        "",
        "| # | Task | Round | Arm | Result | Input | Uncached | Output | ms | Commands | CLI errors |",
        "|---:|---|---:|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for x in result["per_attempt"]:
        info = {**x, **(x["usage"] or {})}
        lines.append(
            "| "
            + " | ".join(
                str(info.get(k)) if info.get(k) is not None else "—"
                for k in (
                    "order",
                    "task",
                    "round",
                    "arm",
                    "status",
                    "input",
                    "uncached",
                    "output",
                    "ms",
                    "commands",
                    "errors",
                )
            )
            + " |"
        )
    lines += [
        "",
        "CLI errors may include recovered connections. No direct measure of diagnostic retention or monetary savings. Synthetic tasks do not establish results on real projects.",
        "Ошибки CLI включают восстановленные соединения. Сохранение диагностических строк и денежная экономия не измерялись. Синтетическая серия не подтверждает эффект на рабочем проекте.",
    ]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("phase", choices=["pilot", "main"])
    parser.add_argument("--markdown", action="store_true")
    args = parser.parse_args()
    try:
        report = aggregate(verify(args.root, args.phase), args.phase)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        parser.error("Incomplete or inconsistent trial")
    print(markdown(report) if args.markdown else json.dumps(report, indent=2))
