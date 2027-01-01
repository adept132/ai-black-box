"""Freeze a private retrieval panel before loading historical edit coordinates."""

import argparse
import gzip
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from context_reader import CALL, DECL, SKIP, Context, require, words
from context_request import read
from context_round import INITIAL_LIMIT, initial_code, plan_additions
from context_supplement import LIMIT, SourceView
from lab_acceptance import unique


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def initial(documents, terms, budget):
    reader = Context(documents, terms, budget, depth=4)
    reader.run()
    return [(s["path"], s["start"] - 1, s["end"]) for s in reader.steps]


def propose(view, spans, terms):
    """Proxy requests use only the query and already displayed lines."""
    query = words(" ".join(terms))
    declarations = set()
    calls = {}
    candidates = []
    for path, a, b in spans:
        lines = view.lines[path]
        for i in range(a, b):
            line = lines[i]
            m = DECL.match(line)
            if m:
                declarations.add(m[2])
                weight = len(words(m[2]) & query)
                if weight and m[1] in ("def", "function", "const", "let", "var"):
                    candidates.append((-weight, 0, path, i + 1))
            for name in CALL.findall(line):
                weight = len(words(name) & query)
                if weight and name not in SKIP:
                    calls[name] = weight
    candidates.extend(
        (-n, 1, name, 0) for name, n in calls.items() if name not in declarations
    )
    return [
        dict(fact="definition", symbol=name)
        if kind
        else dict(fact="continuation", path=name, line=line)
        for _, kind, name, line in sorted(candidates)[:2]
    ]


def compare(documents, terms):
    a = initial(documents, terms, INITIAL_LIMIT)
    b = initial(documents, terms, INITIAL_LIMIT + LIMIT)
    view = SourceView(documents, a, "")
    first = initial_code(view, a)
    requests = propose(view, a, terms)
    parts = plan_additions(
        view, dict(status="empty", empty_reason="need_context"), requests
    )
    extra = [p.span for p in parts if p.span]
    require(sum(len(p.text) for p in parts) <= LIMIT)

    def record(spans, cap):
        coords = set()
        chunks = []
        for p, i, j in spans:
            require(
                0 <= i < j <= len(documents[p])
                and all((p, n) not in coords for n in range(i, j))
            )
            coords.update((p, n) for n in range(i, j))
            chunks.append(f"{p} L{i + 1}-{j}\n" + "\n".join(documents[p][i:j]) + "\n")
        text = "".join(chunks)
        require(len(text) <= cap)
        return dict(spans=spans, chars=len(text), sha256=digest(text.encode()))

    result = dict(
        A=record(a, INITIAL_LIMIT),
        B=record(b, 6000),
        C=record(a + extra, 6000),
        decisions=[p.summary() for p in parts],
    )
    require(
        result["C"]["sha256"]
        == digest((first + "".join(p.text for p in parts)).encode())
    )
    return result


def retrieve(manifest):
    items = read(manifest)
    require(isinstance(items, dict) and items)
    result = {}
    for key, pin in sorted(items.items()):
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key))
        raw = (manifest.parent / (key + ".gz")).read_bytes()
        require(digest(raw) == pin)
        task = json.loads(gzip.decompress(raw), object_pairs_hook=unique)
        require(isinstance(task, dict) and set(task) == {"documents", "terms"})
        result[key] = compare(**task)
    return dict(protocol=1, manifest=digest(encode(items)), tasks=result)


def freeze(manifest, output):
    data = encode(retrieve(manifest))
    with output.open("xb") as f:
        f.write(data)
    return digest(data)


def hits(span, regions):
    p, i, j = span
    return {
        k
        for k, (path, a, b) in enumerate(regions)
        if p == path and i < max(a + 1, b) and j > a
    }


def evaluate(row, regions):
    require(isinstance(regions, list) and regions)
    for path, a, b in regions:
        require(
            isinstance(path, str) and path and type(a) is type(b) is int and 0 <= a <= b
        )
    require(len({tuple(r) for r in regions}) == len(regions))
    first = row["A"]["spans"]
    require(row["C"]["spans"][: len(first)] == first)
    result = {}
    for mode in "ABC":
        data = row[mode]
        spans = data["spans"]
        seen = set()
        redundant = 0
        for span in spans:
            found = hits(span, regions)
            redundant += int(not (found - seen))
            seen.update(found)
        file_hit = bool({p for p, _, _ in spans} & {p for p, _, _ in regions})
        repeated = row["A"]["chars"] if mode == "C" and len(spans) > len(first) else 0
        result[mode] = dict(
            chars=data["chars"],
            delivered_chars=data["chars"] + repeated,
            missing_file=int(not file_hit),
            wrong_lines=int(file_hit and not seen),
            windows=len(spans),
            redundant=redundant,
            regions=len(seen),
            missed=len(regions) - len(seen),
            any_hit=int(bool(seen)),
            all_hit=int(len(seen) == len(regions)),
            miss=int(not seen),
        )
    a, c = result["A"], result["C"]
    result["extra"] = dict(
        chars=c["chars"] - a["chars"],
        windows=c["windows"] - a["windows"],
        redundant=c["redundant"] - a["redundant"],
        requests=len(row["decisions"]),
        no_request=int(not row["decisions"]),
        skipped=sum(d["code"] != "added" for d in row["decisions"]),
        expanded=int(c["windows"] > a["windows"]),
        improved=int(c["regions"] > a["regions"]),
    )
    return result


def grade(output, pin, reference):
    data = output.read_bytes()
    require(digest(data) == pin)
    panel = json.loads(data, object_pairs_hook=unique)
    require(panel["protocol"] == 1 and panel["tasks"])
    refs = read(reference)
    require(isinstance(refs, dict) and refs.keys() == panel["tasks"].keys())
    totals = {m: Counter() for m in ("A", "B", "C", "extra")}
    pairs = {m: Counter() for m in ("B-A", "C-A", "C-B")}
    for key, row in panel["tasks"].items():
        result = evaluate(row, refs[key])
        for mode, values in result.items():
            totals[mode].update(values)
        for name, counter in pairs.items():
            delta = result[name[0]]["regions"] - result[name[2]]["regions"]
            counter["win" if delta > 0 else "loss" if delta < 0 else "tie"] += 1
    return dict(tasks=len(refs), totals=totals, pairs=pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    lock = commands.add_parser("freeze")
    lock.add_argument("manifest", type=Path)
    lock.add_argument("output", type=Path)
    score = commands.add_parser("grade")
    score.add_argument("output", type=Path)
    score.add_argument("pin")
    score.add_argument("reference", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "freeze":
            print(freeze(args.manifest, args.output))
        else:
            print(
                json.dumps(grade(args.output, args.pin, args.reference), sort_keys=True)
            )
    except (
        ValueError,
        OSError,
        EOFError,
        KeyError,
        TypeError,
        RecursionError,
        AttributeError,
    ):
        parser.error("Invalid blind comparison")
