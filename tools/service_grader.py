"""Independent grading. No test oracle or hidden inputs in the agent workspace."""

import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import service_fixture as fixture


def manifest(root):
    result = {}
    for p in root.rglob("*"):
        if p.is_symlink() or p.is_junction():
            raise ValueError
        if p.is_dir():
            continue
        if not p.is_file() or p.stat().st_size > 32 * 1024**2:
            raise ValueError
        name = p.relative_to(root).as_posix()
        with p.open("rb") as stream:
            result[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


def expression(root, task, r, m, name):
    old = ast.parse(fixture.module(r, m, task))
    src = (root / r / (m + ".py")).read_bytes()
    if len(src) > 8192:
        raise ValueError
    new = ast.parse(src.decode("utf-8-sig"))
    pos = next(i for i, f in enumerate(old.body) if getattr(f, "name", None) == name)
    expr = new.body[pos].body[0].value
    old.body[pos].body[0].value = expr
    if ast.dump(old) != ast.dump(new):
        raise ValueError
    args = {a.arg for a in old.body[pos].args.args}
    nodes = list(ast.walk(expr))
    if len(nodes) > 48:
        raise ValueError
    for n in nodes:
        if not isinstance(
            n,
            (
                ast.Name,
                ast.Load,
                ast.Constant,
                ast.BinOp,
                ast.Add,
                ast.Sub,
                ast.Mult,
                ast.FloorDiv,
                ast.UnaryOp,
                ast.USub,
                ast.IfExp,
                ast.Compare,
                ast.Lt,
                ast.LtE,
                ast.Gt,
                ast.GtE,
                ast.Eq,
                ast.NotEq,
                ast.Call,
            ),
        ):
            raise ValueError
        if isinstance(n, ast.Constant) and (
            type(n.value) is not int or abs(n.value) > 1000000
        ):
            raise ValueError
        if isinstance(n, ast.Name) and n.id not in args | {"max", "fee"}:
            raise ValueError
        if isinstance(n, ast.Call) and (
            not isinstance(n.func, ast.Name)
            or n.func.id not in ("max", "fee")
            or n.keywords
        ):
            raise ValueError
    if name == "legacy" and ast.unparse(expr) != "fee(base, weight)":
        raise ValueError
    return ast.unparse(new)


def case_table(path):
    rows = json.loads(path.read_text("utf-8-sig"))
    if type(rows) is not list or len(rows) != 3:
        return False
    signs = set()
    for row in rows:
        if (
            type(row) is not list
            or len(row) != 3
            or not all(type(n) is int and 0 <= n <= 1000000 for n in row)
        ):
            return False
        a, b, y = row
        if y != max(0, a - b):
            return False
        signs.add((a > b) - (a < b))
    return len(signs) == 3


def hidden(r, name):
    # Independent contracts, including exact thresholds.
    if name == "rebate":
        for a in (0, 1, 99, 405, 499, 500, 501, 509, 510, 1503, 99101):
            yield [a], 0 if a < 500 else a // 10
    elif name == "surcharge":
        for a in (0, 1, 8, 9, 10, 11, 12, 23, 102, 501):
            yield [a], 0 if a <= 10 else (a - 10) * 3
    else:
        for a, b in [
            (0, 0),
            (3, 0),
            (0, 1),
            (4, 4),
            (5, 6),
            (6, 5),
            (9, 3),
            (17, 29),
            (289, 999),
            (10001, 900),
        ]:
            expected = {
                "available": a - b >= (1 if r == "hill" else 0),
                "capacity": a - b if a >= b else 0,
                "key": int(f"{a}{b:03}"),
                "fee": a + b + (b if r == "alder" else 0),
                "legacy": a + b,
            }
            yield [a, b], expected[name]


def grade(root, task, original, answer):
    result = dict(
        passed=False, scope=False, public=0, hidden=0, expected=0, complete=False
    )
    try:
        current = manifest(root)
        changes = {
            k
            for k in original.keys() | current.keys()
            if current.get(k) != original.get(k)
        }
        targets = fixture.targets(task)
        required = {f"{r}/{m}.py" for r, m, *_ in targets}
        if task == "T07":
            required.add("cases.json")
        if changes != required:
            return result
        checked = {
            f"{r}/{m}.py": expression(root, task, r, m, n) for r, m, n, *_ in targets
        }
        result["scope"] = True
        result["complete"] = bool(answer.strip())
        if task == "T07":
            result["complete"] &= case_table(root / "cases.json")
        if task == "T11":
            result["complete"] &= all(
                f"{r}.{m}.{n}" in answer for r, m, n, *_ in targets
            )
        # Reconstruct from known sources and checked ASTs. Do not import submitted files.
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            for k in original:
                if k.endswith(".py"):
                    path = base / k
                    path.parent.mkdir(exist_ok=True)
                    path.write_text(
                        checked[k] if k in checked else (root / k).read_text("utf8"),
                        encoding="utf8",
                    )

            def run(program):
                return subprocess.run(
                    [
                        sys.executable,
                        "-I",
                        "-S",
                        "-B",
                        "-c",
                        "import sys;sys.path.insert(0,'.');" + program,
                    ],
                    cwd=base,
                    capture_output=True,
                    timeout=20,
                )

            tests = run(
                "import unittest;unittest.main(module='test_services',verbosity=0)"
            )
            if tests.returncode == 0 and re.search(rb"Ran 160 tests\b", tests.stderr):
                result["public"] = 160
            cases = [
                (f"{r}.{m}", n, args, value)
                for r, m, n, *_ in targets
                for args, value in hidden(r, n)
            ]
            result["expected"] = len(cases)
            probe = run(
                "import importlib\nhits=0\nfor module,name,args,expected in "
                + repr(cases)
                + ":\n v=getattr(importlib.import_module(module),name)(*args)\n hits+=type(v) is type(expected) and v==expected\nprint(hits)"
            )
            if probe.returncode == 0:
                result["hidden"] = int(probe.stdout)
            result["passed"] = (
                result["complete"]
                and result["public"] == 160
                and result["hidden"] == len(cases)
            )
    except (OSError, subprocess.TimeoutExpired):
        result["grader_error"] = True
    except (
        ValueError,
        SyntaxError,
        TypeError,
        IndexError,
        AttributeError,
        RecursionError,
    ):
        pass
    return result
