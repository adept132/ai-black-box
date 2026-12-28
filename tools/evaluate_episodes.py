"""Evaluate labelled scenarios, or inspect a local numeric scan report."""

import argparse
import json
from pathlib import Path

from ai_black_box.analytics import _output_key
from ai_black_box.episodes import RULES, VERSION, analyze

# Each label represents the intent of the synthetic scenario, independent of
# the metadata visible to the detector. Each case tests one rule on one task.
CASES = {
    "long_task": [
        ("continuous_review", True, [0] * 10, 200000),
        ("long_build", True, [0] * 13, 180000),
        ("sparse_reasoning", True, [0] * 7, 300000),
        ("short_edit", False, [0] * 10, 199999),
        ("idle_breaks", False, [0] * 10, 600000),
        ("scheduled_polling", False, [0] * 11, 180000),
    ],
    "tool_cycle": [
        ("same_log", True, [0, 9000, 9000, 9000]),
        ("repeated_dump", True, [0, 8000, 8000, 8000, 8000]),
        ("changing_banner", True, [0, 9200, 9201, 9202]),
        ("useful_pages", False, [0, 9000, 9000, 9000]),
        ("retry_after_error", False, [0, 9000, 9000, 200]),
        ("small_results", False, [0, 7999, 7999, 7999]),
    ],
    "sibling_overlap": [
        ("same_audit", True, [0, 8100, 8200, 8300], [0, 8100, 8200, 8300], 1000),
        ("shared_inventory", True, [0, 8900, 8000, 8200], [0, 8900, 8000, 8200], 0),
        ("same_work_new_header", True, [0, 8100, 8200, 8300], [0, 8100, 8201, 8300], 0),
        (
            "independent_shards",
            False,
            [0, 8100, 8200, 8300],
            [0, 8100, 8200, 8300],
            1000,
        ),
        ("handover", False, [0, 8100, 8200, 8300], [0, 8100, 8200, 8300], 20000),
        ("different_work", False, [0, 8100, 8200, 8300], [0, 9100, 9200, 9300], 0),
    ],
}


# Additional boundary and counterexample cases for the frozen v1 rules.
# Keep the original 18-case baseline independently reproducible.
CHALLENGE = {
    "long_task": [
        ("sustained_debugging", True, [0] * 16, 120000),
        ("few_slow_steps", True, [0] * 9, 240000),
        ("waiting_for_pipeline", False, [0] * 13, 150000),
        ("brief_interaction", False, [0] * 15, 60000),
    ],
    "tool_cycle": [
        ("repeated_trace", True, [0, 19111, 19111, 19111]),
        ("loop_with_counter", True, [0, 15400, 15401, 15402, 15403]),
        ("retry_fixed_error_buffer", False, [0, 8192, 8192, 8192]),
        ("useful_paged_read", False, [0, 8192, 8192, 8192, 273]),
    ],
    "sibling_overlap": [
        ("shared_search", True, [0, 17000, 9100, 8030], [0, 17000, 9100, 8030], 19999),
        (
            "same_files_reordered",
            True,
            [0, 17000, 9100, 8030],
            [0, 9100, 17000, 8030],
            100,
        ),
        (
            "distinct_modules_same_template",
            False,
            [0, 9180, 9100, 8030],
            [0, 9180, 9100, 8030],
            5000,
        ),
        (
            "nonoverlapping_jobs",
            False,
            [0, 8800, 8900, 9000],
            [0, 8800, 8900, 9000],
            30000,
        ),
    ],
}


def fixture(rule, sizes, *args):
    groups = [dict(log_alias="L001", parent=None, orphan=False)]
    calls = []
    step = args[0] if rule == "long_task" else 10000

    def add(stream, values, offset):
        if stream != "L001":
            groups.append(dict(log_alias=stream, parent="L001", orphan=False))
        for i, size in enumerate(values):
            calls.append(
                dict(
                    project_alias="P01",
                    group_alias="G01",
                    task_alias="T1",
                    log_alias=stream,
                    call_index=i + 1,
                    uncached=1000,
                    tool_chars=size,
                    timestamp_ms=i * step + offset,
                    gap_ms=step if i else None,
                    new_turn=False if i else None,
                    compacted=False,
                    has_image=False,
                )
            )

    if rule == "sibling_overlap":
        add("L002", sizes, 0)
        add("L003", args[0], args[1])
    else:
        add("L001", sizes, 0)
    return dict(calls=calls, groups=groups, warnings=[])


# Identical lengths alone do not specify content. These are explicit
# assumptions for a paired synthetic comparison, not independent labels.
PAIRED = {rule: CASES[rule] + CHALLENGE[rule] for rule in RULES}
PAIRED["tool_cycle"] += [
    ("interleaved_trace", True, [0, 2048, 700, 2048, 600, 2048]),
    ("unchanged_health_check", False, [0, 4096, 4096, 4096]),
]
PAIRED["sibling_overlap"] += [
    ("duplicate_inspection", True, [0, 1400, 1600], [0, 1400, 1600], 1000),
    ("shared_prerequisites", False, [0, 1400, 1600], [0, 1400, 1600], 1000),
]


def synthetic_keys(name, report):
    keys = {}
    for row in report["calls"]:
        index, stream, size = row["call_index"], row["log_alias"], row["tool_chars"]
        if size < 512:
            continue
        char = "a"
        if name in {"useful_pages", "useful_paged_read"}:
            char = chr(65 + index)
        elif name in {"independent_shards", "distinct_modules_same_template"}:
            char = stream[-1]
        body = char * size
        if name in {"retry_after_error", "retry_fixed_error_buffer"}:
            body = "Process exited with code 1\nOutput:\n" + body
        key = _output_key(body, size, b"synthetic")
        if key:
            keys[stream, index] = key
    return keys


def evaluate(cases=CASES, *, content=False):
    metrics = {}
    results = []
    for rule in RULES:
        counts = dict(tp=0, fp=0, tn=0, fn=0)
        for name, expected, *spec in cases[rule]:
            report = fixture(rule, *spec)
            keys = synthetic_keys(name, report) if content else None
            hits = analyze(report, keys=keys)["episodes"]
            actual = any(hit["rule"] == rule for hit in hits)
            counts[("t" if actual == expected else "f") + ("p" if actual else "n")] += 1
            results.append(
                dict(
                    case=name,
                    rule=rule,
                    expected=expected,
                    actual=actual,
                    evidence=hits,
                )
            )
        metrics[rule] = dict(
            **counts,
            false_positive_rate=counts["fp"] / (counts["fp"] + counts["tn"]),
            false_negative_rate=counts["fn"] / (counts["fn"] + counts["tp"]),
        )
    return dict(version=2 if content else VERSION, metrics=metrics, cases=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--challenge", action="store_true", help="Run the additional 0.4.0 cases"
    )
    group.add_argument(
        "--paired",
        action="store_true",
        help="Compare length and content rules on matched synthetic cases",
    )
    group.add_argument(
        "--report", type=Path, help="Length-only v1 replay of local schema 2 JSON"
    )
    args = parser.parse_args()
    if args.paired:
        result = dict(length=evaluate(PAIRED), content=evaluate(PAIRED, content=True))
    elif args.report:
        try:
            data = json.loads(args.report.read_bytes())
            if data["schema_version"] != 2:
                parser.error("Expected schema 2")
            result = analyze(data)
        except (ValueError, KeyError, TypeError, OSError):
            parser.error("Cannot read numeric scan report")
    else:
        result = evaluate(CHALLENGE if args.challenge else CASES)
    print(json.dumps(result, indent=2))
