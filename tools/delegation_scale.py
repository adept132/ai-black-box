"""End-to-end wide delegation benchmark. Each size uses a fresh process."""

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


def stamp_ms(i, count):
    day = i * 30 // count
    return START + day * DAY + (i - (day * count + 29) // 30) * 1000


def usage(i):
    size = 130000 + (i // 48 % 3) * 200
    return size, (i * 7919) % 130000


def generate(folder, count):
    folder.mkdir()
    expected = 0
    (folder / "src").mkdir()
    for j in range(48):
        with (folder / f"{j}.jsonl").open("wb") as f:

            def emit(kind, payload, stamp=None):
                f.write(
                    orjson.dumps(dict(type=kind, payload=payload, timestamp=stamp))
                    + b"\n"
                )

            emit(
                "session_meta",
                dict(id=str(j), cwd=str(folder), parent_thread_id="0" if j else None),
            )
            emit("turn_context", dict(model="fixture"))
            for i in range(j, count, 48):
                size, cached = usage(i)
                expected += size - cached
                stamp = datetime.fromtimestamp((stamp_ms(i, count)) / 1000, UTC)
                emit(
                    "token_usage_record",
                    dict(
                        thread_id=str(j),
                        response_id=str(i),
                        turn_id=str(i // 2880),
                        root_turn_id=f"{i // 2880}-{j // 3}",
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
            i = (stamp - START) % DAY // 1000 + (
                (stamp - START) // DAY * count + 29
            ) // 30
            assert 0 <= i < count and not seen[i] and stamp_ms(i, count) == stamp
            seen[i] = 1
            size, cached = usage(i)
            assert (int(row[inp]), int(row[cache]), int(row[u])) == (
                size,
                cached,
                size - cached,
            )
            total += int(row[u])
    assert all(seen) and total == expected


def measure_filters(tab, count, cycles, expected, result, prefix):
    half_u = sum(size - cache for size, cache in map(usage, range(count // 2, count)))
    times = {"half": [], "full": []}
    for _ in range(cycles):
        for key, date in [("half", "2026-01-16"), ("full", "2026-01-01")]:
            ms, length, total = tab.evaluate(
                """async date=>{
                  const t=performance.now();
                  $("d0").value=date;
                  draw();
                  await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
                  return [performance.now()-t,view.length,sum(view)]
                }""",
                date,
            )
            assert length == (count if key == "full" else count // 2)
            assert total == (expected if key == "full" else half_u)
            times[key].append(round(ms))
    for k, v in times.items():
        result[prefix + k] = [v[0], median(v)]
        result[prefix + k + "_samples"] = v


def benchmark(root, count, cycles):
    logs = root / "logs"
    expected = generate(logs, count)
    start = perf_counter()
    report = Ledger([logs], START, START + 30 * DAY, "UTC").report(release_records=True)
    assert not report["warnings"] and report["totals"]["calls"] == count
    assert report["totals"]["uncached"] == expected
    # 47 children, three streams per task, 60 calls per stream per task.
    data = report["delegation"]
    assert data["snapshot"]["all"]["peak_streams"] == 48
    assert data["snapshot"]["all"]["pairs"] > 0
    html = root / "report.html"
    html.write_bytes(
        render(
            report,
            release_calls=True,
            as_bytes=True,
            lang="en" if count == 250000 else "ru",
        )
    )
    fragments = sum(e["fragments"] for e in data["episodes"])
    del data
    del report
    result = dict(
        calls=count,
        html_mib=round(html.stat().st_size / 2**20, 2),
        fragments=fragments,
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
        tab.locator("html:not(.opening) #cards").wait_for()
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
        tab.evaluate("window.openStart=performance.now()")
        tab.click("#delegation > summary")
        tab.click("#reviewQueue > summary")
        tab.wait_for_selector(".queueCard")
        result["open_ms"] = round(tab.evaluate("performance.now()-openStart"))
        measure_filters(tab, count, cycles, expected, result, "")
        target = tab.locator(".queueSide button").first
        target.press("Enter")
        tab.keyboard.press("Escape")
        assert target.evaluate("b=>b===document.activeElement")
        result["js_mib"] = round(
            tab.evaluate("performance.memory.usedJSHeapSize") / 2**20
        )
        with tab.expect_download() as download:
            tab.click("#csv")
        verify_csv(download.value.path(), count, expected)
        # A new document starts with its own selection cache and a closed queue.
        tab.reload()
        tab.locator("html:not(.opening) #cards").wait_for()
        assert not tab.locator("#reviewQueue[open]").count()
        measure_filters(tab, count, cycles, expected, result, "closed_")
        assert not errors, errors
        b.close()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=Path)
    parser.add_argument("--calls", type=int)
    parser.add_argument("--cycles", type=int, default=3)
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
