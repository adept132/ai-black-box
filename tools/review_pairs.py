"""Paired local review scoring and deterministic source-window replay."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from lab_acceptance import unique


def require(condition):
    if not condition:
        raise ValueError("Invalid paired review")


def windows(documents, terms, limit=5, radius=10):
    """One ranked window per file. Only search the supplied starting snapshot."""
    require(limit > 0 and radius >= 0 and terms and all(terms))
    ranked = []
    for path, lines in documents.items():
        scores = [
            sum(term.casefold() in line.casefold() for term in terms) for line in lines
        ]
        peak = max(scores, default=0)
        if not peak:
            continue
        i = scores.index(peak)
        ranked.append(
            (
                -peak,
                -sum(scores),
                path,
                max(0, i - radius),
                min(len(lines), i + radius + 1),
            )
        )
    return [row[2:] for row in sorted(ranked)[:limit]]


def checkpoint(requests, versions, read, previous=None):
    """Cache belongs to one task. Versions must come from a trusted snapshot."""
    saved = {}
    counts = Counter()
    for path, start, stop in requests:
        require(0 <= start < stop and path in versions)
        version = versions[path]
        require(isinstance(version, str) and len(version) == 64)
        key = (path, start, stop)
        old = (previous or {}).get(key)
        if old and old[0] == version:
            fragment = old[1]
            counts["reused"] += 1
        else:
            content = read(path)
            require(hashlib.sha256(content).hexdigest() == version)
            fragment = content.decode("utf8").splitlines(keepends=True)[start:stop]
            require(len(fragment) == stop - start)
            fragment = "".join(fragment)
            counts["reads"] += 1
            counts["invalidated"] += int(old is not None)
        saved[key] = (version, fragment)
        counts["characters"] += len(fragment)
    return saved, counts


def identifiers(values):
    require(
        isinstance(values, list)
        and all(isinstance(x, str) and x.strip() for x in values)
    )
    require(len(set(values)) == len(values))
    return set(values)


def score(data):
    """Inputs are adjudicated IDs, never inferred from free text."""
    require(
        set(data) == {"version", "pairs"}
        and type(data["version"]) is int
        and data["version"] == 1
    )
    pairs = data["pairs"]
    require(isinstance(pairs, list) and pairs)
    seen = set()
    arms = ("search", "reuse")
    totals = {
        arm: Counter(
            dict.fromkeys(
                (
                    "matched",
                    "missed",
                    "false_positives",
                    "rereads",
                    "stale",
                    "clean_cases",
                ),
                0,
            )
        )
        for arm in arms
    }
    worse = 0
    for case in pairs:
        require(set(case) == {"id", "truth", *arms})
        name = case["id"]
        require(isinstance(name, str) and name.strip() and name not in seen)
        seen.add(name)
        truth = identifiers(case["truth"])
        details = []
        for arm in arms:
            row = case[arm]
            require(
                set(row) == {"findings", "rereads", "stale", "complete"}
                and row["complete"] is True
            )
            require(
                all(type(row[k]) is int and row[k] >= 0 for k in ("rereads", "stale"))
            )
            found = identifiers(row["findings"])
            errors = (len(truth - found), len(found - truth), row["stale"])
            details.append(errors)
            totals[arm].update(
                matched=len(truth & found),
                missed=errors[0],
                false_positives=errors[1],
                rereads=row["rereads"],
                stale=row["stale"],
                clean_cases=int(not truth),
            )
        worse += int(any(b > a for a, b in zip(*details, strict=True)))
    return dict(pairs=len(seen), worse_pairs=worse, **totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                score(json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)),
                sort_keys=True,
            )
        )
    except (TypeError, KeyError, ValueError, OSError, RecursionError):
        parser.error("Invalid or incomplete review pairs")
