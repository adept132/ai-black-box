"""Score existing synthetic trials offline. Never start a model or query a graph."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from statistics import median

import graph_trial as graph
import paired_trial as paired

SYMBOLS = {"invoice", "discount", "fee", "save", "dispatch"}
INFRA = {"timeout", "cli_failed", "incomplete"}
METRICS = (
    "input",
    "cached_input",
    "uncached",
    "output",
    "cache_pct",
    "ms",
    "failure_ms",
    "elapsed_ms",
    "warm_ms",
    "cold_ms",
    "cold_without_failures_ms",
    "sync_ms",
    "model_calls",
    "tool_calls",
    "commands",
    "command_chars",
    "answer_chars",
    "handoff_chars",
    "symbol_count",
    "retries_or_errors",
)


def spread(values):
    known = [v for v in values if v is not None]
    if not known:
        return {"n": 0}
    return dict(n=len(known), min=min(known), median=median(known), max=max(known))


def evidence(run, task):
    # A shell command may be nested inside a tool call. Keep these counts separate.
    tools = 0
    responses = set()
    with (run / "events.jsonl").open("rb") as stream:
        for line in stream:
            event = json.loads(line)
            if (
                event["type"] == "item.completed"
                and event["item"]["type"] == "tool_call"
            ):
                tools += 1
            if event["type"] == "response.completed":
                rid = event.get("response", {}).get("id")
                if isinstance(rid, str) and rid:
                    responses.add(rid)
    names = None
    if task == "T11":
        handoff = json.loads((run / "answer").read_bytes())["handoff"]
        names = SYMBOLS.intersection(re.findall(r"\b\w+\b", handoff))
    return tools or None, len(responses) or None, names


def measures(row, original, costs, run):
    task = row["task"]
    usage = row["usage"]
    tools, calls, names = evidence(run, task)
    graph_arm = row["arm"] in ("C", "D")
    setup = (
        sum(costs[k] for k in ("setup_ms", "index_ms", "startup_ms"))
        if graph_arm
        else 0
    )
    penalty = original["ms"] if original else 0
    elapsed = row["ms"] + penalty
    warm = elapsed + (costs["query_ms"][task] if graph_arm else 0)
    return dict(
        **usage,
        cache_pct=100 * usage["cached_input"] / usage["input"]
        if usage["input"]
        else None,
        ms=row["ms"],
        failure_ms=penalty,
        elapsed_ms=elapsed,
        warm_ms=warm,
        cold_ms=warm + setup,
        cold_without_failures_ms=warm + setup - penalty,
        sync_ms=costs["sync_ms"] if graph_arm else 0,
        tool_calls=tools,
        model_calls=calls,
        symbol_count=len(names) if names is not None else None,
        **{
            k: row[k]
            for k in (
                "commands",
                "command_chars",
                "answer_chars",
                "handoff_chars",
                "retries_or_errors",
            )
        },
    ), names


def compare(left, right, uniform):
    b, bmetrics, bnames = left
    a, ametrics, anames = right
    result = dict(
        repeat=a["repeat"], retried=bool(a.get("retried") or b.get("retried"))
    )
    if not uniform:
        return dict(result, excluded="settings")
    if a.get("inputs") != b.get("inputs"):
        return dict(result, excluded="inputs")
    if not a["passed"] or not b["passed"]:
        return dict(
            result,
            excluded="failed_attempt",
            wrong_answer_regression=a["passed"] and b["reason"] == "wrong_answer",
        )
    delta = {
        k: bmetrics[k] - ametrics[k]
        if bmetrics[k] is not None and ametrics[k] is not None
        else None
        for k in METRICS
    }
    base = ametrics["uncached"]
    return dict(
        result,
        delta=delta,
        uncached_pct=round(100 * delta["uncached"] / base, 2) if base else None,
        cache_reversal=delta["input"] * delta["uncached"] < 0,
        lost_symbols=len(anames - bnames) if anames is not None else None,
    )


def summarize(pairs):
    valid = [p for p in pairs if "delta" in p]
    return dict(
        pairs=pairs,
        matched=len(valid),
        without_retries=sum(not p["retried"] for p in valid),
        regressions=sum(bool(p.get("wrong_answer_regression")) for p in pairs),
        symbol_losses=sum(bool(p["lost_symbols"]) for p in valid),
        cache_reversals=sum(p["cache_reversal"] for p in valid),
        uncached_pct=spread(p["uncached_pct"] for p in valid),
        initial_uncached_pct=spread(
            p["uncached_pct"] for p in valid if not p["retried"]
        ),
        delta={k: spread(p["delta"][k] for p in valid) for k in METRICS},
    )


def quality(rows):
    return dict(
        planned=len(rows),
        passed=sum(r["passed"] for r in rows),
        failures=dict(Counter(r["reason"] for r in rows if not r["passed"])),
        infrastructure=sum(r["reason"] in INFRA for r in rows),
        failed_ms=sum(r.get("ms", 0) for r in rows if not r["passed"]),
        missing_failed_time=sum("ms" not in r for r in rows if not r["passed"]),
    )


def report(root, kind, retries=None):
    if kind == "paired" and retries is not None:
        raise ValueError("Retries need the graph plan")
    trial = graph.report(root, retries) if kind == "graph" else paired.report(root)
    costs = trial.get("one_time_measurements", {})
    originals = {r["order"]: r for r in trial.get("original_failures", [])}
    final = trial["attempts"]
    first = [originals.get(r["order"], r) for r in final]
    groups = {}
    for r in final:
        original = originals.get(r["order"])
        folder = (retries if original else root) / f"{r['order']:02}"
        data = measures(r, original, costs, folder) if r["passed"] else (None, None)
        groups.setdefault(r["task"], {}).setdefault(r["repeat"], {})[r["arm"]] = (
            r,
            *data,
        )
    tasks = {}
    for task, rounds in groups.items():
        contrasts = graph.CONTRASTS if kind == "graph" else ("BA",)
        pairs = {
            k: summarize(
                [
                    compare(block[k[0]], block[k[1]], trial["uniform_settings"])
                    for block in rounds.values()
                ]
            )
            for k in contrasts
        }
        arms = {}
        for arm in next(iter(rounds.values())):
            runs = [block[arm] for block in rounds.values()]
            arms[arm] = dict(
                first=quality([originals.get(r["order"], r) for r, _, _ in runs]),
                final=quality([r for r, _, _ in runs]),
                metrics={
                    k: spread(m[k] for _, m, _ in runs if m is not None)
                    for k in METRICS
                },
            )
        tasks[task] = dict(arms=arms, comparisons=pairs)
    failures = [
        {k: r.get(k) for k in ("order", "task", "repeat", "arm", "reason", "ms")}
        | {"phase": phase}
        for phase, rows in (
            ("first", first),
            ("retry", [r for r in final if r.get("retried")]),
        )
        for r in rows
        if not r["passed"]
    ]
    return dict(
        schema=1,
        plan=kind,
        uniform_settings=trial["uniform_settings"],
        first=quality(first),
        all_attempts=quality(first + [r for r in final if r.get("retried")]),
        final=quality(final),
        retries=len(originals),
        failures=failures,
        graph_costs_ms=costs,
        tasks=tasks,
        savings=None,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", choices=("graph", "paired"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--retries", type=Path)
    args = parser.parse_args()
    try:
        if not args.root.is_dir() or (args.retries and not args.retries.is_dir()):
            raise ValueError
        result = report(args.root, args.plan, args.retries)
    except (ValueError, OSError, KeyError, TypeError, AttributeError, RecursionError):
        parser.error("Check the plan, trial folders and capture")
    print(json.dumps(result, indent=2))
    return 0 if result["uniform_settings"] and not result["final"]["failures"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
