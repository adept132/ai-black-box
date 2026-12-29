"""Fragment verdicts stay local to one open report, including in demo mode."""

import runpy
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.report import render, sample


def test_orders():
    path = Path(__file__).resolve().parents[2] / "tools" / "evaluate_delegation.py"
    module = runpy.run_path(str(path))
    evaluate = module["evaluate"]
    scores = evaluate()
    assert scores == evaluate()
    for relation, hits in [("direct", 2), ("siblings", 1), ("branches", 2)]:
        result = scores[relation]
        assert result["comparable"] == 10 and result["total"] == 12
        for method, tp in (("duration", hits), ("matches", 2)):
            data = result[method]
            assert data["reviewed"] == 4
            assert data["tp"] == tp and data["recall"] == tp / 4
            assert data["fp"] == data["fn"] == 4 - tp
        assert "poll_worker" not in result["matches"]["selected"]
    assert all(s["matches"]["fn"] == 0 for s in evaluate(12).values())


@pytest.mark.parametrize(
    "lang,width,similarity", [("en", 360, True), ("ru", 1280, False)]
)
def test_verdicts(page, lang, width, similarity):
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / "review.html"
        target.write_text(
            render(
                sample(episodes=not similarity, similarity=similarity), True, lang=lang
            ),
            encoding="utf8",
        )
        page.set_viewport_size(dict(width=width, height=830))

        def open_queue():
            page.goto(target.as_uri())
            page.click("#delegation > summary")
            page.click("#reviewQueue > summary")
            page.wait_for_selector(".queueVerdict")

        open_queue()
        snapshot = page.evaluate("()=>[JSON.stringify(D),JSON.stringify(localStorage)]")
        choices = page.locator(".queueVerdict")
        assert choices.first.input_value() == ""
        assert choices.first.locator("option").count() == 6
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if lang == "en":
            assert not any("А" <= c <= "я" for c in page.inner_text("#reviewQueue"))
        for i, key in enumerate(
            ("setup", "independent", "waiting", "repeat", "unknown")
        ):
            choices.nth(i).select_option(key)
        assert "5 / " in page.inner_text("#reviewSummary")
        title = page.locator(".queueCard").nth(3).locator("p").first.inner_text()
        page.select_option("#queueSort", "u")
        page.select_option("#queueReview", "repeat")
        assert choices.count() == 1 and choices.first.input_value() == "repeat"
        assert page.locator(".queueCard p").first.inner_text() == title
        choices.first.select_option("unknown")
        assert choices.count() == 0
        assert page.evaluate("document.activeElement.id==='queueReview'")
        page.select_option("#queueReview", "unknown")
        assert choices.count() == 2
        choices.first.select_option("")
        assert choices.count() == 1 and "4 / " in page.inner_text("#reviewSummary")
        assert (
            page.evaluate("()=>[JSON.stringify(D),JSON.stringify(localStorage)]")
            == snapshot
        )
        page.goto("about:blank")
        open_queue()
        assert "0 / " in page.inner_text("#reviewSummary")
        page.goto("about:blank")
