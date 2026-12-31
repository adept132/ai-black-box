import json
from pathlib import Path

import pytest


@pytest.fixture
def trial(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import service_analysis as analysis
    import service_report as report
    import service_trials as trials

    rows = []
    for task, rep, arm in trials.schedule("pilot"):
        a = arm == "A"
        x = dict(
            task=task,
            repeat=rep,
            arm=arm,
            seed=rep,
            settings="PRIVATE_MODEL",
            inputs="PRIVATE_HASH",
            usage=dict(
                input=100 if a else 90,
                uncached=80 if a else 60,
                cached_input=20 if a else 30,
                output=8,
            ),
            exit=0,
            passed=True,
            scope=True,
            complete=True,
            public=160,
            hidden=10,
            expected=10,
            commands=2,
            chars=90,
            ms=10,
            infrastructure=False,
            errors=0,
        )
        rows.append(x)
    return analysis, report, rows


def test_cost_and_privacy(trial):
    analysis, report, data = trial
    x = report.aggregate(data, "pilot")
    assert x["pilot_ready"] and x["changes_pct"]["uncached"]["median"] == -25
    assert x["criteria"]["total_input"] and x["criteria"]["duration"]
    assert x["criteria"]["diagnostic_retention"] is None
    assert x["by_order"]["AB"]["n"] == x["by_order"]["BA"]["n"] == 4
    assert "PRIVATE" not in report.markdown(x) + json.dumps(x)
    assert analysis.pilot_ready(x)


def test_pilot_fail_closed(trial):
    analysis, report, data = trial
    data[1].update(passed=False, hidden=8)
    x = report.aggregate(data, "pilot")
    assert x["regressions"] == 1 and not x["pilot_ready"]
    assert x["criteria"]["uncached"] is None
    assert x["usable"] == 7 and x["measured"] == 8
    for row in data:
        if row["task"] == "T01":
            row.update(passed=False, infrastructure=True, exit=124, usage=None)
    x = analysis.compare(data)
    assert x["measured"] == 6 and not analysis.pilot_ready(x)
    assert x["arms"]["B"]["failed_cli"] == 2


@pytest.mark.parametrize(
    "field", ["settings", "task", "arm", "repeat", "seed", "inputs"]
)
def test_mismatched_pair(trial, field):
    analysis, _, data = trial
    data[1][field] = "other"
    with pytest.raises(ValueError):
        analysis.compare(data)


def test_undefined_percent(trial):
    analysis, report, data = trial
    data[0]["usage"]["uncached"] = 0
    data[0]["usage"]["cached_input"] = 100
    x = report.aggregate(data, "pilot")
    assert x["changes_pct"]["uncached"]["n"] == 7
    assert x["criteria"]["uncached"] is None
    with pytest.raises(ValueError):
        analysis.compare(data[:-1])


def test_offline_service_view(trial):
    import service_view

    _, report, data = trial
    data[1].update(passed=False, hidden=8)
    result = report.aggregate(data, "pilot")
    for lang, label in (("ru", "Скрытые тесты"), ("en", "Hidden tests")):
        html = service_view.render(result, lang)
        assert label in html and html.count("<details>") == 4
        assert "PRIVATE" not in html and "http" not in html
        assert html.count("<tr>") == 23


def test_grader_error_is_separate(trial):
    _, report, data = trial
    data[1].update(infrastructure=True, passed=False, grader_error=True)
    result = report.aggregate(data, "pilot")
    assert result["per_attempt"][1]["status"] == "grader_error"
    assert result["arms"]["B"]["failed_grader"] == 1
    assert result["arms"]["B"]["failed_cli"] == result["regressions"] == 0
    assert result["usable"] == 7


def test_followup_plan_and_private_export(trial):
    import service_followup as follow
    import service_trials as trials

    analysis, _, rows = trial
    plan = trials.schedule("followup")
    assert len(plan) == 24
    assert {t for t, _, _ in plan} == {"T06", "T07", "T08", "T12"}
    data, checks = [], []
    for task, rep, arm in plan:
        text = trials.instruction("followup", task, arm, analysis.ADVICE)
        assert (analysis.ADVICE[task] in text) == (arm == "B")
        assert ("existing cases.json" in text) == (task == "T07")
        assert ("your verdict" in text) == (task == "T12")
        data.append(
            dict(rows[int(arm == "B")], task=task, repeat=rep, arm=arm, seed=40 + rep)
        )
        checks.append(follow.diagnostics([], "PRIVATE", task))
    data[0].update(infrastructure=True, passed=False, usage=None, exit=124)
    checks[0] = None
    result = follow.summarize(data, checks)
    assert result["usable"] == 11
    assert result["per_task"]["T07"]["quality"]["A"]["observed"] == 2
    assert result["per_task"]["T12"]["quality"]["B"]["all_failures_detailed"] is None
    assert result["per_task"]["T06"]["input"]["median"] == -10
    assert "PRIVATE" not in json.dumps(result)
    with pytest.raises(ValueError):
        follow.summarize(data[:-2], checks[:-2])
    data[0]["errors"] = "PRIVATE"
    with pytest.raises(ValueError):
        follow.summarize(data, checks)


def test_followup_diagnostic_evidence(trial):
    from service_followup import diagnostics

    def event(text, code):
        return dict(
            type="item.completed",
            item=dict(type="command_execution", exit_code=code, aggregated_output=text),
        )

    ok = event("Ran 160 tests in 0.4s\r\n\r\nOK\r\n", 0)
    failed = "Ran 160 tests in 1s\nFAILED (failures=1)\n"
    evidence = diagnostics(
        [ok, event(failed, 1), event("FAIL: test_threshold\n" + failed, 1)],
        "Rejected because it applies below 500.",
        "T12",
    )
    assert evidence == dict(
        test_summary=True, failed_suites=2, detailed_failures=1, review_markers=True
    )
    missing = diagnostics([event("Ran 160 tests in 1s\nOK", 1)], "500", "T12")
    assert not missing["test_summary"] and not missing["review_markers"]


def test_public_followup_numbers_match_attempts(trial):
    from statistics import median

    from service_trials import schedule

    path = Path(__file__).resolve().parents[2] / "docs/task-trials-0104.json"
    report = json.loads(path.read_bytes())
    rows = report["per_attempt"]
    assert [(x["task"], x["round"], x["arm"]) for x in rows] == schedule("followup")
    assert report["usable"] == 12 and all(x["status"] == "passed" for x in rows)
    for row in rows:
        assert row["public"] == 160 and row["expected"] == row["hidden"] > 0
        assert row["diagnostics"]["test_summary"]
        assert not row["diagnostics"]["failed_suites"]
        if row["task"] == "T12":
            assert row["diagnostics"]["review_markers"]
    for task, stats in report["per_task"].items():
        for key in ("input", "uncached", "output", "ms"):
            changes = []
            for rep in (1, 2, 3):
                pair = {
                    x["arm"]: x["ms"] if key == "ms" else x["usage"][key]
                    for x in rows
                    if x["task"] == task and x["round"] == rep
                }
                changes.append(100 * (pair["B"] - pair["A"]) / pair["A"])
            assert stats[key]["median"] == pytest.approx(median(changes), abs=0.0051)
