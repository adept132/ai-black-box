"""Measure overlapping read/decompression with parsing on synthetic data."""

import argparse
import statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

from ai_black_box import scanner
from ai_black_box.analytics import Ledger

BLOCKS = scanner.chunks


def batch(blocks):
    result = []
    size = 0
    try:
        for block in blocks:
            result.append(block)
            size += len(block)
            if size >= 1024 * 1024 or len(result) >= 256:
                break
    except (OSError, scanner.zstd.ZstdError) as e:
        return result, e
    return result, None


def ahead(pool, stream, size, compressed):
    blocks = BLOCKS(stream, size, compressed)
    future = pool.submit(batch, blocks)
    try:
        while True:
            group, error = future.result()
            if error:
                yield from group
                raise error
            if not group:
                return
            future = pool.submit(batch, blocks)
            yield from group
    finally:
        # Finish any pending read before closing the stream.
        future.result()


def measure(folder, rounds):
    baseline = None
    times = {False: [], True: []}
    with ThreadPoolExecutor(max_workers=1) as pool:

        def prefetch(stream, size, compressed):
            return ahead(pool, stream, size, compressed)

        for i in range(rounds):
            for enabled in (False, True) if i % 2 == 0 else (True, False):
                with patch.object(scanner, "chunks", prefetch if enabled else BLOCKS):
                    start = perf_counter()
                    report = Ledger(
                        [folder], 1767225600000, 1769817600000, "UTC"
                    ).report()
                    times[enabled].append(perf_counter() - start)
                if baseline is None:
                    if not report["totals"]["calls"] or report["warnings"]:
                        raise ValueError("Expected a complete synthetic sample")
                    baseline = report
                elif report != baseline:
                    raise ValueError("Inconsistent reports")
                del report
    for enabled, series in times.items():
        print(
            "prefetch" if enabled else "sequential",
            [round(v, 3) for v in series],
            "median",
            round(statistics.median(series), 3),
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", type=Path, required=True)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    if args.rounds < 1:
        parser.error("Use a positive number of runs")
    measure(args.synthetic, args.rounds)
