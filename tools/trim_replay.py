"""Offline diagnostic line replay. Only --filter-stdin emits original text."""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

from ai_black_box import actions
from ai_black_box.analytics import Ledger, obj, result_size, text
from ai_black_box.experiments import measure
from ai_black_box.project_sessions import scoped_ledger
from ai_black_box.scanner import instant

# Freeze selection independently of the evaluation patterns below.
SIGNAL = re.compile(
    r"error|failed|failure|exception|fatal|warning|traceback|ошиб|предупрежд", re.I
)
REFERENCE = re.compile(
    r"^\s*(?:FAILED\s+\S+|ERROR\s+\S+|Traceback \(most recent call last\):|"
    r"[\w.]+(?:Error|Exception):|panic:|FAIL\s+\S+|E\s{2,}\S|"
    r"Process exited with code [1-9]\d*\b|Assertion failed|Caused by:|"
    r"\S.*?:\d+(?::\d+)?:\s*(?:fatal )?(?:error|warning)\b)",
    re.I,
)
MIN_CHARS = 8000


def select(lines, budget):
    hits = [i for i, line in enumerate(lines) if SIGNAL.search(line)]
    if not hits:
        return None
    chosen = set()
    for offset in (0, -1, 1):
        for hit in hits:
            i = hit + offset
            if not 0 <= i < len(lines) or i in chosen:
                continue
            cost = len(f"{i + 1}: ") + len(lines[i])
            if cost <= budget:
                chosen.add(i)
                budget -= cost
    return chosen or None


def replay(raw):
    size = len(raw)
    if size < MIN_CHARS:
        return raw, Counter(
            original=size, kept=size, guarded=size, strict=size, short_outputs=1
        )
    lines = raw.splitlines(keepends=True)
    chosen = select(lines, size // 5)
    refs = {i for i, line in enumerate(lines) if REFERENCE.search(line)}
    if chosen is None:
        return raw, Counter(
            original=size,
            kept=size,
            guarded=size,
            strict=size,
            unchanged=1,
            refs=len(refs),
            retained=len(refs),
            prefix=len(refs),
        )
    output = "".join(f"{i + 1}: {lines[i]}" for i in sorted(chosen))
    limit = len(output)
    used = prefix = 0
    for i, line in enumerate(lines):
        used += len(line)
        if used > limit:
            break
        prefix += i in refs
    retained = len(refs & chosen)
    safe = bool(refs) and retained == len(refs)
    return (output if safe else raw), Counter(
        original=size,
        kept=limit,
        guarded=limit if retained == len(refs) else size,
        strict=limit if safe else size,
        strict_shortened=int(safe),
        no_reference=int(not refs),
        shortened=1,
        refs=len(refs),
        retained=retained,
        prefix=prefix,
        with_refs=int(bool(refs)),
        missed_outputs=int(retained < len(refs)),
        wins=int(retained > prefix),
        ties=int(retained == prefix),
        losses=int(retained < prefix),
    )


def body(raw):
    n, image = result_size(raw)
    if image or not n:
        return ""
    if not isinstance(raw, str):
        parts = raw if isinstance(raw, list) else [raw]
        raw = "\n".join(
            t for p in parts if (t := text(p) or text(obj(p).get("text"))) is not None
        )
    return raw[-n:]


class ReplayLedger(Ledger):
    def __init__(self, *args):
        self.scores = {}
        self.differences = 0
        self.flat_zeros = 0
        super().__init__(*args)

    def consume(self, s, e, line, c):
        event = e or {}
        p = event.get("payload", {})
        kind = event.get("type")
        inside = (
            kind in ("response_item", "event_msg")
            and self.start <= instant(event["timestamp"]) < self.end
        )
        if (
            inside
            and kind == "response_item"
            and p.get("type")
            in (
                "function_call_output",
                "custom_tool_call_output",
            )
        ):
            raw = body(p.get("output"))
            if raw and s.get("chars", 0) == 0:
                s["replay"] = Counter()
            if raw:
                s.setdefault("replay", Counter()).update(replay(raw)[1])
        rid = text(p.get("response_id")) if kind == "token_usage_record" else None
        fresh = rid and rid not in self.records
        before = c["control_difference"]
        zeros = c["control_compaction_zero"]
        super().consume(s, e, line, c)
        if inside:
            self.differences += c["control_difference"] - before
            self.flat_zeros += c["control_compaction_zero"] - zeros
        if fresh and rid in self.records:
            row = self.records[rid]
            if (
                self.start <= row["time"] < self.end
                and row["chars"] >= MIN_CHARS
                and not row["image"]
            ):
                score = s.get("replay", Counter())
                self.scores[rid] = score
        if not s.get("chars"):
            s.pop("replay", None)


def audit(project, paths, end):
    start = end - actions.WEEK
    book = scoped_ledger(ReplayLedger, paths, project, start, end, True)
    if book.code:
        raise ValueError("Incomplete sources")
    total = Counter()

    def collect(row):
        score = book.scores[row["id"]]
        if score["original"] != row["chars"]:
            raise ValueError("Output accounting mismatch")
        total.update(score)
        total["transitions"] += 1

    sample = measure(book, project, start, end, on_large=collect)
    if total["transitions"] != sample["large"] or not total["original"]:
        raise ValueError("No complete sample")
    return dict(
        schema=1,
        control_differences=book.differences,
        control_compaction_zero=book.flat_zeros,
        tasks=sample["tasks"],
        eligible=sample["eligible"],
        **total,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--filter-stdin", action="store_true")
    group.add_argument("--project", type=Path)
    parser.add_argument("--end-ms", type=int)
    parser.add_argument("--input", type=Path)
    args = parser.parse_args()
    if args.filter_stdin:
        if args.input or args.end_ms is not None:
            parser.error("Use stdin alone")
        sys.stdout.write(replay(sys.stdin.read())[0])
        return
    if not args.end_ms or args.end_ms < actions.WEEK or args.end_ms > 253402300799999:
        parser.error("Specify the exclusive UTC end in milliseconds")
    try:
        paths = actions.roots(SimpleNamespace(input=args.input, home=None))
        result = audit(actions.location(args.project), paths, args.end_ms)
    except (ValueError, OSError, TypeError, KeyError, OverflowError, RuntimeError):
        parser.error("Check scope, time bounds and source coverage")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
