"""Run one optional follow-up locally or replay a pair of measured receipts."""

import argparse
import json
from time import perf_counter_ns

from context_request import read, require
from context_supplement import LIMIT, SourceView
from history_quality import validate
from trial_outcomes import requested, trial

INITIAL_LIMIT = 4000


def initial_code(view, spans):
    seen = set()
    chunks = []
    for path, a, b in spans:
        require(all((path, i) not in seen for i in range(a, b)))
        seen.update((path, i) for i in range(a, b))
        chunks.append(
            f"{path} L{a + 1}-{b}\n" + "\n".join(view.lines[path][a:b]) + "\n"
        )
    text = "".join(chunks)
    require(len(text) <= INITIAL_LIMIT)
    return text


def plan_additions(view, row, requests):
    parts = []
    reserved = {}
    remaining = LIMIT
    for index, item in enumerate(requests):
        cap = remaining // (len(requests) - index)
        proposal = dict(row, context_request=item)
        proposal.pop("context_requests", None)
        part = view.supplement(proposal, cap, reserved=reserved)
        parts.append(part)
        if part.span:
            path, a, b = part.span
            reserved.setdefault(path, set()).update(range(a, b))
            remaining -= len(part.text)
    return parts


def additions(view, row, requests):
    parts = plan_additions(view, row, requests)
    return "".join(part.text for part in parts), [part.summary() for part in parts]


def observe(row, base, reference, index):
    require(isinstance(row, dict))
    if row["status"] == "graded":
        require(isinstance(base, dict) and isinstance(reference, dict))
        require(validate(base) == "fail" and validate(reference) == "pass")
        require(
            base["cases"] == reference["cases"]
            and base["passed"] + len(base["failed"]) == reference["passed"]
        )
    requests = requested(row)
    stats = trial(row, base, reference)
    need = bool(stats["response_need_context"])
    require(not need or row.get("edits", []) == [])
    label = next(
        k.removeprefix("response_") for k in stats if k.startswith("response_")
    )
    tests = next(k.removeprefix("tests_") for k in stats if k.startswith("tests_"))
    repeated = row.get("repeated_input", 0 if index == 1 else None)
    if repeated is not None:
        require(
            type(repeated) is int
            and 0 <= repeated <= stats["input"]
            and (index == 2 or repeated == 0)
        )
    return dict(
        response=label,
        tests=tests,
        ms=stats["ms"],
        repeated_input=repeated,
        **{k: stats.get(k) for k in ("input", "cached", "uncached", "output")},
    ), requests


def run(snapshot, invoke, *, base=None, reference=None):
    """invoke(step, initial_code, additional_code) returns one measured trial row."""
    start = perf_counter_ns()
    view = SourceView(**snapshot)
    initial = initial_code(view, snapshot["spans"])
    preparation = perf_counter_ns() - start
    steps = []
    decisions = []
    extra = ""
    search = 0
    for index in (1, 2):
        row = invoke(index, initial, extra)
        step, requests = observe(row, base, reference, index)
        steps.append(step)
        if step["response"] != "need_context":
            stop = "final"
            break
        if index == 2:
            stop = "limit"
            break
        if not requests:
            stop = "missing"
            break
        start = perf_counter_ns()
        extra, decisions = additions(view, row, requests)
        search = perf_counter_ns() - start
        if not extra:
            stop = "no_addition"
            break
    totals = {}
    for key in ("input", "cached", "uncached", "output", "repeated_input", "ms"):
        values = [s[key] for s in steps]
        totals[key] = sum(values) if None not in values else None
    return dict(
        steps=steps,
        stop=stop,
        decisions=decisions,
        initial_chars=len(initial),
        extra_chars=len(extra),
        delivered_chars=len(initial) * len(steps) + len(extra),
        totals=totals,
        preparation_ms=preparation / 1e6,
        search_ms=search / 1e6,
        total_ms=totals["ms"] + (preparation + search) / 1e6,
        missing_usage=sum(s["input"] is None for s in steps),
        accepted=steps[-1]["tests"] == "passed",
    )


def replay(snapshot, receipt):
    rows = receipt["steps"]
    require(isinstance(rows, list) and 1 <= len(rows) <= 2)

    def take(index, initial, extra):
        require(index <= len(rows))
        return rows[index - 1]

    result = run(
        snapshot, take, base=receipt.get("base"), reference=receipt.get("reference")
    )
    require(len(result["steps"]) == len(rows))
    return result


if __name__ == "__main__":
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("view", type=Path)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(replay(read(args.view), read(args.receipt)), sort_keys=True))
    except (OSError, TypeError, ValueError, KeyError, RecursionError, AttributeError):
        parser.error("Invalid context round")
