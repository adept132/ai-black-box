"""Validate a missing fact against a caller-supplied, pre-edit source view."""

import argparse
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from context_reader import DECL, IDENT, SKIP, require
from diagnostic_replay import FRAME, LOCATION
from lab_acceptance import unique

FACTS = (
    "location",
    "continuation",
    "definition",
    "caller",
    "writer",
    "reader",
    "normalizer",
    "contract",
)


def safe(path):
    return (
        isinstance(path, str)
        and path.isprintable()
        and path
        and not any(c in path for c in "\\:")
        and all(
            part and part.strip() == part and part not in (".", "..")
            for part in path.split("/")
        )
    )


@dataclass(frozen=True)
class Decision:
    code: str
    fact: str | None = None
    path: str | None = None
    line: int | None = None
    symbol: str | None = None


class View:
    """Trusted input only. Spans are zero-based, half-open. Requests use 1-based lines."""

    def __init__(self, documents, spans, log):
        require(isinstance(documents, dict) and documents and isinstance(log, str))
        require(isinstance(spans, list))
        self.lengths = {}
        self.visible = defaultdict(set)
        self.aliases = defaultdict(set)
        self.symbols = set(IDENT.findall(log))
        self.defs = defaultdict(list)
        for path, lines in documents.items():
            require(safe(path) and isinstance(lines, list))
            self.lengths[path] = len(lines)
            for i, line in enumerate(lines, 1):
                require(isinstance(line, str) and not any(c in line for c in "\r\n"))
                if m := DECL.match(line):
                    self.defs[m[2]].append((path, i))
        for span in spans:
            require(isinstance(span, (list, tuple)) and len(span) == 3)
            path, start, end = span
            require(
                path in documents
                and type(start) is type(end) is int
                and 0 <= start < end <= self.lengths[path]
            )
            self.aliases[path].add(path)
            self.visible[path].update(range(start + 1, end + 1))
            for line in documents[path][start:end]:
                self.symbols.update(IDENT.findall(line))
        for raw, n in self._frames(log):
            path = raw.replace("\\", "/").removeprefix("./")
            if not safe(path) or len(n) > 9:
                continue
            matches = self._matches(path)
            if len(matches) == 1 and 0 < int(n) <= self.lengths[matches[0]]:
                self.visible[matches[0]].add(int(n))
                self.aliases[matches[0]].add(path)

    @staticmethod
    def _frames(log):
        yield from FRAME.findall(log)
        for match in LOCATION.finditer(log):
            path, n = re.fullmatch(r"(.+?):(\d+)(?::\d+)?", match[0]).groups()
            yield path, n

    def _matches(self, path):
        return [p for p in self.lengths if p == path or p.endswith("/" + path)]

    def check(self, request):
        if not isinstance(request, dict) or request.get("fact") not in FACTS:
            return Decision("invalid")
        fact = request["fact"]
        fields = request.keys() - {"fact"}
        if fields == {"symbol"}:
            symbol = request["symbol"]
            if (
                not isinstance(symbol, str)
                or not IDENT.fullmatch(symbol)
                or symbol in SKIP
                or fact in ("location", "continuation")
            ):
                return Decision("invalid")
            if symbol not in self.symbols:
                return Decision("unseen")
            defs = self.defs.get(symbol, ())
            if not defs:
                return Decision("unresolved")
            if len(defs) != 1:
                return Decision("ambiguous")
            path, line = defs[0]
            return Decision("verified", fact, path, line, symbol)
        if fields not in ({"path"}, {"path", "line"}) or fact == "definition":
            return Decision("invalid")
        path = request["path"]
        if not safe(path):
            return Decision("invalid")
        matches = self._matches(path)
        if not matches:
            return Decision("unseen")
        if len(matches) != 1:
            return Decision("ambiguous")
        if not any(
            alias == path or alias.endswith("/" + path)
            for alias in self.aliases.get(matches[0], ())
        ):
            return Decision("unseen")
        path = matches[0]
        line = request.get("line")
        if "line" in request:
            if type(line) is not int or not 1 <= line <= self.lengths[path]:
                return Decision("invalid")
            if line not in self.visible[path]:
                return Decision("unseen")
        elif fact == "continuation":
            return Decision("invalid")
        return Decision("verified", fact, path, line)


def check_response(view, response):
    require(
        isinstance(response, dict)
        and response.get("status") == "empty"
        and response.get("empty_reason") == "need_context"
        and response.get("result") is None
        and response.get("edits", []) == []
    )
    if "context_request" not in response:
        return Decision("missing")
    return view.check(response["context_request"])


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("view", type=Path)
    parser.add_argument("response", type=Path)
    args = parser.parse_args()
    try:
        decision = check_response(View(**read(args.view)), read(args.response))
        print(json.dumps(dict(code=decision.code, fact=decision.fact)))
        if decision.code != "verified":
            raise SystemExit(1)
    except (OSError, TypeError, ValueError, KeyError, RecursionError):
        parser.error("Invalid context request inputs")
