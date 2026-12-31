"""Local diagnostic replay for pytest/Jest. CLI emits aggregate counts only."""

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from lab_acceptance import unique

LOCATION = re.compile(r"(?<![\w.-])[\w.-]+\.(?:py:\d+|[jt]sx?:\d+:\d+)\b")


@dataclass(frozen=True)
class Result:
    code: int
    text: str
    mode: str


def require(condition):
    if not condition:
        raise ValueError("Invalid diagnostic receipt")


def compact(code, raw, failures, *, failed, limit=8000, complete):
    """The caller must mark incomplete or non-test errors as incomplete."""
    require(
        type(code) is int
        and isinstance(raw, str)
        and type(failed) is int
        and failed >= 0
    )
    require(isinstance(failures, list) and all(isinstance(x, str) for x in failures))
    require(type(limit) is int and limit > 0 and type(complete) is bool)
    if (
        not complete
        or code != 1
        or not failed
        or len(failures) != failed
        or not all(x.strip() for x in failures)
    ):
        return Result(code, raw, "original")
    text = f"exit={code} failed={failed}\n" + "".join(
        f"\n[{i}]\n{x}\n" for i, x in enumerate(failures, 1)
    )
    if len(text) > limit:
        return Result(code, raw, "expand")
    if 5 * len(text) > 4 * len(raw):
        return Result(code, raw, "original")
    # Console diagnostics can contain locations absent from JUnit or Jest JSON.
    kept = set(LOCATION.findall(text))
    if any(m[0] not in kept for m in LOCATION.finditer(raw)):
        return Result(code, raw, "original")
    return Result(code, text, "filtered")


def compare(rows, limit):
    counts = Counter()
    require(isinstance(rows, list) and rows)
    for row in rows:
        require(set(row) == {"code", "raw", "failures", "failed", "complete"})
        result = compact(**row, limit=limit)
        raw = row["raw"]
        messages = row["failures"]
        counts[result.mode] += 1
        counts.update(
            raw_chars=len(raw),
            output_chars=len(result.text),
            codes_preserved=int(result.code == row["code"]),
        )
        if result.mode == "filtered":
            require(all(m in result.text for m in messages))
            counts["messages_kept"] += len(messages)
        else:
            require(result.text == raw)
    return dict(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--limit", type=int, default=8000)
    args = parser.parse_args()
    try:
        rows = json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)
        print(json.dumps(compare(rows, args.limit), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        parser.error("Invalid diagnostic data")
