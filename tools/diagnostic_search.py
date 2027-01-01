"""Offline comparison on supplied pre-edit documents. Never open a path from a log."""

import argparse
import ast
import json
import re
from collections import Counter
from copy import copy
from pathlib import Path
from time import perf_counter

from context_reader import Context, require
from diagnostic_replay import FRAME, LOCATION
from lab_acceptance import unique


def locate(documents, log):
    """First unambiguous in-snapshot coordinate in console order."""
    require(isinstance(log, str))
    paths = {p: p.replace("\\", "/") for p in documents}
    skipped = Counter()
    for line in log.splitlines():
        matches = [(m.start(), m[1], m[2]) for m in FRAME.finditer(line)]
        for m in LOCATION.finditer(line):
            path, number = re.match(r"(.+?):(\d+)(?::\d+)?$", m[0]).groups()
            matches.append((m.start(), path, number))
        for _, raw, n in sorted(matches):
            path = raw.replace("\\", "/").removeprefix("./")
            if ".." in path.split("/") or len(n) > 9 or not int(n):
                skipped["invalid"] += 1
                continue
            absolute = path.startswith("/") or re.match("^[A-Za-z]:/", path)
            candidates = [
                p
                for p, s in paths.items()
                if path == s
                or (absolute and path.endswith("/" + s))
                or (not absolute and s.endswith("/" + path))
            ]
            if len(candidates) != 1:
                skipped["ambiguous" if candidates else "outside"] += 1
                continue
            p = candidates[0]
            if int(n) > len(documents[p]):
                skipped["invalid"] += 1
                continue
            return (p, int(n) - 1), skipped
    return None, skipped


def python_functions(path, lines):
    if not path.endswith(".py"):
        return []
    try:
        tree = ast.parse("\n".join(lines))
    except (SyntaxError, ValueError, RecursionError):
        return []
    return [
        (
            min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1,
            node.end_lineno,
        )
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]


class Reader(Context):
    anchor = None
    boundary = None
    function_status = "off"

    def _candidates(self, action, symbol):
        options = super()._candidates(action, symbol)
        if self.anchor and not self.steps:
            return [(self.anchor, "diagnostic"), *options]
        return options

    def _window(self, pos, cap, forward):
        if self.boundary and not self.steps:
            p, i = pos
            spans = self.boundary(p, self.docs[p])
            require(
                all(
                    type(a) is int
                    and type(b) is int
                    and 0 <= a < b <= len(self.docs[p])
                    for a, b in spans
                )
            )
            inside = [(b - a, a, b) for a, b in spans if a <= i < b]
            self.function_status = "unavailable"
            if inside:
                _, a, b = min(inside)
                text = f"{p} L{a + 1}-{b}\n" + "\n".join(self.docs[p][a:b]) + "\n"
                if len(text) <= self.limit:
                    self.function_status = "whole"
                    return dict(
                        path=p, start=a + 1, end=b, text=text, characters=len(text)
                    )
                self.function_status = "too_large"
        return super()._window(pos, cap, forward)


def compare(documents, terms, log, cap=4000, functions=python_functions):
    start = perf_counter()
    index = Reader(documents, terms, cap)
    index_ms = (perf_counter() - start) * 1000
    start = perf_counter()
    anchor, skipped = locate(documents, log)
    lookup_ms = (perf_counter() - start) * 1000
    modes = {}
    for name, diagnostic, whole in [
        ("adaptive", False, False),
        ("diagnostic", True, False),
        ("function", False, True),
        ("combined", True, True),
    ]:
        started = perf_counter()
        reader = copy(index)
        reader.steps = []
        reader.seen = index.seen.copy()
        reader.anchor = anchor if diagnostic else None
        reader.boundary = functions if whole else None
        reader.run()
        spans = []
        seen = set()
        for s in reader.steps:
            p, a, b = s["path"], s["start"] - 1, s["end"]
            coords = {(p, i) for i in range(a, b)}
            require(not coords.intersection(seen))
            seen.update(coords)
            spans.append((p, a, b))
        require(reader.used == sum(len(s["text"]) for s in reader.steps) <= cap)
        modes[name] = dict(
            spans=spans,
            chars=reader.used,
            reads=len(spans),
            anchored=bool(reader.steps and reader.steps[0]["reason"] == "diagnostic"),
            boundary=reader.function_status,
            ms=(perf_counter() - started) * 1000,
        )
    return dict(
        modes=modes,
        skipped=dict(skipped),
        resolved=anchor is not None,
        index_ms=index_ms,
        lookup_ms=lookup_ms,
    )


def grade(spans, targets):
    """Score only after retrieval. Half-open coordinates on the old snapshot."""
    require(targets)
    hits = [
        any(
            path == p and start < max(a + 1, b) and end > a
            for path, start, end in spans
        )
        for p, a, b in targets
    ]
    return dict(
        file=bool({s[0] for s in spans} & {t[0] for t in targets}),
        line=any(hits),
        regions=sum(hits),
        total=len(hits),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.snapshot.read_bytes(), object_pairs_hook=unique)
        require(set(data) == {"documents", "terms", "log"})
        report = compare(**data)
        for mode in report["modes"].values():
            del mode["spans"]
        print(json.dumps(report, sort_keys=True))
    except (OSError, ValueError, TypeError, RecursionError):
        parser.error("Invalid diagnostic search data")
