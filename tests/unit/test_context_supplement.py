import json
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools"


@pytest.fixture
def api(monkeypatch):
    monkeypatch.syspath_prepend(str(TOOLS))
    import context_supplement

    return context_supplement


def response(fact, **anchor):
    return dict(
        status="empty",
        empty_reason="need_context",
        context_request=dict(fact=fact, **anchor),
    )


def snapshot():
    return dict(
        documents={
            "src/a.py": [
                "calc()",
                "def calc():",
                "    private = 2",
                "    return private",
                "other()",
            ]
        },
        spans=[["src/a.py", 0, 1]],
        log="src/a.py:1 src/a.py:3",
    )


def test_location_and_budget(api):
    view = api.SourceView(**snapshot())
    result = view.supplement(response("location", path="a.py"))
    assert result.span == ("src/a.py", 1, 5)
    assert result.text.startswith("src/a.py L2-5\n")
    assert "private" not in repr(result)
    req = response("location", path="a.py", line=3)
    text = "src/a.py L3-3\n    private = 2\n"
    assert view.supplement(req, len(text)).text == text
    assert view.supplement(req, len(text) - 1).code == "budget"
    for cap in (True, 0, -1, 2001):
        with pytest.raises(ValueError):
            view.supplement(req, cap)


def test_definition_frozen_and_deduplicated(api):
    data = snapshot()
    view = api.SourceView(**data)
    data["documents"]["src/a.py"][2] = "modified"
    req = response("definition", symbol="calc")
    result = view.supplement(req)
    assert result.span == ("src/a.py", 1, 4)
    assert "modified" not in result.text
    data["spans"].append(result.span)
    assert api.SourceView(**data).supplement(req).code == "already_shown"


@pytest.mark.parametrize(
    "path,lines",
    [
        ("a.py", ["async def work():", "    a = 1", "    return a"]),
        (
            "a.ts",
            ["export function work(", "  x: number", "): number {", "  return x", "}"],
        ),
        ("a.js", ["const work = () => {", "  return 3", "};"]),
    ],
)
def test_only_missing_function_tail(api, path, lines):
    view = api.SourceView({path: lines + ["unrelated()"]}, [[path, 0, 1]], "")
    req = response("continuation", path=path, line=1)
    result = view.supplement(req)
    assert result.span == (path, 1, len(lines))
    assert "unrelated" not in result.text
    full = api.SourceView({path: lines}, [[path, 0, len(lines)]], "")
    assert full.supplement(req).code == "complete"


def test_visible_island(api):
    view = api.SourceView(
        {"a.py": ["def run():", "    step()", "    step()", "    step()"]},
        [["a.py", 0, 1], ["a.py", 2, 3]],
        "",
    )
    result = view.supplement(response("continuation", path="a.py", line=1))
    assert result.span == ("a.py", 1, 2)


@pytest.mark.parametrize(
    "req,code",
    [
        (response("location", path="../src/a.py"), "invalid"),
        (response("definition", symbol="private"), "unseen"),
        (response("caller", symbol="calc"), "unsupported"),
        (response("location", path="a.py", line=1), "already_shown"),
        (response("continuation", path="a.py", line=3), "not_shown"),
        (response("continuation", path="a.py", line=1), "unknown_boundary"),
        (response("location", path="a.py", line=5), "unseen"),
        (dict(status="empty", empty_reason="need_context"), "missing"),
    ],
)
def test_safe_skip(api, req, code):
    result = api.SourceView(**snapshot()).supplement(req)
    assert result.code == code and not result.text and result.span is None


def test_cli_counts_only(tmp_path):
    a, b = tmp_path / "snapshot", tmp_path / "response"
    a.write_text(json.dumps(snapshot()))
    b.write_text(json.dumps(response("definition", symbol="calc")))
    cmd = [sys.executable, str(TOOLS / "context_supplement.py"), str(a), str(b)]
    ok = subprocess.run(cmd, capture_output=True, check=True)
    assert json.loads(ok.stdout)["lines"] == 3
    assert not ok.stderr and all(
        x not in ok.stdout for x in (b"private", b"calc", b"src/")
    )
    b.write_text('{"private":1,"private":2}')
    bad = subprocess.run(cmd, capture_output=True)
    assert bad.returncode == 2 and not bad.stdout and b"private" not in bad.stderr
