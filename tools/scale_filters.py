"""Exercise the offline UI at a specified synthetic call count and day span."""

import argparse
from datetime import UTC, datetime
from pathlib import Path

import orjson
from benchmark import filters

from ai_black_box.analytics import Ledger
from ai_black_box.report import render


def generate(folder, count, days):
    """Spread calls over 48 streams and the requested number of calendar days."""
    start = 1767225600000
    span = days * 86400000
    folder.mkdir(exist_ok=False)
    for j in range(min(count, 48)):
        owner = str(j)
        with (folder / f"{owner}.jsonl").open("wb") as file:
            file.write(
                orjson.dumps(dict(type="session_meta", payload=dict(id=owner))) + b"\n"
            )
            for i in range(j, count, 48):
                stamp = datetime.fromtimestamp((start + i * span // count) / 1000, UTC)
                payload = dict(
                    thread_id=owner,
                    response_id=str(i),
                    turn_id=str(i // 144),
                    usage=dict(
                        input_tokens=130000,
                        cached_input_tokens=(i * 7919) % 130000,
                        output_tokens=300,
                    ),
                )
                file.write(
                    orjson.dumps(
                        dict(
                            type="token_usage_record",
                            timestamp=stamp.isoformat(),
                            payload=payload,
                        )
                    )
                    + b"\n"
                )
    report = Ledger([folder], start, start + span, "UTC").report()
    if report["warnings"] or report["totals"]["calls"] != count:
        raise ValueError("Synthetic call count or coverage mismatch")
    if not any(x["class"] == "A" for x in report["calls"]):
        raise ValueError("No class A calls. Increase the day span or reduce calls.")
    return render(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--days", type=int, required=True)
    parser.add_argument("--calls", type=int, required=True)
    parser.add_argument("--cycles", type=int, default=5)
    args = parser.parse_args()
    if min(args.days, args.calls, args.cycles) < 1:
        parser.error("Use positive days, calls and cycles.")
    args.folder.mkdir(parents=True, exist_ok=False)
    html = args.folder / "report.html"
    html.write_text(
        generate(args.folder / "logs", args.calls, args.days), encoding="utf8"
    )
    print(
        "days calls MiB", args.days, args.calls, round(html.stat().st_size / 2**20, 2)
    )
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge")
        tab = browser.new_page(viewport={"width": 1366, "height": 768}, offline=True)
        tab.goto(html.resolve().as_uri(), timeout=120000)
        tab.wait_for_selector("#inspect", timeout=30000)
        print("load to inspect ms", round(tab.evaluate("performance.now()"), 1))
        browser.close()
    filters(html, args.cycles)
