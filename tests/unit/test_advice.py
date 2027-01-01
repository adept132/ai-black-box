import json
import re

import pytest
from test_actions import sandbox as sandbox

from ai_black_box import actions, advice
from ai_black_box.cli import main
from ai_black_box.report import render, sample


@pytest.mark.parametrize("lang", ["ru", "en"])
@pytest.mark.parametrize("action", list(actions.RULES))
def test_evidence_is_offline(action, lang, monkeypatch, capsys):
    monkeypatch.setattr(actions, "roots", lambda *_: pytest.fail("read logs"))
    assert main(["action", "evidence", action, "--json", "--lang", lang]) == 0
    out = capsys.readouterr().out
    assert len(out.encode()) <= 8192
    data = json.loads(out)["data"]["evidence"]
    assert data == advice.card(action, lang)
    assert not data["savings_confirmed"]
    for k in advice.FIELDS:
        assert data[k] and bool(re.search("[А-Яа-я]", data[k])) == (lang == "ru")
    assert bool(data["study"]) == bool(data["projects"]) == (data["level"] == "pilot")


def test_unknown(capsys):
    main(["action", "evidence", "PRIVATE_UNKNOWN", "--json"])
    out = capsys.readouterr().out
    assert (
        "PRIVATE_UNKNOWN" not in out
        and json.loads(out)["status"] == "unsupported_action"
    )


def test_diagnosis_and_preview(sandbox):
    project, cli = sandbox
    info = cli("diagnose")["data"]
    for key in {x["action_id"] for x in info["findings"]}:
        assert info["evidence"][key] == advice.card(key, compact=True)
    assert not (project.parent / "state").exists()
    for command in [("experiment", "plan"), ("action", "preview")]:
        data = cli(*command, "trim-output", "--lang", "en")["data"]
        assert data["evidence"] == advice.card("trim-output", "en")
        assert "14 of 54" in data["evidence"]["quality"]
    assert not (project / "AGENTS.md").exists()


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_report_card(page, tmp_path, lang):
    file = tmp_path / "report.html"
    page.set_viewport_size({"width": 360, "height": 800})
    file.write_text(render(sample(), True, lang=lang), "utf8")
    page.goto(file.as_uri())
    page.click("#priorities > summary")
    card = page.locator(".priorityCard").first
    card.locator(".trialPlan summary").click()
    assert card.locator(".adviceFacts dd").count() == 5
    assert card.locator(".adviceNote").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    for key in actions.RULES:
        text = page.evaluate(
            """k=>{const box=document.createElement("article");showPlan(box,k);return box.textContent}""",
            key,
        )
        for field in advice.FIELDS:
            assert advice.card(key, lang)[field] in text
        if lang == "en":
            assert not re.search("[А-Яа-я]", text)


def test_group_before_limiting():
    def row(u, project="P01", kind="A", log="L01"):
        return dict(
            uncached=u,
            project_alias=project,
            log_alias=log,
            call_index=1,
            group_alias="G01",
            flags=[],
            child=False,
            input=u,
            cached=0,
            output=0,
            gap_ms=0,
            **{"class": kind},
        )

    rows = [row(u) for u in (30, 50, 40, 60)] + [
        row(25, kind="B"),
        row(25, "P02"),
        row(20, "P03"),
    ]
    for i, item in enumerate(rows, 1):
        item["call_index"] = i
    result = actions.diagnose(rows)
    assert result["calls"] == 7 and result["uncached"] == 250
    a, b, c = result["findings"]
    assert (a["calls"], a["uncached"]) == (4, 180)
    assert [x["uncached"] for x in a["examples"]] == [60, 50, 40]
    assert [x["call_index"] for x in a["examples"]] == [4, 2, 3]
    assert [x["uncached"] for x in a["neighbors"]] == [40, 60, 25]
    assert b["action_id"] == "checkpoints" and b["project"] == "P01"
    assert c["action_id"] == "handoff" and c["project"] == "P02"
    assert len(c["neighbors"]) == 1
    unknown = actions.diagnose([row(1, "P00", log=x) for x in ("L01", "L02")])
    assert len(unknown["findings"]) == 2
