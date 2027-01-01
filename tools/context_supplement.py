"""One local, bounded excerpt for a verified context request. CLI reports counts only."""

import argparse
import ast
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from context_links import ROLES, Links
from context_request import View, check_response, read, require

LIMIT = 2000


@dataclass(frozen=True)
class Supplement:
    code: str
    fact: str | None = None
    span: tuple[str, int, int] | None = field(default=None, repr=False)
    text: str = field(default="", repr=False)

    basis: str | None = None

    def summary(self):
        return dict(
            code=self.code,
            basis=self.basis,
            fact=self.fact,
            chars=len(self.text),
            lines=self.span[2] - self.span[1] if self.span else 0,
        )


def function_end(path, lines, start):
    """Recognize a Python definition or a simple brace-delimited JS/TS function."""
    if path.endswith(".py"):
        try:
            tree = ast.parse("\n".join(lines))
        except (SyntaxError, ValueError, RecursionError):
            return None
        for node in ast.walk(tree):
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.lineno == start + 1
            ):
                return node.end_lineno
        return None
    if not path.endswith((".ts", ".tsx", ".js", ".jsx")):
        return None
    head = lines[start]
    if not re.match(
        r"^\s*(?:(?:export|default|async)\s+)*(?:function\s+|(?:const|let|var)\s+[\w$]+\s*=)",
        head,
    ):
        return None
    indent = head[: len(head) - len(head.lstrip())]
    for i in range(start, len(lines)):
        if (
            i > start
            and lines[i].strip()
            and not lines[i].startswith((indent + " ", indent + "\t", indent + ")"))
        ):
            return None
        if lines[i].rstrip().endswith("{") and re.search(
            r"(?:\)(?:\s*:[^{]+)?|=>)\s*\{\s*$", lines[i]
        ):
            break
    else:
        return None
    for j in range(i + 1, len(lines)):
        line = lines[j]
        if re.fullmatch(re.escape(indent) + r"\};?\s*", line):
            return j + 1
        if line.strip() and not line.startswith((indent + " ", indent + "\t")):
            return None
    return None


class SourceView(View):
    def __init__(self, documents, spans, log):
        super().__init__(documents, spans, log)
        self.lines = {p: tuple(lines) for p, lines in documents.items()}
        self.links = Links(self.lines)
        self.shown = {p: set() for p in documents}
        for p, a, b in spans:
            self.shown[p].update(range(a, b))
        self.frames = {}
        for raw, n in self._frames(log):
            path = raw.replace("\\", "/").removeprefix("./")
            if len(n) <= 9:
                anchor = self.check(dict(fact="location", path=path, line=int(n)))
                if anchor.code == "verified":
                    self.frames.setdefault(anchor.path, []).append(anchor.line - 1)

    def supplement(self, response, cap=LIMIT, *, reserved=None):
        require(type(cap) is int and 0 < cap <= LIMIT)
        anchor = check_response(self, response)
        if anchor.code != "verified":
            return Supplement(anchor.code)
        p, fact = anchor.path, anchor.fact
        basis = fact
        start = anchor.line - 1 if anchor.line else None
        if fact in ROLES:
            p, start, basis = self.links.resolve(anchor, self.shown)
            if p is None:
                return Supplement(basis, fact)
        seen, lines = self.shown[p], self.lines[p]
        stop = len(lines)
        if basis == "imported_definition":
            stop = function_end(p, lines, start) or stop
        elif basis == "importing_call":
            pass
        elif fact == "location":
            if start is None:
                frames = self.frames.get(p, ())
                if not frames:
                    return Supplement("no_coordinate", fact)
                start = next((i for i in frames if i not in seen), frames[0])
        elif fact == "continuation":
            if start not in seen:
                return Supplement("not_shown", fact)
            stop = function_end(p, lines, start)
            if stop is None:
                return Supplement("unknown_boundary", fact)
            while start < stop and start in seen:
                start += 1
            if start >= stop:
                return Supplement("complete", fact)
        elif fact == "definition":
            stop = function_end(p, lines, start) or stop
        else:
            return Supplement("unsupported", fact)
        if reserved:
            seen = seen.union(reserved.get(p, ()))
        if start in seen:
            return Supplement("already_shown", fact)
        a, b = start, start + 1
        used = len(lines[a]) + 1

        def fits(left, right, content):
            return len(f"{p} L{left + 1}-{right}\n") + content <= cap

        if not fits(a, b, used):
            return Supplement("budget", fact)
        while True:
            prev = a, b
            if b < stop and b not in seen and fits(a, b + 1, used + len(lines[b]) + 1):
                used += len(lines[b]) + 1
                b += 1
            if (
                basis in ("location", "importing_call")
                and a > 0
                and a - 1 not in seen
                and fits(a - 1, b, used + len(lines[a - 1]) + 1)
            ):
                a -= 1
                used += len(lines[a]) + 1
            if prev == (a, b):
                break
        if not any(s.strip() for s in lines[a:b]):
            return Supplement("blank", fact)
        text = f"{p} L{a + 1}-{b}\n" + "\n".join(lines[a:b]) + "\n"
        return Supplement("added", fact, (p, a, b), text, basis)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("view", type=Path)
    parser.add_argument("response", type=Path)
    args = parser.parse_args()
    try:
        result = SourceView(**read(args.view)).supplement(read(args.response))
        print(json.dumps(result.summary()))
    except (OSError, TypeError, ValueError, KeyError, RecursionError):
        parser.error("Invalid supplement inputs")
