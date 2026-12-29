"""Three fresh EXE processes per synthetic usage export. No user files."""

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

import psutil

SIZES = (100000, 250000, 500000)
CASES = ("jsonl", "json", "csv", "unique")
LINE = b'{"prompt_tokens":31,"completion_tokens":11}'
HEADER = b"Date,Input (w/ Cache Write),Input (w/o Cache Write),Cache Read,Output Tokens,Total Tokens\n"


def generate(path, case, count):
    with path.open("xb") as f:
        if case == "csv":
            f.write(HEADER)
            line = b"2026-01-01,5,19,7,11,42\n"
        elif case == "json":
            f.write(b"[")
            line = LINE + b","
        else:
            line = LINE + b"\n"
        if case == "unique":
            for i in range(count):
                f.write(LINE[:-1] + b',"request_id":"' + str(i).encode() + b'"}\n')
        else:
            for start in range(0, count - 1, 10000):
                f.write(line * min(10000, count - 1 - start))
            f.write(LINE + b"]" if case == "json" else line)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").digest()


def measure(exe, path, case, count):
    source = "cursor" if case == "csv" else "litellm"
    start = time.perf_counter()
    with subprocess.Popen(
        [exe, "import-usage", "--source", source, "--input", path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as child:
        proc = psutil.Process(child.pid)
        peak = 0
        while child.poll() is None:
            try:
                mem = proc.memory_info()
                peak = max(peak, getattr(mem, "peak_wset", mem.rss))
            except psutil.NoSuchProcess:
                break
            if time.perf_counter() - start > 300:
                child.kill()
                raise TimeoutError(case)
            time.sleep(0.01)
        out, err = child.communicate(timeout=10)
    elapsed = time.perf_counter() - start
    assert child.returncode == 0 and peak > 0, (case, count, err)
    data = json.loads(out)
    assert data["coverage"]["valid"] == count and data["status"] == "ok"
    assert data["deduplication"]["identified"] == (count if case == "unique" else 0)
    expected = (
        (19, 11, 7, 5, 31, 24) if case == "csv" else (31, 11, None, None, None, None)
    )
    fields = (
        "input_reported",
        "output",
        "cache_read",
        "cache_write",
        "input_total",
        "uncached",
    )
    assert data["totals"] == {
        k: v * count if v is not None else None
        for k, v in zip(fields, expected, strict=True)
    }
    return round(elapsed, 3), round(peak / 2**20, 1)


def run(exe, folder):
    for count in SIZES:
        for case in CASES:
            path = folder / (
                str(count) + "-" + case + (".jsonl" if case == "unique" else "." + case)
            )
            generate(path, case, count)
            before = digest(path)
            samples = []
            for _ in range(3):
                samples.append(measure(exe, path, case, count))
                assert digest(path) == before
            seconds, memory = zip(*samples, strict=True)
            print(
                json.dumps(
                    dict(
                        case=case,
                        count=count,
                        bytes=path.stat().st_size,
                        seconds=seconds,
                        peak_mib=memory,
                        median_seconds=median(seconds),
                        median_mib=median(memory),
                    )
                ),
                flush=True,
            )
            path.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", type=Path)
    parser.add_argument("scratch", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(dir=args.scratch) as temp:
        run(args.exe.resolve(strict=True), Path(temp))
