"""Measure one read-only scan in a fresh process. Emit aggregate JSON only."""

import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from zoneinfo import ZoneInfo

import psutil

from ai_black_box import scanner
from ai_black_box.analytics import Ledger
from ai_black_box.report import render


def profile(paths, start, end, zone):
    process = psutil.Process()
    original = scanner.chunks
    read = compressed = 0.0
    size_read = 0

    def timed_chunks(stream, size, packed):
        nonlocal compressed

        class Reader:
            def read(self, count):
                nonlocal read, size_read
                before = perf_counter()
                block = stream.read(count)
                read += perf_counter() - before
                size_read += len(block)
                return block

        blocks = original(Reader(), size, packed)
        while True:
            before = perf_counter()
            prior = read
            block = next(blocks, None)
            if packed:
                compressed += perf_counter() - before - (read - prior)
            if block is None:
                return
            yield block

    with patch.object(scanner, "chunks", timed_chunks):
        t0 = perf_counter()
        book = Ledger(paths, start, end, zone)
        t1 = perf_counter()
        status = book.code
        report = book.report()
        del book
        t2 = perf_counter()
        html = render(report).encode()
        t3 = perf_counter()
    mem = process.memory_info()
    first = min((x["timestamp_ms"] for x in report["calls"]), default=None)
    return dict(
        status=status,
        calls=report["totals"]["calls"],
        uncached=report["totals"]["uncached"],
        first_call_day=datetime.fromtimestamp(first / 1000, zone).date().isoformat()
        if first is not None
        else None,
        input_mib=round(size_read / 2**20, 2),
        html_mib=round(len(html) / 2**20, 2),
        peak_working_set_mib=round(mem.peak_wset / 2**20, 2)
        if hasattr(mem, "peak_wset")
        else None,
        seconds={
            k: round(v, 4)
            for k, v in dict(
                read=read,
                decompress=compressed,
                events_and_index=t1 - t0 - read - compressed,
                analytics=t2 - t1,
                html=t3 - t2,
                total=t3 - t0,
            ).items()
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--input", type=Path)
    group.add_argument("--home", type=Path)
    parser.add_argument("--end", required=True, help="Exclusive local date YYYY-MM-DD")
    parser.add_argument("--days", type=int, required=True)
    parser.add_argument("--tz", default="UTC")
    args = parser.parse_args()
    try:
        if args.days <= 0:
            raise ValueError
        zone = ZoneInfo(args.tz)
        end = datetime.strptime(args.end, "%Y-%m-%d").replace(tzinfo=zone)
        start = end - timedelta(days=args.days)
        data = profile(
            scanner.roots(args),
            int(start.timestamp() * 1000),
            int(end.timestamp() * 1000),
            zone,
        )
    except (ValueError, KeyError, OverflowError, OSError, RuntimeError):
        parser.exit(2, "Cannot profile scan. Check input and time window.\n")
    print(json.dumps(data))
    return data["status"]


if __name__ == "__main__":
    raise SystemExit(main())
