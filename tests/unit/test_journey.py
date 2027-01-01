"""Synthetic route through the local report, with no calls to a model."""

import re

import pytest

from ai_black_box import advice
from ai_black_box.report import demo_calendar, render, sample


@pytest.mark.parametrize("lang", ["ru", "en"])
@pytest.mark.parametrize("width", [360, 1366])
def test_review_path(page, tmp_path, lang, width):
    out = tmp_path / "journey.html"
    out.write_text(
        render(sample(), True, experiments=demo_calendar(), lang=lang), "utf8"
    )
    page.set_viewport_size(dict(width=width, height=800))
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on(
        "request", lambda r: None if r.url.startswith("file:") else errors.append(r.url)
    )
    page.goto(out.as_uri())

    def check(selector):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if lang == "en":
            assert not re.search("[А-Яа-я]", page.inner_text(selector))
        assert not errors

    check("#lead")
    assert page.evaluate(
        "document.querySelector('.peakShare').textContent.startsWith(pct(138000,sum(view)))"
    )
    assert page.locator(".peakSignal").is_visible()
    page.press("#inspect", "Enter")
    assert page.locator(".signalReason").count() == 1
    assert "%" in page.inner_text(".signalScope")
    assert not page.locator("#transfer").count()
    page.keyboard.press("Escape")
    assert page.locator("#inspect:focus").count()
    page.press("#reviewFirst", "Enter")
    page.wait_for_selector(".priorityCard")
    assert page.locator("#priorities > summary:focus").count()
    page.select_option("#reviewOrder", "review")
    check("#priorities")
    card = page.locator(".priorityCard").first
    for field in [".usageFact", ".usageEstimate", ".usageHypothesis", ".projectCheck"]:
        assert card.locator(field).is_visible()
    assert page.evaluate("""()=>{
      const rates={handoff:10,"trim-output":10,checkpoints:10};
      const groups=rankSignals(view,partial,rates);
      const measured=view.filter(r=>r.action && r.project_alias!=="P00");
      return groups.reduce((acc,g)=>acc+g.u,0)===sum(measured)
        && groups.reduce((acc,g)=>acc+g.calls,0)===measured.length
        && projectCheck(groups[0],true)!==projectCheck(groups[0],false);
    }""")
    trigger = page.locator(".prepareRequest").first
    trigger.press("Enter")
    assert page.locator("#request:focus").count()
    assert page.is_disabled("#clip")
    assert not re.search(r"PRIVATE_|[PGL]\d{2}", page.input_value("#request"))
    check("#prompt")
    page.press(".discardRequest", "Enter")
    assert not page.locator("#request").count()
    assert page.locator("#transfer:focus").count()
    page.keyboard.press("Escape")
    assert page.locator(".prepareRequest:focus").count()

    page.press("#calendar > summary", "Enter")
    page.select_option("#calendarProject", "P01")
    page.select_option("#calendarState", "finished")
    page.press(".rework summary", "Enter")
    fields = page.locator(".rework input")
    status = page.locator(".reworkStatus")
    assert "%" not in status.inner_text()
    fields.first.fill("0")
    fields.last.fill("1")
    assert "→" in status.inner_text() and "%" in status.inner_text()
    check(".rework")
    fields.first.fill("9999")
    assert fields.first.get_attribute("aria-invalid") == "true"
    assert "→" not in status.inner_text()
    fields.first.fill("0")
    page.select_option("#calendarProject", "P02")
    assert page.locator(".rework input").first.input_value() == ""
    page.select_option("#calendarProject", "P01")
    assert page.locator(".rework input").last.input_value() == "1"
    page.press(".rework summary", "Enter")
    page.press(".rework button", "Enter")
    assert page.locator(".rework input").last.input_value() == ""
    check("#timeline")


def test_evidence_labels():
    for key in advice.CARDS:
        item = advice.card(key, compact=True)
        assert item["usage_basis"] == "measured"
        assert item["effect_basis"] == "unconfirmed"
        assert (item["scenario_basis"] == "unknown") == (
            key in ("issue-draft", "split-work")
        )
