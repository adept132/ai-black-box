"""Compare full scans to a disposable SQLite prototype on synthetic inputs only."""

import argparse
import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import orjson

from ai_black_box import scanner
from ai_black_box.analytics import Ledger, result_size

READ = scanner.read_events
START = 1767225600000
END = START + 30 * 86400000


def digest(stream, size):
    stream.seek(0)
    h = hashlib.sha256()
    while size:
        block = stream.read(min(size, 1 << 20))
        if not block:
            raise OSError
        h.update(block)
        size -= len(block)
    stream.seek(0)
    return h.digest()


def project(event):
    # Only the benchmark generator's simple schema is eligible for this trial.
    if not event:
        return None
    p = event.get("payload", {})
    kind = event.get("type")
    if kind == "response_item" and p.get("type") == "function_call_output":
        return list(result_size(p.get("output")))
    if kind == "session_meta" and set(p) == {"id"}:
        return event
    if kind == "token_usage_record" and set(p) == {
        "thread_id",
        "response_id",
        "usage",
        "turn_id",
    }:
        return event
    return None


class ToolSummary(dict):
    pass


class TrialLedger(Ledger):
    def consume(self, state, event, line, counters):
        if isinstance(event, ToolSummary):
            chars, image = event["sizes"]
            state.update(
                chars=state.get("chars", 0) + chars,
                image=state.get("image", False) or image,
            )
            return
        super().consume(state, event, line, counters)


class Trial:
    def __init__(self, db):
        self.db = db
        db.execute(
            "CREATE TABLE IF NOT EXISTS files(id BLOB PRIMARY KEY, data BLOB, checksum BLOB)"
        )

    def read(self, stream, size, compressed, counters):
        key = bytes([compressed]) + digest(stream, size)
        self.seen.add(key)
        row = self.db.execute(
            "SELECT data,checksum FROM files WHERE id=?", (key,)
        ).fetchone()
        if row and hashlib.sha256(row[0]).digest() == row[1]:
            self.hits += 1
            for item in orjson.loads(row[0]):
                yield (
                    ToolSummary(type="response_item", sizes=item)
                    if isinstance(item, list)
                    else item
                )
            return
        records = []
        errors = sum(counters[k] for k in scanner.ERRORS)
        for event in READ(stream, size, compressed, counters):
            if records is not None:
                item = project(event)
                if item is None:
                    records = None
                else:
                    records.append(item)
            yield event
        if records is not None and errors == sum(counters[k] for k in scanner.ERRORS):
            if bytes([compressed]) + digest(stream, size) != key:
                return
            data = orjson.dumps(records)
            self.db.execute(
                "INSERT OR REPLACE INTO files VALUES (?,?,?)",
                (key, data, hashlib.sha256(data).digest()),
            )

    def run(self, paths, start=START, end=END):
        self.hits = 0
        self.seen = set()
        with self.db, patch.object(scanner, "read_events", self.read):
            ledger = TrialLedger(paths, start, end, "UTC")
            stale = {
                row[0] for row in self.db.execute("SELECT id FROM files")
            } - self.seen
            self.db.executemany(
                "DELETE FROM files WHERE id=?", [(key,) for key in stale]
            )
            return ledger.report()


def measure(folder, index):
    with closing(sqlite3.connect(index)) as db:
        trial = Trial(db)
        extra = index.parent / "extra"
        extra.mkdir()
        paths = [folder, extra]
        fixture = extra / "append.jsonl"
        fixture.write_bytes(b'{"type":"session_meta","payload":{"id":"extra"}}\n')
        for run in range(5):
            if run == 4:
                with fixture.open("ab") as output:
                    output.write(
                        orjson.dumps(
                            dict(
                                type="token_usage_record",
                                timestamp="2026-01-02T00:00:00Z",
                                payload=dict(
                                    thread_id="extra",
                                    turn_id="a",
                                    response_id="extra",
                                    usage=dict(
                                        input_tokens=21,
                                        cached_input_tokens=7,
                                        output_tokens=2,
                                    ),
                                ),
                            )
                        )
                        + b"\n"
                    )
            start = perf_counter()
            expected = Ledger(paths, START, END, "UTC").report()
            split = perf_counter()
            actual = trial.run(paths)
            stop = perf_counter()
            if actual != expected:
                raise ValueError("Report mismatch")
            print(
                orjson.dumps(
                    dict(
                        run=run,
                        full_s=round(split - start, 3),
                        indexed_s=round(stop - split, 3),
                        hits=trial.hits,
                        calls=actual["totals"]["calls"],
                        mib=round(index.stat().st_size / 2**20, 2),
                    )
                ).decode(),
                flush=True,
            )
            del expected, actual


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", type=Path, required=True)
    args = parser.parse_args()
    if not args.synthetic.is_dir():
        parser.exit(2, "Missing synthetic input directory.\n")
    with TemporaryDirectory(dir=args.synthetic.parent) as temp:
        measure(args.synthetic, Path(temp) / "trial.sqlite")
