"""Local fixed-window replay. Keep source and grader records separate."""

import argparse
import json
from collections import Counter
from pathlib import Path
from time import perf_counter

from lab_acceptance import unique
from review_pairs import windows


def require(ok):
    if not ok:
        raise ValueError("Invalid retrieval evidence")


def replay(documents, terms, *, budget=8000, counts=(1, 5), timings=None):
    require(type(budget) is int and 0 < budget <= 8000)
    require(counts in ((1,), (5,), (1, 5)))
    require(
        isinstance(documents, dict) and documents and isinstance(terms, list) and terms
    )
    require(all(isinstance(x, str) and x.strip() for x in terms))
    for path, lines in documents.items():
        require(
            isinstance(path, str)
            and path.strip()
            and len(path.splitlines()) == 1
            and path == path.strip()
        )
        require(
            isinstance(lines, list)
            and all(
                isinstance(line, str) and "\n" not in line and "\r" not in line
                for line in lines
            )
        )
    ranked = windows(documents, terms, len(documents), 100)
    ranks = {p: i for i, (p, _, _) in enumerate(ranked, 1)}
    ranks.update({p: None for p in documents if p not in ranks})
    result = {}
    for count in counts:
        excerpts = []
        size = 0
        for path, a, b in ranked[:count]:
            start = perf_counter()
            lines = documents[path]
            peak = max(
                range(a, b), key=lambda i: sum(w in lines[i].lower() for w in terms)
            )
            left = right = peak
            for i in sorted(range(a, b), key=lambda i: abs(i - peak)):
                x, y = min(left, i), max(right, i + 1)
                text = "\n".join(lines[x:y])
                cost = len(f"{path} L{x + 1}\n{text}\n")
                if cost > budget // count:
                    break
                left, right = x, y
                used = cost
            if right > left:
                if timings is not None:
                    timings.append((perf_counter() - start) * 1000)
                size += used
                excerpts.append(
                    dict(
                        path=path,
                        start=left,
                        end=right,
                        text="\n".join(lines[left:right]),
                    )
                )
        result[str(count)] = dict(limit=count, excerpts=excerpts, characters=size)
    return ranks, result


def diagnose(ranks, selection, targets, observations=()):
    """Offline only. A hit means overlap, not sufficiency or correctness."""
    require(isinstance(targets, list) and targets)
    require(isinstance(observations, (list, tuple)))
    reasons = {
        "file": "locate_file",
        "symbol": "locate_definition",
        "line": "expand_symbol",
        "unknown": "inspect_scope",
        "hit": "verify_contract",
    }
    observed = {
        "wrong_subsystem": "trace_entrypoint",
        "missing_dependency": "follow_dependency",
    }
    require(all(x in observed for x in observations))
    indexed = {x["path"]: x for x in selection["excerpts"]}
    detail = []
    for target in targets:
        p = target["path"]
        require(isinstance(p, str) and p.strip())
        require(isinstance(target["change"], (list, tuple)))
        start, end = target["change"]
        require(type(start) is int and type(end) is int and 0 <= start <= end)
        scope = target.get("scope")
        if scope is not None:
            require(isinstance(scope, (list, tuple)))
            lo, hi = scope
            require(type(lo) is int and type(hi) is int and 0 <= lo <= start < hi)
        excerpt = indexed.get(p)
        stage = "file"
        if excerpt:
            a, b = excerpt["start"], excerpt["end"]
            if a <= start < b or start < a < end:
                stage = "hit"
            elif scope is None:
                stage = "unknown"
            elif a < hi and b > lo:
                stage = "line"
            else:
                stage = "symbol"
        cause = stage
        reason = reasons[stage]
        if stage == "file":
            if p not in ranks:
                cause, reason = "unavailable", "check_source_scope"
            elif ranks[p] is None:
                cause, reason = "no_terms", "check_vocabulary"
            elif ranks[p] <= selection["limit"]:
                cause, reason = "oversized", "check_line_budget"
            else:
                cause = "below_cutoff"
        detail.append(dict(stage=stage, rank=ranks.get(p), cause=cause, reason=reason))
    stages = {d["stage"] for d in detail}
    best = next(s for s in ("hit", "line", "unknown", "symbol", "file") if s in stages)
    requests = sorted(
        {observed[x] for x in observations}
        | {d["reason"] for d in detail if d["stage"] != "hit"}
    )
    return dict(
        stage=best,
        characters=selection["characters"],
        changes=detail,
        observations=sorted(set(observations)),
        requests=requests or ["verify_contract"],
    )


def analyze(row):
    ranks, results = replay(row["documents"], row["terms"])
    events = row.get("observations", {})
    require(isinstance(events, dict) and set(events) <= {"1", "5"})
    return {
        k: diagnose(ranks, v, row["targets"], events.get(k, []))
        for k, v in results.items()
    }


def summarize(rows):
    require(isinstance(rows, list) and rows)
    out = {
        k: dict(
            tasks=Counter(),
            changes=Counter(),
            causes=Counter(),
            observations=Counter(),
            requests=Counter(),
            characters=0,
        )
        for k in ("1", "5")
    }
    for row in rows:
        for k, item in analyze(row).items():
            totals = out[k]
            totals["tasks"][item["stage"]] += 1
            totals["changes"].update(d["stage"] for d in item["changes"])
            totals["causes"].update(d["cause"] for d in item["changes"])
            totals["observations"].update(item["observations"])
            totals["requests"].update(item["requests"])
            totals["characters"] += item["characters"]
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        print(
            json.dumps(
                summarize(
                    json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)
                ),
                sort_keys=True,
            )
        )
    except (OSError, TypeError, ValueError, KeyError, RecursionError):
        parser.error("Invalid search replay")
