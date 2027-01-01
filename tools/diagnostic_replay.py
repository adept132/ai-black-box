"""Local diagnostic replay for pytest/Jest. CLI emits aggregate counts only."""

import argparse
import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from lab_acceptance import unique

LOCATION = re.compile(
    r"""(?<![\w./\\:@-])(?:[A-Za-z]:)?[\w./\\@-]+\.(?:py|[jt]sx?):\d+(?::\d+)?\b""",
    re.IGNORECASE,
)
FRAME = re.compile(r"""File ["']([^"']+\.py)["'], line (\d+)""", re.IGNORECASE)
SUFFIX = re.compile(r"\.(?:py|[jt]sx?):\d+", re.IGNORECASE)


def locations(text):
    """Keep spelling, case, directory and occurrence counts private."""
    refs = Counter()
    for line in text.splitlines():
        for match in LOCATION.finditer(line):
            refs[match[0]] += 1
        for path, number in FRAME.findall(line):
            refs[path + ":" + number] += 1
    return refs


def ambiguous(raw, refs, text):
    names = set()
    qualified = set()
    for ref in refs:
        name = re.split(r"[/\\]", ref)[-1]
        (names if name == ref else qualified).add(name)
    if names & qualified:
        return True
    retained = set(text.splitlines())
    for line in raw.splitlines():
        if not SUFFIX.search(line):
            continue
        # A path may have been split at whitespace, punctuation or an escape.
        if line in retained:
            continue
        for match in LOCATION.finditer(line):
            prefix = line[: match.start()].strip()
            if prefix not in ("", "File", "at", "(", "at ("):
                return True
        rest = LOCATION.sub("", line)
        if SUFFIX.search(rest) or any(c in rest for c in ("/", "\\", "\x1b")):
            return True
    return False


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
    refs = locations(raw)
    if refs - locations(text) or ambiguous(raw, refs, text):
        return Result(code, raw, "original")
    return Result(code, text, "filtered")


class LineReplay:
    """One local delivery session. Ranges are inclusive and one-based."""

    def __init__(self, raw, result, messages):
        self.lines = raw.splitlines(keepends=True)
        self.sent = set()
        self.requested = set()
        self.counts = Counter()
        if result.mode != "filtered":
            self.sent.update(range(1, len(self.lines) + 1))
            return
        # A repeated line cannot be attributed to a specific occurrence.
        visible = Counter(line for message in messages for line in message.splitlines())
        frequency = Counter(raw.splitlines())
        for i, line in enumerate(raw.splitlines(), 1):
            if visible[line] >= frequency[line]:
                self.sent.add(i)

    def request(self, start, end):
        require(
            type(start) is int
            and type(end) is int
            and 1 <= start <= end <= len(self.lines)
        )
        indices = set(range(start, end + 1))
        fresh = sorted(indices - self.sent)
        output = "".join(f"{i} | {self.lines[i - 1]}" for i in fresh)
        self.counts.update(
            requests=1,
            repeat_requests=int((start, end) in self.requested),
            empty_requests=int(not fresh),
            delivered_lines=len(fresh),
            skipped_lines=len(indices) - len(fresh),
            extra_chars=len(output),
        )
        self.requested.add((start, end))
        self.sent.update(fresh)
        return output


def compare(rows, limit):
    counts = Counter()
    require(isinstance(rows, list) and rows)
    for entry in rows:
        require(isinstance(entry, dict))
        row = entry.copy()
        requests = row.pop("requests", [])
        require(isinstance(requests, list))
        require(set(row) == {"code", "raw", "failures", "failed", "complete"})
        result = compact(**row, limit=limit)
        raw = row["raw"]
        messages = row["failures"]
        if requests:
            session = LineReplay(raw, result, messages)
            for interval in requests:
                require(isinstance(interval, list) and len(interval) == 2)
                session.request(*interval)
            counts.update(session.counts)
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
    counts["delivered_chars"] = counts["output_chars"] + counts["extra_chars"]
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
