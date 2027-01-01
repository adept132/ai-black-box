import json
from pathlib import Path

import pytest
from test_metrics import FIX, START

from ai_black_box import actions, advice
from ai_black_box.analytics import Ledger
from ai_black_box.cli import main
from ai_black_box.report import render


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_context_offline_and_disabled(monkeypatch, capsys, tmp_path, lang):
    key = advice.CONTEXT_KEY
    assert key not in actions.RULES and key not in advice.CARDS
    monkeypatch.setattr(
        actions, "roots", lambda *_: pytest.fail("read project history")
    )
    main(["action", "evidence", key, "--json", "--lang", lang])
    out = capsys.readouterr().out
    info = json.loads(out)["data"]["evidence"]
    assert len(out.encode()) <= 8192 and info == advice.context_evidence(lang)
    assert not any(
        info[k]
        for k in (
            "enabled",
            "quality_confirmed",
            "savings_confirmed",
            "external_replication",
        )
    )
    assert (
        "22" in info["pilot"]
        and ("отключён" if lang == "ru" else "disabled") in info["status"]
    )
    skill = (
        Path(__file__).resolve().parents[2] / "skills/ai-black-box/SKILL.md"
    ).read_text("utf8")
    assert f"action evidence {key} --json --lang {lang}" in skill
    for command in (
        ("action", "preview"),
        ("action", "apply"),
        ("experiment", "plan"),
        ("experiment", "start"),
    ):
        main([*command, key, "--project", str(tmp_path), "--json"])
        assert json.loads(capsys.readouterr().out)["status"] == "unsupported_action"
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_study_export(page, tmp_path, lang):
    logs = tmp_path / "logs"
    logs.mkdir()
    marker = "PRIVATE_SOURCE_138"
    rows = [
        json.loads(line) for line in (FIX / "parent.jsonl").read_text().splitlines()
    ]
    rows[2]["payload"]["content"][0]["text"] = (
        f"src/{marker}.py:12 def {marker}(): pass"
    )
    (logs / "test.jsonl").write_text(
        "\n".join(map(json.dumps, rows)) + "\n", encoding="utf8"
    )
    data = Ledger([logs], START, START + 3600000, "UTC").report()
    assert data["calls"] and marker not in json.dumps(data)
    html = render(data, False, lang=lang)
    assert marker not in html
    out = tmp_path / "report.html"
    out.write_text(html, encoding="utf8")
    page.set_viewport_size({"width": 360, "height": 800})
    page.goto(out.as_uri())
    page.click("#priorities > summary")
    toggle = page.locator("#contextStudy summary")
    toggle.focus()
    page.keyboard.press("Enter")
    box = page.locator("#contextStudy")
    assert box.locator("p").first.is_visible()
    assert not box.locator("button,input,a").count()
    for field in ("title", "status", "pilot", "reserve", "limit"):
        assert advice.context_evidence(lang)[field] in box.inner_text()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    with page.expect_download() as download:
        page.click("#csv")
    csv = download.value.path().read_text("utf8")
    assert marker not in csv and len(csv.splitlines()) == len(data["calls"]) + 1
