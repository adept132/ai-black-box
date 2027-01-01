import ast
import json
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from test_actions import sandbox as sandbox

from ai_black_box import actions

ROOT = Path(__file__).resolve().parents[2]


def tool(name):
    return runpy.run_path(str(ROOT / "tools" / (name + ".py")))


def test_frozen_interfaces():
    freeze = tool("check_freeze")
    data = freeze["check"]()
    cli = freeze["commands"](freeze["build_parser"]("en"))
    for entry in cli.values():
        entry["arguments"]["--lang"][5] = "ru"
    assert cli == data["cli"]
    assert ",".join(data["csv"]) in (ROOT / "docs/COMPATIBILITY.md").read_text(
        encoding="utf8"
    )
    assert data["scope_version"] == 2


def test_drift_is_rejected(tmp_path, monkeypatch):
    freeze = tool("check_freeze")
    expected = json.loads(freeze["BASE"].read_bytes())
    expected["cli"]["ai-black-box scan"]["arguments"].pop("--out")
    dest = tmp_path / "missing.json"
    dest.write_text(json.dumps(expected), encoding="utf8")
    monkeypatch.setitem(freeze["check"].__globals__, "BASE", dest)
    with pytest.raises(ValueError, match="cli"):
        freeze["check"]()


def test_rule_state_contract(sandbox):
    project, cli = sandbox
    preview = cli("action", "preview", "trim-output")
    assert set(preview) == {"status", "version", "coverage", "warnings", "data"}
    key = preview["data"]["preview_id"]
    folder = actions.storage(project)
    saved = actions.read(folder, key, "P")
    assert saved["schema"] == 1 and saved["scope_version"] == 2
    eid = cli("action", "apply", key)["data"]["experiment_id"]
    state = actions.read(folder, eid, "E")
    assert state["schema"] == state["rules"] == 1 and state["scope_version"] == 2
    assert cli("experiment", "revert", eid)["status"] == "cancelled"


def test_acceptance_evidence():
    api = tool("acceptance")
    cases = api["cases"]()
    root = ET.Element("testsuite")
    for selector in {t for _, tests in cases.values() for t in tests}:
        module, name = selector.split(".")
        source = ROOT / "tests" / "unit" / f"test_{module}.py"
        assert "test_" + name in {
            n.name
            for n in ast.parse(source.read_bytes()).body
            if isinstance(n, ast.FunctionDef)
        }
        ET.SubElement(
            root,
            "testcase",
            classname="tests.unit.test_" + module,
            name="test_" + name + "[case]",
        )
    result = api["evaluate"](root)
    assert not result["all_cases_passed"]
    assert {k for k, v in result["cases"].items() if v != "passed"} == {
        "T12",
        "T13",
        "T14",
        "T21",
    }
    assert api["evaluate"](ET.Element("testsuite"))["cases"]["T01"] == "missing"
    case = ET.SubElement(
        root, "testcase", classname="test_metrics", name="test_reference[another]"
    )
    ET.SubElement(case, "skipped")
    assert api["evaluate"](root)["cases"]["T01"] == "skipped"
    ET.SubElement(case, "failure")
    assert api["evaluate"](root)["cases"]["T01"] == "failure"
