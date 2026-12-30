"""Cross-check exported aggregates without reading source logs or trusting their totals."""

import json
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import StatisticsError, correlation

from .growth import EXCLUSIONS
from .replay import number, validated_rows
from .scanner import ERRORS

FIELDS = ("input", "cached", "uncached", "output", "reasoning")
SIGNALS = (
    "files_seen",
    "files_read",
    *ERRORS,
    "rejected_outside",
    "unsupported_outside",
    "rejected_inside",
    "rejected_unknown",
    "unsupported_inside",
    "unsupported_unknown",
    "unknown_events",
    "control_difference",
    "control_compaction_zero",
    "control_unexplained",
)


def share(part, whole):
    return round(part / whole, 6) if whole else None


def rank_link(rows, column):
    """Spearman correlation with average ranks for ties, null for constant samples."""
    if len(rows) < 2:
        return None

    def ranks(index):
        values = [row[index] for row in rows]
        counts = Counter(values)
        positions = {}
        start = 0
        for value in sorted(counts):
            positions[value] = start + (counts[value] - 1) / 2
            start += counts[value]
        return [positions[x] for x in values]

    try:
        return round(correlation(ranks(column), ranks(2)), 6)
    except StatisticsError:
        return None


def associations(rows):
    return dict(
        pairs=len(rows),
        current_chars=rank_link(rows, 0),
        prior_chars=rank_link(rows, 1),
    )


def audit(data):
    if number(data["schema_version"]) != 2 or number(data["growth_version"]) != 1:
        raise ValueError
    calls = data["calls"]
    if not isinstance(calls, list):
        raise ValueError
    # Reuse stream and eligibility validation only. Recompute all figures below.
    totals = dict.fromkeys(FIELDS, 0)
    totals.update(calls=len(calls), child_uncached=0)
    tasks = set()
    usage = {key: dict(calls=0, uncached=0) for key in ("eligible", *EXCLUSIONS)}
    observed = dict(
        pairs=0,
        positive=0,
        growth=0,
        with_tool=0,
        delta_input=0,
        delta_cached=0,
        delta_uncached=0,
    )
    samples = {False: [], True: []}
    previous = None
    for row, *_ in validated_rows(calls):
        for key in FIELDS:
            totals[key] += number(row[key])
        if type(row["child"]) is not bool:
            raise ValueError
        if row["child"]:
            totals["child_uncached"] += row["uncached"]
        task = row["task_alias"]
        if task is not None:
            if not re.fullmatch(r"T[1-9][0-9]*", task):
                raise ValueError
            tasks.add(task)
        bucket = row["growth"]["reason"] or "eligible"
        usage[bucket]["calls"] += 1
        usage[bucket]["uncached"] += row["uncached"]
        if bucket == "eligible":
            observed["pairs"] += 1
            for key in ("input", "cached", "uncached"):
                observed["delta_" + key] += row[key] - previous[key]
            delta = row["input"] - previous["input"]
            samples[row["child"]].append(
                (row["tool_chars"], previous["tool_chars"], delta)
            )
            gain = max(0, delta)
            observed["growth"] += gain
            observed["positive"] += int(gain > 0)
            if row["tool_chars"]:
                observed["with_tool"] += gain
        previous = row
    totals["root_turns"] = len(tasks)
    for total in totals.values():
        number(total)
    differences = []

    def compare(section, computed, stored):
        for key, value in computed.items():
            if type(stored[key]) is not int or stored[key] != value:
                differences.append(f"{section}.{key}")

    compare("totals", totals, data["totals"])
    growth = data["context_growth"]
    compare("observed", observed, growth["observed"])
    for key, values in usage.items():
        compare("usage." + key, values, growth["usage"][key])
    coverage = data["coverage"]
    if not isinstance(coverage, dict):
        raise ValueError
    warnings = data.get("warnings")
    if warnings is not None and not isinstance(warnings, list):
        raise ValueError
    return dict(
        reported_partial="partial" in warnings if warnings is not None else None,
        status="mismatch" if differences else "consistent" if calls else "empty",
        differences=differences,
        totals=totals,
        observed=observed,
        usage=usage,
        shares=dict(
            child_uncached=share(totals["child_uncached"], totals["uncached"]),
            eligible_calls=share(observed["pairs"], len(calls)),
            eligible_uncached=share(usage["eligible"]["uncached"], totals["uncached"]),
            growth_with_tool=share(observed["with_tool"], observed["growth"]),
        ),
        reported_coverage={
            key: number(coverage[key]) for key in SIGNALS if key in coverage
        },
        growth_spearman=dict(
            all=associations(samples[False] + samples[True]),
            root=associations(samples[False]),
            child=associations(samples[True]),
        ),
        savings=None,
    )


def run(path, lang):
    try:
        result = audit(json.loads(Path(path).read_bytes()))
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
        OverflowError,
    ):
        print(
            "Invalid or unsupported numeric report."
            if lang == "en"
            else "Неверный или неподдерживаемый числовой отчёт.",
            file=sys.stderr,
        )
        return 2
    result["scope"] = (
        "Exported rows only. Coverage and pair selection come from the snapshot. Tool presence does not establish cause or savings."
        if lang == "en"
        else "Сверены только строки экспорта. Охват и отбор пар взяты из снимка. Присутствие вывода инструмента не доказывает причину роста или экономию."
    )
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "consistent" else 3
