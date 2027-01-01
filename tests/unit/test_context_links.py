"""Synthetic one-hop cases. The examples never run user code."""

import json
from pathlib import Path

import pytest


@pytest.fixture
def view(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    from context_supplement import SourceView

    return SourceView


def request(role, path, line=None):
    anchor = dict(fact=role, path=path)
    if line is not None:
        anchor["line"] = line
    return dict(status="empty", empty_reason="need_context", context_request=anchor)


def test_stale_response_guard_and_alias(view):
    docs = {
        "ui.ts": ["import { saveProfile as submit } from './state'", "submit(next)"],
        "state.ts": [
            "export function saveProfile(next) {",
            "  if (next.version < state.version) return",
            "  state = next",
            "}",
            "unrelated()",
        ],
        "other.ts": ["export function saveProfile(next) {}"],
    }
    v = view(docs, [["ui.ts", 1, 2]], "")
    result = v.supplement(request("writer", "ui.ts", 2))
    assert result.span == ("state.ts", 0, 4)
    assert result.basis == "imported_definition"
    assert "next.version" in result.text
    assert "unrelated" not in result.text
    assert "state" not in json.dumps(result.summary())
    assert not v.supplement(request("reader", "ui.ts")).text
    assert v.supplement(request("writer", "ui.ts"), cap=3).code == "budget"


def test_write_order_at_call_site(view):
    docs = {
        "app/store.py": ["def save_item(item):", "    pass"],
        "app/logic.py": [
            "from .store import save_item as persist",
            "def run(item):",
            "    remove_old(item)",
            "    persist(item)",
            "    flush()",
        ],
    }
    v = view(docs, [["app/store.py", 0, 1]], "")
    x = v.supplement(request("writer", "app/store.py"))
    assert x.basis == "importing_call" and x.span[0] == "app/logic.py"
    assert (
        x.text.index("remove_old")
        < x.text.index("persist(item)")
        < x.text.index("flush")
    )
    docs["app/logic.py"].append("    persist(item)")
    assert (
        view(docs, [["app/store.py", 0, 1]], "")
        .supplement(request("writer", "app/store.py"))
        .code
        == "ambiguous_link"
    )


@pytest.mark.parametrize(
    "kind,name", [("normalizer", "normalize_value"), ("reader", "read_item")]
)
def test_one_hop_only(view, kind, name):
    docs = {
        "ui.py": [f"from core import {name}", f"{name}(x)"],
        "core.py": [
            "from other import read_state",
            f"def {name}(x):",
            "    return read_state(x)",
        ],
        "other.py": ["def read_state(x):", "    hidden_value()"],
    }
    v = view(docs, [["ui.py", 1, 2]], "")
    x = v.supplement(request(kind, "ui.py"))
    assert x.span == ("core.py", 1, 3)
    assert "hidden_value" not in x.text
    assert (
        view(docs, [["ui.py", 1, 2], ["core.py", 1, 2]], "")
        .supplement(request(kind, "ui.py"))
        .code
        == "no_link"
    )


def test_duplicate_module_hidden_or_unbound(view):
    docs = {
        "ui.py": ["from state import save_item", "save_item(x)"],
        "x/state.py": ["def save_item(x):", "    pass"],
        "y/state.py": ["def save_item(x):", "    pass"],
    }

    def check():
        return view(docs, [["ui.py", 1, 2]], "").supplement(request("writer", "ui.py"))

    assert check().code == "no_link"
    del docs["y/state.py"]
    assert check().span[0] == "x/state.py"
    docs["ui.py"][0] = "from hidden import save_item"
    assert check().code == "no_link"
    docs["ui.py"][0] = ""
    assert check().code == "no_link"


def test_specific_line_disambiguates(view):
    docs = {
        "ui.ts": ["import { loadOne, loadTwo } from './db'", "loadOne()", "loadTwo()"],
        "db.ts": ["export function loadOne() {}", "export function loadTwo() {}"],
    }
    v = view(docs, [["ui.ts", 1, 3]], "")
    assert v.supplement(request("reader", "ui.ts")).code == "ambiguous_link"
    assert v.supplement(request("reader", "ui.ts", 3)).span == ("db.ts", 1, 2)
    assert v.supplement(request("reader", "ui.ts", 1)).code == "unseen"


@pytest.mark.parametrize(
    "line",
    ["// loadOne()", "obj.loadOne()", "const msg = 'loadOne()'", "loadOneMore()"],
)
def test_ignore_unrelated_use(view, line):
    docs = {
        "ui.ts": ["import { loadOne } from './db'", line],
        "db.ts": ["export function loadOne() {}"],
    }
    v = view(docs, [["ui.ts", 1, 2]], "")
    assert v.supplement(request("reader", "ui.ts")).code == "no_link"
    v = view(docs, [["db.ts", 0, 1]], "")
    assert v.supplement(request("reader", "db.ts")).code == "no_link"
