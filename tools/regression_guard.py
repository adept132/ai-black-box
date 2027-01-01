"""Compare two trusted source trees on identical, generated Codex sessions."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

import psutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
LIMITS = {"cold_ms": (1.5, 250), "repeat_ms": (1.5, 250), "rss_mib": (1.3, 24)}


def worker(source, logs):
    sys.path[:0] = [str(source / "src"), str(HERE)]
    from growth_scale import DAY, START

    from ai_black_box import analytics
    from ai_black_box.report import render

    if not Path(analytics.__file__).resolve().is_relative_to(source / "src"):
        raise RuntimeError("Wrong build")
    result = {}
    for phase in ("cold_ms", "repeat_ms"):
        t = perf_counter()
        report = analytics.Ledger([logs], START, START + 30 * DAY, "UTC").report()
        html = render(report)
        result[phase] = round(1000 * (perf_counter() - t), 2)
        mem = psutil.Process().memory_info()
        result["rss_mib"] = max(
            result.get("rss_mib", 0),
            round(getattr(mem, "peak_wset", mem.rss) / 2**20, 2),
        )
        if report["warnings"] or not html:
            raise RuntimeError("Incomplete benchmark")
        stable = [
            report[k]
            for k in (
                "schema_version",
                "rules_version",
                "calls",
                "totals",
                "groups",
                "coverage",
            )
        ]
        checksum = hashlib.sha256(
            json.dumps(stable, sort_keys=True, allow_nan=False).encode()
        ).hexdigest()
        if result.setdefault("digest", checksum) != checksum:
            raise RuntimeError("Repeated scan differs")
        result["totals"] = report["totals"]
        del report, stable, html
    print(json.dumps(result))


def compare(before, after):
    if not before or len(before) != len(after):
        raise ValueError("Unpaired runs")
    if len({x["digest"] for x in before + after}) != 1:
        raise ValueError("Numeric report changed")
    summary = {}
    for name, (factor, margin) in LIMITS.items():
        a, b = (median(x[name] for x in rows) for rows in (before, after))
        summary[name] = dict(
            previous=a,
            current=b,
            limit=round(a * factor + margin, 2),
            ok=b <= a * factor + margin,
        )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("--worker", type=Path)
    args = parser.parse_args()
    if args.worker:
        worker(args.previous.resolve(), args.worker)
        return
    sys.path.insert(0, str(HERE))
    from growth_scale import generate

    with TemporaryDirectory() as tmp:
        logs = Path(tmp) / "logs"
        expected = generate(logs, 25000)
        builds = (args.previous.resolve(), ROOT)
        samples = ([], [])
        for i in (0, 1, 1, 0, 0, 1):
            row = json.loads(
                subprocess.check_output(
                    [sys.executable, "-I", __file__, builds[i], "--worker", logs],
                    timeout=180,
                )
            )
            if row["totals"]["uncached"] != expected or row["totals"]["calls"] != 25000:
                raise ValueError("Unexpected fixture totals")
            samples[i].append(row)
        metrics = compare(*samples)
        print(
            json.dumps(dict(metrics=metrics, totals=samples[1][0]["totals"]), indent=2)
        )
        if not all(x["ok"] for x in metrics.values()):
            raise SystemExit("Performance regression")


if __name__ == "__main__":
    main()
