"""Test verified JSONL prefix reuse on the synthetic benchmark schema only."""

import argparse
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import orjson
from index_trial import END, READ, START, ToolSummary, TrialLedger, project

from ai_black_box import scanner
from ai_black_box.analytics import Ledger


class PrefixTrial:
    def __init__(self):
        self.cache = {}
        self.hits = 0

    def read(self, stream, size, compressed, counters):
        if compressed:
            yield from READ(stream, size, compressed, counters)
            return
        path = stream.name
        prior = self.cache.pop(path, None)
        digest = hashlib.sha256()
        offset = 0
        records = []
        if prior and prior[0] <= size:
            left = prior[0]
            while left:
                block = stream.read(min(left, 1 << 20))
                if not block:
                    raise OSError
                digest.update(block)
                left -= len(block)
            if digest.digest() == prior[1]:
                offset, _, records = prior
                self.hits += 1
                yield from records
            else:
                stream.seek(0)
                digest = hashlib.sha256()

        class Reader:
            def read(self, n):
                block = stream.read(n)
                digest.update(block)
                return block

        before = sum(counters[k] for k in scanner.ERRORS)
        for e in READ(Reader(), size - offset, False, counters):
            if records is not None:
                item = project(e)
                if item is None:
                    records = None
                elif isinstance(item, list):
                    records.append(ToolSummary(type="response_item", sizes=item))
                else:
                    records.append(item)
            yield e
        if records is not None and sum(counters[k] for k in scanner.ERRORS) == before:
            self.cache[path] = (size, digest.digest(), records)

    def run(self, path):
        self.hits = 0
        with patch.object(scanner, "read_events", self.read):
            return TrialLedger([path], START, END, "UTC").report()


def measure(folder):
    with TemporaryDirectory(dir=folder) as temp:
        path = Path(temp) / "sample.jsonl"
        trial = PrefixTrial()
        header = b'{"type":"session_meta","payload":{"id":"sample"}}\n'
        out = (
            orjson.dumps(
                dict(
                    type="response_item",
                    payload=dict(type="function_call_output", output="x" * 55400),
                )
            )
            + b"\n"
        )

        def call(i):
            return (
                orjson.dumps(
                    dict(
                        type="token_usage_record",
                        timestamp="2026-01-02T00:00:00Z",
                        payload=dict(
                            thread_id="sample",
                            turn_id=str(i),
                            response_id=str(i),
                            usage=dict(
                                input_tokens=200,
                                cached_input_tokens=10,
                                output_tokens=3,
                            ),
                        ),
                    )
                )
                + b"\n"
            )

        with path.open("wb") as stream:
            stream.write(header)
            for i in range(500):
                stream.write(out + call(i))

        def compare(label):
            t = perf_counter()
            expected = Ledger([path], START, END, "UTC").report()
            mid = perf_counter()
            actual = trial.run(path)
            end = perf_counter()
            if actual != expected:
                raise ValueError("Report mismatch")
            print(
                label,
                expected["totals"]["calls"],
                trial.hits,
                round((mid - t) * 1000, 2),
                round((end - mid) * 1000, 2),
            )

        compare("first")
        for i in range(500, 503):
            with path.open("ab") as stream:
                stream.write(out + call(i))
            compare("append")
        with path.open("ab") as stream:
            stream.write(call(503)[:-1])
        compare("partial")
        with path.open("ab") as stream:
            stream.write(b"\n")
        compare("completed")
        with path.open("r+b") as stream:
            stream.seek(header.index(b"sample"))
            stream.write(b"foobar")
        compare("replacement")
        path.write_bytes(header + call(0))
        compare("truncated")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    measure(parser.parse_args().folder)
