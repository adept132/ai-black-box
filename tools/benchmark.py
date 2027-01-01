"""Generate deterministic load, time the CLI and measure file:// in Edge."""

import argparse
import base64
import hashlib
import math
import platform
import random
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import orjson
import psutil
import zstandard
from playwright.sync_api import sync_playwright


def generate(folder, small, audit_size=False):
    folder.mkdir(parents=True, exist_ok=False)
    rng = random.Random(42)
    for j in range(2 if small else 104 + int(audit_size)):
        compressed = j % 13 == 0
        path = folder / (f"log{j}.jsonl" + (".zst" if compressed else ""))
        with path.open("wb") as file:
            writer = (
                zstandard.ZstdCompressor(level=1).stream_writer(file, closefd=False)
                if compressed
                else file
            )

            def put(kind, t, writer=writer, **payload):
                writer.write(
                    orjson.dumps(
                        dict(
                            type=kind,
                            timestamp=datetime.fromtimestamp(t, UTC).isoformat(),
                            payload=payload,
                        )
                    )
                    + b"\n"
                )

            t = 1767225600 + j
            put("session_meta", t, id=str(j))
            for i in range(50 if small else (632 if j == 104 else 500)):
                t += 12000 if i % 3 == 0 else 30
                data = (
                    base64.b64encode(rng.randbytes(72000)).decode()
                    if compressed
                    else "x" * 55400
                )
                put("response_item", t - 1, type="function_call_output", output=data)
                put(
                    "token_usage_record",
                    t,
                    response_id=f"{j}:{i}",
                    thread_id=str(j),
                    turn_id=str(i // 3),
                    usage=dict(
                        input_tokens=130000,
                        cached_input_tokens=rng.randrange(130000),
                        output_tokens=300,
                    ),
                )
            if compressed:
                writer.close()
    print(
        "MiB",
        [
            round(sum(p.stat().st_size for p in folder.glob(pattern)) / 2**20, 2)
            for pattern in ("*.jsonl", "*.zst")
        ],
        flush=True,
    )


def filters(report, cycles):
    """Measure both directions through two frames. Validate all rows via CSV."""
    with sync_playwright() as play:
        browser = play.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        page.goto(report.resolve().as_uri())
        # Large reports install the filter hooks after asynchronous decompression.
        page.locator("html:not(.opening) #cards").wait_for(timeout=120000)
        print(
            "Edge",
            browser.version,
            platform.platform(),
            round(psutil.virtual_memory().total / 2**30, 1),
            "GiB",
            flush=True,
        )
        values = page.evaluate(
            """async cycles=>{
          const values={A:[],all:[]};
          for(let i=0;i<cycles;i++){
            for(const filter of ["A",""]){
              const start=performance.now();
              $("fclass").value=filter;
              draw();
              const sync=performance.now()-start;
              await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
              const elapsed=performance.now()-start;
              const selection=typeof selectionMs==="number"?selectionMs:null;
              values[filter||"all"].push({elapsed,sync,selection,remaining:selection===null?null:sync-selection,frames:elapsed-sync});
            }
          }
          return values;
        }""",
            cycles,
        )
        for key, rows in values.items():
            print(key, "cycles", len(rows), flush=True)
            for measure in rows[0]:
                if rows[0][measure] is None:
                    continue
                sample = sorted(r[measure] for r in rows)
                print(
                    measure,
                    "first/median/p95 ms",
                    *[
                        round(m, 2)
                        for m in (
                            rows[0][measure],
                            statistics.median(sample),
                            sample[math.ceil(0.95 * len(rows)) - 1],
                        )
                    ],
                    flush=True,
                )
            page.select_option("#fclass", "A" if key == "A" else "")
            calls, u = page.evaluate("[view.length,sum(view)]")
            with page.expect_download() as event:
                page.click("#csv")
            data = event.value.path().read_bytes()
            assert len(data.splitlines()) == calls + 1
            print(
                "calls/U/CSV SHA256",
                calls,
                u,
                hashlib.sha256(data).hexdigest(),
                flush=True,
            )
        browser.close()


def bench(folder, small, exe, audit_size=False):
    out = folder.parent / "bench.html"
    timing = []
    for _ in range(1 if small else 3):
        start = time.perf_counter()
        p = subprocess.Popen(
            ([exe] if exe else [sys.executable, "-m", "ai_black_box"])
            + [
                "scan",
                "--input",
                str(folder),
                "--from",
                "2026-01-01T00:00:00Z",
                "--to",
                "2026-01-31T00:00:00Z",
                "--tz",
                "UTC",
                "--out",
                str(out),
                "--force",
            ],
            stdout=subprocess.PIPE,
        )
        proc = psutil.Process(p.pid)
        peak = 0
        while p.poll() is None:
            try:
                usage = [
                    child.memory_info()
                    for child in [proc, *proc.children(recursive=True)]
                ]
                peak = max(peak, sum(getattr(m, "peak_wset", m.rss) for m in usage))
            except psutil.NoSuchProcess:
                continue
            time.sleep(0.01)
        result = p.communicate()[0]
        assert p.returncode == 0 and orjson.loads(result)["totals"]["calls"] == (
            100 if small else (52632 if audit_size else 52000)
        )
        elapsed = time.perf_counter() - start
        with sync_playwright() as play:
            browser = play.chromium.launch(channel="msedge")
            page = browser.new_page()
            page.goto(out.resolve().as_uri())
            page.wait_for_selector("#inspect")
            screen = page.evaluate("performance.now()")
            latency = page.evaluate(
                """async()=>{let start=performance.now();document.getElementById('fclass').value='A';draw();await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));return performance.now()-start}"""
            )
            browser.close()
        row = [
            round(x, 2)
            for x in (
                elapsed,
                peak / 2**20,
                out.stat().st_size / 2**20,
                screen,
                latency,
            )
        ]
        print("s MiB MiB ms ms", row, flush=True)
        timing.append(row)
    print("median", [statistics.median(c) for c in zip(*timing, strict=True)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--small", action="store_true")
    parser.add_argument("--exe")
    parser.add_argument("--reuse", action="store_true")
    parser.add_argument(
        "--audit-size", action="store_true", help="Generate 52,632 calls"
    )
    parser.add_argument(
        "--report", type=Path, help="Measure an existing HTML instead of scanning"
    )
    parser.add_argument("--cycles", type=int, default=20)
    args = parser.parse_args()
    if args.cycles < 1:
        parser.error("cycles must be positive")
    if args.report:
        filters(args.report, args.cycles)
        sys.exit(0)
    if not args.reuse:
        generate(args.folder, args.small, args.audit_size)
    bench(args.folder, args.small, args.exe, args.audit_size)
    filters(args.folder.parent / "bench.html", 1 if args.small else args.cycles)
