import json

import pytest
from test_actions import sandbox as sandbox

from ai_black_box.cli import main
from ai_black_box.field_study import ACTIONS, COSTS, COUNTS, review


def example(action):
    row = dict.fromkeys(COSTS + COUNTS, 0)
    row.update(root=80, children=20, result="accepted", checks=1)
    return [
        dict(
            project=1,
            action=action,
            budget=400,
            planned=2,
            pairs=[
                dict(control=row, rule=dict(row, root=40, reread=10)),
                dict(
                    control=row,
                    rule=dict(row, result="refused", missed=1, unclassified=1),
                ),
            ],
        )
    ]


@pytest.mark.parametrize("action", ACTIONS)
def test_cost_includes_every_attempt(action):
    data = example(action)
    report = review(data)["projects"][0]
    assert report["control"]["tokens_per_success"] == 100
    assert report["rule"]["tokens_per_success"] == 160
    assert report["rule"]["refusal_rate"] == 0.5
    assert report["lost_success"] == 1
    assert set(report["warnings"]) >= {"missed", "refused", "lost_success"}
    assert ("unclassified" in report["warnings"]) == (action == "split-work")
    data[0]["pairs"][0]["rule"]["result"] = "failed"
    data[0]["budget"] = 350
    report = review(data)["projects"][0]
    assert report["rule"]["tokens_per_success"] is None
    assert "budget_exceeded" in report["warnings"]


def test_private_review(tmp_path, capsys):
    path = tmp_path / "PRIVATE"
    data = example("handoff")
    args = ["field-study", "--review", str(path)]
    path.write_text(json.dumps(data))
    assert main(args) == 0
    assert "PRIVATE" not in capsys.readouterr().out
    for bad in [
        data + data,
        [dict(data[0], planned=3)],
        [dict(data[0], notes="PRIVATE")],
    ]:
        path.write_text(json.dumps(bad))
        assert main(args) == 2
        out = capsys.readouterr()
        assert not out.out and "PRIVATE" not in out.err
    for val in (True, -1, 10000):
        data[0]["pairs"][0]["rule"]["recover"] = val
        with pytest.raises(ValueError):
            review(data)


def test_scoped_history(sandbox, capsys):
    p, _ = sandbox
    args = ["field-study", "--input", str(p.parent / "logs"), "--project", str(p)]
    assert main(args) == 3  # Fixture contains an invalid usage record.
    raw = capsys.readouterr().out
    assert str(p.parent.name) not in raw
    a, b = json.loads(raw)["projects"][0]["windows"]
    assert a["calls"] == 0 and b["calls"] == 6
    assert b["input"] == b["cached"] + b["uncached"]
    assert b["accepted"] is None
    assert main([*args, "--project", str(p)]) == 2


def test_decline(page, tmp_path):
    from ai_black_box.report import demo_calendar, render, sample

    history = demo_calendar()
    item = next(
        x
        for x in history["timeline"]
        if x["project"] == "P01" and x["state"] == "finished"
    )
    item["personal"]["median_u_delta"] = 1000
    path = tmp_path / "decline.html"
    path.write_text(
        render(sample(), True, experiments=history, lang="en"), encoding="utf8"
    )
    page.goto(path.as_uri())
    page.click("#calendar summary")
    assert "experiment revert" in page.inner_text("#fieldRanking")
    page.select_option("#calendarProject", "P02")
    assert not page.inner_text("#fieldRanking")
