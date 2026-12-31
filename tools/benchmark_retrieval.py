"""Benchmark local source retrieval without printing paths, terms or snippets."""

import argparse
import json
import subprocess
from pathlib import Path
from time import perf_counter

from lab_acceptance import unique
from retrieval_controls import FullText, Symbols, excerpts, merge, scan


def mirror(docs, terms, probe, changed):
    entry = Path(__file__).resolve().with_name("spanner_mirror.cjs")
    payload = [dict(docs=docs, q=terms), dict(docs={probe: changed}, q=["abbprobe"])]
    result = subprocess.run(
        ["node", "--permission", "--allow-fs-read=.", entry.name],
        cwd=entry.parent,
        input="".join(json.dumps(x) + "\n" for x in payload),
        encoding="utf8",
        capture_output=True,
        timeout=240,
        check=True,
    )
    build, update = map(json.loads, result.stdout.splitlines())
    return [(h["path"], h["line"]) for h in build["hits"]], dict(
        build_ms=build["build"],
        query_ms=build["query"],
        update_ms=update["build"],
        fresh=any(h["path"] == probe for h in update["hits"]),
        errors=build["errors"] + update["errors"],
    )


def benchmark(sample, spanner=False):
    original = sample["docs"]
    terms = sample["terms"]
    if not (
        isinstance(original, dict)
        and original
        and all(
            p.endswith((".py", ".ts", ".tsx"))
            and isinstance(v, str)
            and "abbprobe" not in v.lower()
            for p, v in original.items()
        )
        and isinstance(terms, list)
        and terms
        and all(isinstance(t, str) and t.strip() for t in terms)
    ):
        raise ValueError
    terms = [x.lower() for x in terms]
    docs = {p: v.splitlines() for p, v in sorted(original.items())}
    probe = next(iter(docs))
    changed = (
        ("def abbprobe(): pass" if probe.endswith(".py") else "function abbprobe() {}")
        + "\n"
        + original[probe]
    )
    hits = {}
    stats = {}
    for mode in "AB":
        start = perf_counter()
        hits[mode] = scan(docs, terms, mode == "B")
        stats[mode] = dict(
            build_ms=0, update_ms=0, query_ms=(perf_counter() - start) * 1000
        )
    for mode, cls in (("F", FullText), ("I", Symbols)):
        start = perf_counter()
        idx = cls(docs)
        ready = perf_counter()
        hits[mode] = idx.search(terms)
        end = perf_counter()
        idx.replace(probe, changed.splitlines())
        elapsed = perf_counter() - end
        stats[mode] = dict(
            build_ms=1000 * (ready - start),
            query_ms=1000 * (end - ready),
            update_ms=1000 * elapsed,
            fresh=any(p == probe for p, _ in idx.search(["abbprobe"])),
        )
    if spanner:
        hits["C"], stats["C"] = mirror(original, terms, probe, changed)
    for combo, base in (("D", "C"), ("G", "F"), ("J", "I")):
        if base not in hits:
            continue
        start = perf_counter()
        hits[combo] = merge(hits["B"], hits[base])
        stats[combo] = dict(
            stats[base],
            query_ms=stats["B"]["query_ms"]
            + stats[base]["query_ms"]
            + 1000 * (perf_counter() - start),
        )
    for mode, ranked in hits.items():
        spans = excerpts(docs, ranked)
        stats[mode].update(
            windows=len(spans), chars=sum(len(s) for _, _, _, s in spans)
        )
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--spanner", action="store_true")
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                benchmark(
                    json.loads(args.snapshot.read_bytes(), object_pairs_hook=unique),
                    args.spanner,
                ),
                sort_keys=True,
            )
        )
    except (
        OSError,
        TypeError,
        ValueError,
        AttributeError,
        KeyError,
        RecursionError,
        subprocess.SubprocessError,
    ):
        parser.error("Invalid snapshot or unavailable local adapter")
