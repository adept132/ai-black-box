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
