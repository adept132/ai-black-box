"""End-to-end synthetic growth benchmark. Each size uses a fresh process."""

import argparse
import csv
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

import orjson
import psutil
from playwright.sync_api import sync_playwright

from ai_black_box.analytics import Ledger
from ai_black_box.report import render

START = 1767225600000
DAY = 86400000


def usage(i):
    size = 130000 + (i // 48 % 3) * 200
    return size, (i * 7919) % 130000


def generate(folder, count):
    folder.mkdir()
    expected = 0
    for j in range(48):
        with (folder / f"{j}.jsonl").open("wb") as f:

            def emit(kind, payload, stamp=None):
                f.write(
                    orjson.dumps(dict(type=kind, payload=payload, timestamp=stamp))
                    + b"\n"
                )

            emit("session_meta", dict(id=str(j)))
            emit("turn_context", dict(model="fixture"))
            for i in range(j, count, 48):
                size, cached = usage(i)
                expected += size - cached
                stamp = datetime.fromtimestamp(
                    (START + i * 30 * DAY // count) / 1000, UTC
                )
                emit(
                    "token_usage_record",
                    dict(
                        thread_id=str(j),
                        response_id=str(i),
                        turn_id=str(i // 144),
                        usage=dict(
                            input_tokens=size,
                            cached_input_tokens=cached,
                            output_tokens=300,
                        ),
                    ),
                    stamp.isoformat(),
                )
    return expected


def verify_csv(path, count, expected):
    seen = bytearray(count)
    total = 0
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.reader(f)
        header = next(rows)
        assert not {"pair", "growth", "pair_codes"}.intersection(header)
        t, u, inp, cache = [
            header.index(k) for k in ("timestamp_iso", "uncached", "input", "cached")
        ]
        for row in rows:
            stamp = round(datetime.fromisoformat(row[t]).timestamp() * 1000)
            i = ((stamp - START) * count + 30 * DAY - 1) // (30 * DAY)
            assert (
                0 <= i < count
                and not seen[i]
                and START + i * 30 * DAY // count == stamp
            )
            seen[i] = 1
            size, cached = usage(i)
            assert (int(row[inp]), int(row[cache]), int(row[u])) == (
                size,
                cached,
                size - cached,
            )
            total += int(row[u])
    assert all(seen) and total == expected


def benchmark(root, count, cycles):
    logs = root / "logs"
    expected = generate(logs, count)
    start = perf_counter()
    report = Ledger([logs], START, START + 30 * DAY, "UTC").report()
    assert not report["warnings"] and report["totals"]["calls"] == count
    assert report["totals"]["uncached"] == expected
    growth = report["context_growth"]
    assert sum(v["uncached"] for v in growth["usage"].values()) == expected
    pairs = sum(i // 48 % 3 != 0 for i in range(count))
    assert growth["observed"]["growth"] == pairs * 200
    html = root / "report.html"
    html.write_text(render(report), encoding="utf8")
    del report
    result = dict(
        calls=count,
        u=expected,
        scan_render_s=round(perf_counter() - start, 2),
        rss_mib=round(
            getattr(
                psutil.Process().memory_info(),
                "peak_wset",
                psutil.Process().memory_info().rss,
            )
            / 2**20
        ),
    )
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel="msedge")
        tab = b.new_page(offline=True, viewport=dict(width=1366, height=768))
        errors = []
        tab.on("pageerror", lambda e: errors.append(str(e)))
        tab.set_default_timeout(120000)
        tab.goto(html.resolve().as_uri())
        result["edge"] = b.version
        tab.wait_for_function("""() => !document.documentElement.classList.contains('opening') ||
            performance.getEntriesByName('report-error').length""")
        assert not tab.evaluate("performance.getEntriesByName('report-error').length")
        result["ready_ms"] = round(
            tab.evaluate(
                "performance.getEntriesByName('report-ready')[0]?.startTime ?? performance.now()"
            )
        )
        result["load_ms"] = round(
            tab.evaluate(
                "performance.getEntriesByName('overview-painted')[0]?.startTime ?? performance.now()"
            )
        )
        result["open_ms"] = round(
            tab.evaluate("""async () => {
          const t=performance.now();
          $("growth").open=true;
          $("growthScope").value="view";
          $("growthScope").onchange();
          await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
          return performance.now()-t;
        }""")
        )
        values = tab.evaluate(
            """async cycles=>{
          const samples=[];
          for(let i=0;i<cycles;i++) for(const date of ["2026-01-16","2026-01-01"]){
            const t=performance.now();
            $("d0").value=date;
            draw();
            await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
            samples.push([performance.now()-t,view.length,sum(view),document.querySelector(".gainPages summary").textContent]);
          }
          return samples;
        }""",
            cycles,
        )
        mid = count // 2
        half_u = sum(s - c for s, c in map(usage, range(mid, count)))
        half_pairs = sum(i // 48 % 3 != 0 and i - 48 >= mid for i in range(mid, count))
        for offset, goal in enumerate((half_pairs, pairs)):
            subset = values[offset::2]
            for _, length, u, caption in subset:
                assert length == (count if offset else mid)
                assert u == (expected if offset else half_u)
                assert int("".join(filter(str.isdigit, caption))) == goal
            result[("half_ms", "all_ms")[offset]] = round(
                median(row[0] for row in subset)
            )
        tab.click(".gainPages > summary")
        tab.locator(".gainPages .line button").last.press("Enter")
        target = tab.locator(".gainCall").first
        target.press("Enter")
        tab.wait_for_selector("#panel[open]")
        tab.keyboard.press("Escape")
        assert target.evaluate("b=>b===document.activeElement")
        assert tab.inner_text(".gainPages [role=status]").startswith("11")
        result["js_mib"] = round(
            tab.evaluate("performance.memory.usedJSHeapSize") / 2**20
        )
        with tab.expect_download() as download:
            tab.click("#csv")
        verify_csv(download.value.path(), count, expected)
        assert not errors, errors
        b.close()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("--calls", type=int)
    parser.add_argument("--cycles", type=int, default=5)
    args = parser.parse_args()
    if args.cycles < 1:
        parser.error("Positive cycles required")
    if args.calls is None:
        for count in (100000, 250000, 500000):
            subprocess.run(
                [
                    sys.executable,
                    __file__,
                    str(args.parent),
                    "--calls",
                    str(count),
                    "--cycles",
                    str(args.cycles),
                ],
                check=True,
            )
    else:
        if args.calls < 1000 or args.calls % 2 or args.calls > 500000:
            parser.error("Use an even count from 1000 to 500000")
        with TemporaryDirectory(dir=args.parent) as tmp:
            print(json.dumps(benchmark(Path(tmp), args.calls, args.cycles)), flush=True)
