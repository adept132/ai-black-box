"""Fixed synthetic holdout for context attribution. No user logs or model training."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from random import Random
from statistics import mean, quantiles
from tempfile import TemporaryDirectory

from ai_black_box.analytics import Ledger

KEYS = ("user", "tool", "assistant", "instructions", "unknown")
START = 1767225600000


def fixture(path, case, blocks, *, tool_event=False):
    # Only the generator knows the true labels. The estimator sees the log.
    def event(kind, second, **payload):
        return dict(
            type=kind, timestamp=f"2026-01-01T00:00:{second:02d}Z", payload=payload
        )

    def call(i, size, cached, **kw):
        return event(
            "token_usage_record",
            i,
            response_id=f"private-{i}",
            turn_id="task",
            thread_id="stream",
            usage=dict(input_tokens=size, cached_input_tokens=cached, output_tokens=80),
            **kw,
        )

    truth = dict.fromkeys(KEYS, 0)
    end = 1000
    spans = []
    for j, (label, size) in enumerate(blocks):
        truth[label] += size
        if case != "partial" or j % 2 == 0:
            shown = "assistant" if case == "mislabeled" and label == "user" else label
            spans.append([shown, end, end + size])
        end += size
    rows = [
        event("session_meta", 0, id="stream"),
        event("turn_context", 0, model="private-model"),
        call(1, 1000, 900),
    ]
    if tool_event:
        rows.append(
            event(
                "response_item",
                1,
                type="function_call_output",
                output="private-marker" * 50,
            )
        )
    if case == "overlap":
        spans.append(spans[0])
    if case == "compaction":
        rows.append(event("compacted", 1))
        truth = None
    extra = {}
    if spans and case != "hidden":
        extra["abb_context"] = dict(
            previous_response_id="private-1",
            unit="input_tokens",
            mode="append",
            spans=spans,
        )
    rows.append(call(2, end, 100, **extra))
    if case == "duplicate":
        rows.append(rows[-1])
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf8")
    return truth


def evaluate():
    rng = Random(600)
    results = defaultdict(list)
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for case in (
            "single",
            "mix",
            "partial",
            "hidden",
            "overlap",
            "mislabeled",
            "duplicate",
            "cache",
            "compaction",
        ):
            for i in range(40):
                blocks = [(key, rng.randint(10, 300)) for key in KEYS[:-1]]
                if case == "single":
                    blocks = [blocks[i % 4]]
                if case == "cache":
                    blocks = []
                truth = fixture(folder / "stream.jsonl", case, blocks)
                data = Ledger([folder], START, START + 60000, "UTC").report()[
                    "context_growth"
                ]
                if truth is None:
                    assert data["excluded"] == {"first": 1, "compaction": 1}
                    continue
                predicted = {**data["estimates"], "unknown": data["unknown"]}
                total = sum(truth.values())
                assert data["observed"]["pairs"] == 1
                assert sum(predicted.values()) == total == data["observed"]["growth"]
                errors = {k: abs(predicted[k] - truth[k]) for k in KEYS}
                results[case].append((total, predicted["unknown"], errors))
    summary = {}
    for case, rows in results.items():
        total = sum(x[0] for x in rows)
        error = sum(sum(x[2].values()) for x in rows)
        summary[case] = dict(
            growth=total,
            error_pct=round(50 * error / total, 2) if total else None,
            unknown_pct=round(100 * sum(x[1] for x in rows) / total, 2)
            if total
            else None,
        )
    samples = [row for rows in results.values() for row in rows]
    for k in KEYS:
        values = [row[2][k] for row in samples]
        summary[k] = dict(
            mae=round(mean(values), 2),
            p95=round(quantiles(values, n=100, method="inclusive")[94], 2),
        )
    return summary


def metrics(rows):
    """Absolute source errors, including unknown. Weight only shares by growth."""
    errors = {k: [] for k in KEYS}
    growth = unknown = 0
    for truth, pred in rows:
        assert sum(truth.values()) == sum(pred.values()) > 0
        growth += sum(truth.values())
        unknown += pred["unknown"]
        for key in KEYS:
            errors[key].append(abs(pred[key] - truth[key]))

    def describe(values):
        return dict(
            mae=round(mean(values), 2),
            p95=round(quantiles(values, n=100, method="inclusive")[94], 2),
        )

    pooled = [v for values in errors.values() for v in values]
    return dict(
        pairs=len(rows),
        growth=growth,
        coverage_pct=round(100 * (growth - unknown) / growth, 2),
        unknown_pct=round(100 * unknown / growth, 2),
        error_pct=round(50 * sum(pooled) / growth, 2),
        **describe(pooled),
        per_source={k: describe(v) for k, v in errors.items()},
    )


def paired(count=40):
    """Use identical ground truth in every arm. Never feed truth to the estimator."""
    rng = Random(605)
    trials = defaultdict(list)
    cases = ("mix", "partial", "hidden", "overlap", "mislabeled")
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for i in range(count):
            blocks = [(key, rng.randint(10, 300)) for key in KEYS[:-1]]
            for case in cases:
                # Rotate the partial mask without changing the amount per source.
                ordered = blocks[i % 4 :] + blocks[: i % 4]
                truth = fixture(folder / "stream.jsonl", case, ordered, tool_event=True)
                data = Ledger([folder], START, START + 60000, "UTC").report()[
                    "context_growth"
                ]
                predicted = {**data["estimates"], "unknown": data["unknown"]}
                total = sum(truth.values())
                assert data["observed"]["growth"] == total
                assert data["signals"] == {"tool": total}
                trials[case].append((truth, predicted))
                if case == "hidden":
                    for name, key in (("baseline", "unknown"), ("event_only", "tool")):
                        guess = dict.fromkeys(KEYS, 0)
                        guess[key] = total
                        trials[name].append((truth, guess))
                    assert predicted == trials["baseline"][-1][1]
                    # Same observed input, text length and event but no tool tokens.
                    # The unseen producer could instead have appended user content.
                    control = dict(truth)
                    control["user"] += control["tool"]
                    control["tool"] = 0
                    control_truth = fixture(
                        folder / "stream.jsonl",
                        "hidden",
                        [(k, v) for k, v in control.items() if v],
                        tool_event=True,
                    )
                    assert control_truth == control
                    assert (
                        Ledger([folder], START, START + 60000, "UTC").report()[
                            "context_growth"
                        ]
                        == data
                    )
                    trials["control_unknown"].append((control, predicted))
                    trials["control_tool"].append(
                        (control, trials["event_only"][-1][1])
                    )
    return {k: metrics(v) for k, v in trials.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paired", action="store_true")
    args = parser.parse_args()
    print(json.dumps(paired() if args.paired else evaluate(), indent=2))
