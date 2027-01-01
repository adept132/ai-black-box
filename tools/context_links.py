"""Conservative, one-hop named import links over supplied source lines only."""

import ast
import re
from collections import defaultdict
from dataclasses import dataclass
from functools import cached_property

from context_reader import DECL, IDENT, words

ROLES = ("writer", "normalizer", "reader")
VERBS = {
    "writer": set(
        "set save update insert delete persist commit write put remove patch store replace enqueue flush".split()
    ),
    "normalizer": set(
        "normalize normalise parse convert map transform merge sanitize coerce decode encode serialize deserialize remap".split()
    ),
    "reader": set(
        "get read load fetch select find lookup list query resolve watch use".split()
    ),
}
IMPORT = re.compile(
    r"""^\s*import\s*\{([^{};]+)\}\s*from\s*['"](\.{1,2}/[^'"]+)['"]""", re.M
)


def modules(path, module, paths, python, level=0):
    parts = path.split("/")[:-1]
    if python:
        if not level:
            name = module.replace(".", "/")
            return [
                p
                for p in paths
                if any(
                    p == x or p.endswith("/" + x)
                    for x in (name + ".py", name + "/__init__.py")
                )
            ]
        if level > len(parts):
            return []
        parts = parts[: len(parts) - level + 1] + module.split(".")
        name = "/".join(parts)
        return [p for p in (name + ".py", name + "/__init__.py") if p in paths]
    for part in module.split("/"):
        if part == "..":
            if not parts:
                return []
            parts.pop()
        elif part != ".":
            parts.append(part)
    name = "/".join(parts)
    return [
        p
        for p in [name]
        + [
            name + mid + ext
            for mid in ("", "/index")
            for ext in (".ts", ".tsx", ".js", ".jsx")
        ]
        if p in paths
    ]


def bindings(path, lines, paths):
    text = "\n".join(lines)
    if path.endswith(".py"):
        try:
            body = ast.parse(text).body
        except (SyntaxError, ValueError, RecursionError):
            return
        for stmt in body:
            if isinstance(stmt, ast.ImportFrom) and stmt.module:
                targets = modules(path, stmt.module, paths, True, stmt.level)
                if len(targets) == 1:
                    for alias in stmt.names:
                        if alias.name != "*":
                            yield targets[0], alias.name, alias.asname or alias.name
    elif path.endswith((".js", ".jsx", ".ts", ".tsx")):
        for names, module in IMPORT.findall(text):
            targets = modules(path, module, paths, False)
            if len(targets) != 1:
                continue
            for item in names.split(","):
                pair = re.split(r"\s+as\s+", item.strip())
                if len(pair) <= 2 and all(IDENT.fullmatch(n) for n in pair):
                    yield targets[0], pair[0], pair[-1]


def code(line):
    """Discard single-line comments and quoted text before matching local uses."""
    return re.sub(
        r"""("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\x60(?:\\.|[^\x60\\])*\x60|//.*|#.*|/\*.*)""",
        " ",
        line,
    )


def role(name):
    tokens = words(name)
    for kind in ROLES:
        if tokens & VERBS[kind]:
            return kind
    return None


@dataclass(frozen=True)
class Edge:
    source: str
    destination: str
    name: str
    alias: str
    declaration: int


class Links:
    def __init__(self, lines):
        self.lines = lines

    @cached_property
    def index(self):
        index = defaultdict(list)
        defs = defaultdict(list)
        for path, lines in self.lines.items():
            for i, line in enumerate(lines):
                if m := DECL.match(line):
                    defs[path, m[2]].append(i)
        for path, lines in self.lines.items():
            local = defaultdict(set)
            for target, name, alias in bindings(path, lines, self.lines):
                local[alias].add((target, name))
            for alias, matches in local.items():
                if len(matches) != 1 or defs.get((path, alias)):
                    continue
                target, name = next(iter(matches))
                found = defs.get((target, name), ())
                if path == target or len(found) != 1:
                    continue
                i = found[0]
                declaration = self.lines[target][i]
                if declaration.startswith((" ", "\t")):
                    continue
                if not target.endswith(".py") and not declaration.startswith("export "):
                    continue
                edge = Edge(path, target, name, alias, i)
                index[path].append(edge)
                index[target].append(edge)
        return index

    def resolve(self, anchor, shown):
        p = anchor.path
        active = shown[p] if anchor.line is None else {anchor.line - 1} & shown[p]
        candidates = set()
        for e in self.index.get(p, ()):
            if role(e.name) != anchor.fact:
                continue
            if p == e.source:
                token = re.compile(r"(?<![\w$.])" + re.escape(e.alias) + r"(?![\w$])")
                if not any(token.search(code(self.lines[p][i])) for i in active):
                    continue
                if e.declaration not in shown[e.destination]:
                    candidates.add(
                        (e.destination, e.declaration, "imported_definition")
                    )
            elif e.declaration in active:
                call = re.compile(r"(?<![\w$.])" + re.escape(e.alias) + r"\s*\(")
                for i, line in enumerate(self.lines[e.source]):
                    if i in shown[e.source] or line.lstrip().startswith(
                        ("#", "//", "*", "/*")
                    ):
                        continue
                    if call.search(code(line)):
                        candidates.add((e.source, i, "importing_call"))
        if len(candidates) != 1:
            return None, None, "ambiguous_link" if candidates else "no_link"
        return next(iter(candidates))
