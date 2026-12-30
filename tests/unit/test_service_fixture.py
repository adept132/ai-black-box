import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest


@pytest.fixture
def suite(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import service_fixture
    import service_grader

    return service_fixture, service_grader


def test_contract_and_scale(suite):
    fixture, grader = suite
    assert len(fixture.FAULTS) == 16
    with TemporaryDirectory() as tmp:
        root = Path(tmp) / "project"
        fixture.trial_files(root, "T07", 1)
        assert (root / "cases.json").read_bytes() == b"[]\n"
        assert fixture.trial_prompt("T07", 1) == fixture.prompt("T07")
        assert "in place" in fixture.trial_prompt("T07")
        sources = list(root.rglob("*.py"))
        assert 100 <= len(sources) <= 150
        assert 15000 <= sum(len(p.read_text().splitlines()) for p in sources) <= 25000
        assert fixture.public_tests().count("def test_") == 160
        with (root / "events.jsonl").open() as stream:
            assert sum(1 for _ in stream) == 100000
        original = grader.manifest(root)
        assert not grader.grade(root, "T07", original, "done")["passed"]
        p = root / "grove" / "stock.py"
        p.write_text(p.read_text().replace("stock-count", "max(stock-count,0)"))
        (root / "cases.json").write_text(json.dumps([[3, 1, 2], [1, 1, 0], [1, 2, 0]]))
        good = grader.grade(root, "T07", original, "done")
        assert good["passed"] and good["public"] == 160 and good["hidden"] == 10
        (root / "cases.json").write_text(json.dumps([[1, 1, 0]] * 3))
        assert not grader.grade(root, "T07", original, "done")["passed"]
        (root / "README.md").write_text("unrelated")
        assert not grader.grade(root, "T07", original, "done")["scope"]


def test_mutation_contracts(suite):
    fixture, grader = suite
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for task in fixture.TASKS:
            for region, kind, name, bad, fix in fixture.targets(task):
                path = root / region / f"{kind}.py"
                path.parent.mkdir(exist_ok=True)
                src = fixture.module(region, kind, task)
                signature = f"def {name}({fixture.SPECS[kind][name][0]}):\n    return "
                assert signature + bad in src
                path.write_text(src.replace(signature + bad, signature + fix))
                assert grader.expression(root, task, region, kind, name)
                assert len(list(grader.hidden(region, name))) >= 10
                path.write_text(src.replace(signature + bad, signature + "print(0)"))
                with pytest.raises(ValueError):
                    grader.expression(root, task, region, kind, name)


def test_schedule_isolation(suite):
    import service_trials as trials

    assert [len(trials.schedule(p)) for p in ("calibration", "pilot", "main")] == [
        2,
        16,
        72,
    ]
    for phase in ("pilot", "main"):
        plan = trials.schedule(phase)
        for i in range(0, len(plan), 2):
            assert plan[i][:2] == plan[i + 1][:2]
            assert {plan[i][2], plan[i + 1][2]} == {"A", "B"}
        assert sum(arm == "A" for _, _, arm in plan[::2]) == len(plan) // 4


def test_denied_file_is_not_a_quality_failure(suite, monkeypatch):
    _, grader = suite

    def blocked(root):
        raise PermissionError

    monkeypatch.setattr(grader, "manifest", blocked)
    result = grader.grade(Path("unused"), "T07", {}, "done")
    assert result["grader_error"] and not result["passed"]
