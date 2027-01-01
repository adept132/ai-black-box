"""Budgeted navigation of an explicitly supplied, local source snapshot."""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path
from time import perf_counter

from lab_acceptance import unique

NAME = r"[A-Za-z_$][\w$]*"
IDENT = re.compile(NAME)
DECL = re.compile(
    r"^\s*(?:(?:export|default|async|declare|abstract|public|private|static)\s+)*(def|function|class|type|interface|enum|const|let|var)\s+("
    + NAME
    + r")"
)
CALL = re.compile(r"(?<![\w$])(" + NAME + r")\s*\(")
HANDLER = re.compile(
    r"^\s*(?:except\s*\*?\s*|case\s+)(\([^)]+\)|[\w.]+)"
    r"|\b(?:instanceof\s+|catch\s*\(\s*(?:\w+\s*:\s*)?)([\w.]+)"
)
PARTS = re.compile(r"[A-Z]+(?=[A-Z][a-z]|$)|[A-Z]?[a-z]+|[A-Z]+|\d+|[^\W\d_a-zA-Z]+")
SKIP = {
    "for",
    "if",
    "while",
    "switch",
    "return",
    "function",
    "catch",
    "super",
    "print",
    "len",
    "str",
    "dict",
    "list",
    "get",
    "set",
    "map",
    "filter",
}
ACTIONS = {"definition", "caller", "type", "handler", "continue", "alternative"}


def require(test):
    if not test:
        raise ValueError("Invalid context request")


def words(text):
    return {p.lower() for p in PARTS.findall(text)}


class Context:
    def __init__(self, documents, terms, budget=8000, *, depth=4):
        require(type(depth) is int and 2 <= depth <= 4)
        self.depth = depth
        require(type(budget) is int and 0 < budget <= 8000)
        require(
            isinstance(documents, dict)
            and documents
            and isinstance(terms, list)
            and terms
        )
        require(all(isinstance(w, str) and w.strip() for w in terms))
        self.query = words(" ".join(terms))
        require(self.query)
        self.docs = {}
        self.defs = defaultdict(list)
        self.calls = defaultdict(list)
        self.handlers = defaultdict(list)
        self.declared = {}
        self.types = set()
        self.scores = {}
        self.seen = defaultdict(set)
        self.steps = []
        self.limit = budget
        self.used = 0
        self.status = "ready"
        self.missing = None
        self.attempts = 0
        for path, lines in sorted(documents.items()):
            require(
                isinstance(path, str)
                and path.strip() == path
                and path
                and path.isprintable()
                and not path.startswith(("/", "\\"))
                and not re.match(r"^[A-Za-z]:", path)
                and ".." not in path.replace("\\", "/").split("/")
            )
            require(
                isinstance(lines, list)
                and all(
                    isinstance(s, str) and not any(x in s for x in "\n\r")
                    for s in lines
                )
            )
            self.docs[path] = tuple(lines)
            path_hits = self.query & words(path)
            local = []
            for i, line in enumerate(lines):
                pos = (path, i)
                decl = DECL.match(line)
                if decl:
                    name = decl[2]
                    self.defs[name].append(pos)
                    self.declared[pos] = name
                    if decl[1] in ("class", "type", "interface", "enum"):
                        self.types.add(pos)
                for name in set(CALL.findall(line)) - SKIP:
                    if name != self.declared.get(pos):
                        self.calls[name].append(pos)
                for match in HANDLER.finditer(line):
                    for token in (match[1] or match[2]).strip("()").split(","):
                        error = token.strip().split(".")[-1]
                        if error[:1].isupper() and error not in {
                            "None",
                            "True",
                            "False",
                        }:
                            self.handlers[error].append(pos)
                exact = words(line) & self.query
                local.append(exact)
                if not exact:
                    continue
                named = words(decl[2]) & self.query if decl else set()
                score = (
                    8 * len(exact)
                    + 4 * len(named)
                    + 3 * len(path_hits - exact)
                    + len(path_hits)
                )
                if line.lstrip().startswith(("import ", "from ", "#", "//")):
                    score -= 4
                self.scores[pos] = score
            for i, hits in enumerate(local):
                if hits:
                    nearby = set().union(*local[max(0, i - 4) : i + 5])
                    self.scores[path, i] += 3 * len(nearby - hits)
        self.ranked = sorted(self.scores, key=lambda pos: (-self.scores[pos], pos))

    def _links(self):
        links = defaultdict(set)
        for step in self.steps:
            p = step["path"]
            for i in range(step["start"] - 1, step["end"]):
                line = self.docs[p][i]
                declared = self.declared.get((p, i))
                if declared:
                    links["caller", declared].update(self.calls[declared])
                for name in set(IDENT.findall(line)) - SKIP:
                    for dest in self.defs.get(name, ()):
                        kind = "type" if dest in self.types else "definition"
                        links[kind, name].add(dest)
                    if name in self.handlers:
                        links["handler", name].update(self.handlers[name])
        return links

    def _candidates(self, action, symbol):
        if not self.steps:
            return [(pos, "initial") for pos in self.ranked]
        options = {}
        # Keep an alternative open when one initial guess consumed two steps.
        repeated = (
            action == "auto"
            and len(self.steps) >= 2
            and self.steps[-2]["path"] == self.steps[-1]["path"]
        )

        def add(pos, kind, bonus):
            p, i = pos
            if i in self.seen[p]:
                return
            value = (bonus + self.scores.get(pos, 0), kind)
            if pos not in options or value > options[pos]:
                options[pos] = value

        if action in ("auto", "continue"):
            last = self.steps[-1]
            p, i = last["path"], last["end"]
            lines = self.docs[p]
            if i < len(lines) and i not in self.seen[p]:
                tail = lines[i - 1].rstrip()
                cut = (
                    bool(tail)
                    and not tail.endswith(("}", "};"))
                    and not DECL.match(lines[i])
                )
                if cut or action == "continue":
                    add((p, i), "continue", 26 if cut else 0)
        if action in ("auto", "alternative"):
            for p, i in self.ranked:
                if action == "auto" and any(
                    j in self.seen[p] for j in range(i - 4, i + 5)
                ):
                    continue
                add((p, i), "alternative", 0)
        if action not in ("continue", "alternative"):
            for (kind, name), positions in self._links().items():
                if action not in ("auto", kind) or (symbol and symbol != name):
                    continue
                if action == "auto" and kind == "handler" and len(positions) > 1:
                    continue
                relevance = len(words(name) & self.query)
                if (
                    action == "auto"
                    and not relevance
                    and kind not in ("handler", "type")
                    and len(positions) != 1
                ):
                    continue
                for dest in positions:
                    add(dest, kind, 6 + 5 * relevance + (4 if kind == "handler" else 0))
        return [
            (pos, options[pos][1])
            for pos in sorted(
                options,
                key=lambda x: (
                    repeated and x[0] == self.steps[-1]["path"],
                    -options[x][0],
                    x,
                ),
            )
        ]

    def _window(self, pos, cap, forward):
        p, i = pos
        lines = self.docs[p]
        if i in self.seen[p]:
            return None
        left, right = i, i + 1

        def render(a, b):
            return f"{p} L{a + 1}-{b}\n" + "\n".join(lines[a:b]) + "\n"

        text = render(left, right)
        if len(text) > cap:
            return None
        while True:
            changed = False
            for a, b, j in [(left, right + 1, right), (left - 1, right, left - 1)]:
                if (
                    j < 0
                    or j >= len(lines)
                    or j in self.seen[p]
                    or (forward and j < left)
                ):
                    continue
                a, b = min(left, a), max(right, b)
                candidate = render(a, b)
                if len(candidate) <= cap:
                    text = candidate
                    left, right = a, b
                    changed = True
            if not changed:
                break
        return dict(path=p, start=left + 1, end=right, text=text, characters=len(text))

    def _stop(self, status, missing):
        self.status = status
        self.missing = missing

    def request(self, action="auto", symbol=None):
        require(action in ACTIONS | {"auto", "enough"})
        require(
            symbol is None
            or (
                action in {"definition", "caller", "type", "handler"}
                and isinstance(symbol, str)
                and IDENT.fullmatch(symbol)
            )
        )
        require(self.status == "ready" and (self.steps or action == "auto"))
        if action == "enough":
            self.finish()
            return None

        start = perf_counter()
        self.attempts += 1
        candidates = self._candidates(action, symbol)
        need = (
            action
            if action != "auto"
            else ("related_source" if self.steps else "query_match")
        )
        if action == "auto" and candidates:
            need = candidates[0][1]
        if not candidates:
            return self._stop("no_new_lines", need)
        remaining = self.limit - self.used
        for pos, reason in candidates:
            cap = remaining // (self.depth + 1 - self.attempts)
            step = self._window(pos, cap, reason == "continue") or self._window(
                pos, remaining, reason == "continue"
            )
            if step:
                p = step["path"]
                self.seen[p].update(range(step["start"] - 1, step["end"]))
                self.used += step["characters"]
                step.update(reason=reason, ms=round((perf_counter() - start) * 1000, 3))
                self.steps.append(step)
                if self.used == self.limit:
                    self._stop("budget_limit", "context_unconfirmed")
                elif self.attempts == self.depth:
                    self._stop("request_limit", "context_unconfirmed")
                return dict(step)
        self._stop("budget_limit", need)

    def finish(self):
        """Caller confirms sufficiency, including after consuming the last step."""
        require(self.steps)
        self._stop("sufficient", None)
        return self.report()

    def run(self):
        while self.status == "ready":
            self.request()
        return self.report()

    def report(self, include_source=False):
        return dict(
            status=self.status,
            missing=self.missing,
            characters=self.used,
            remaining=self.limit - self.used,
            attempts=self.attempts,
            steps=[
                {
                    k: v
                    for k, v in s.items()
                    if include_source or k not in ("text", "path")
                }
                for s in self.steps
            ],
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--include-source", action="store_true")
    args = parser.parse_args()
    try:
        payload = json.loads(args.snapshot.read_bytes(), object_pairs_hook=unique)
        require(
            isinstance(payload, dict)
            and set(payload) <= {"documents", "terms", "budget", "depth"}
        )
        session = Context(**payload)
        session.run()
        print(json.dumps(session.report(args.include_source)))
    except (ValueError, TypeError, KeyError, OSError, RecursionError):
        parser.error("Invalid context snapshot")
