import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from playwright.sync_api import sync_playwright

from ai_black_box.actions import RULES
from ai_black_box.cli import main
from ai_black_box.report import UI, render, sample


def test_catalog():
    messages = json.loads((UI / "en.json").read_text("utf8"))
    strings = re.findall(
        r"""tr\(("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')\)""",
        (UI / "app.js").read_text("utf8"),
    )
    assert len(strings) > 200
    for quoted in strings:
        assert quoted[1:-1].strip() in messages
    for rule, metric in RULES.values():
        assert messages[rule] and messages[metric]
    with pytest.raises(ValueError):
        render(sample(), lang="zz")


def test_language_cli(capsys):
    with TemporaryDirectory() as tmp:
        dest = Path(tmp) / "demo.html"
        assert main(["demo", "--lang", "en", "--out", str(dest)]) == 0
        assert '<html lang="en">' in dest.read_text("utf8")
        assert main(["demo", "--lang", "en", "--out", str(dest)]) == 5
        assert "already exists" in capsys.readouterr().err
        assert main(["scan", "--lang", "en", "--input", tmp, "--days", "-1"]) == 2
        assert "time range" in capsys.readouterr().err


def test_offline_language_switch():
    with TemporaryDirectory() as tmp, sync_playwright() as engine:
        report = sample()
        file = Path(tmp) / "example.html"
        file.write_text(render(report, True, lang="en"), "utf8")
        browser = engine.chromium.launch(channel="msedge")
        page = browser.new_page(
            offline=True, locale="en-US", viewport={"width": 360, "height": 800}
        )
        page.set_default_timeout(4000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(file.as_uri())
        assert page.inner_text("h1") == "Token usage"
        page.click("#health")
        assert not re.search("[а-яА-Я]", page.inner_text("body"))
        page.click("#health")
        page.click("#center")
        assert "Largest" not in page.inner_text("#title")
        assert "138,000" in page.inner_text("#panel")
        assert not re.search("[а-яА-Я]", page.inner_text("#panel"))
        page.keyboard.press("Escape")
        page.select_option("#fclass", "A")
        page.click("#inspect")
        page.click("#transfer")
        assert "Check whether" in page.input_value("#request")
        assert page.is_disabled("#clip")
        page.keyboard.press("Escape")
        page.click("#compareProjects")
        assert not re.search("[а-яА-Я]", page.inner_text("#comparison"))
        page.keyboard.press("Escape")
        for label in ["Обзор расхода", "Token usage"]:
            switch = page.locator("#language")
            assert switch.get_attribute("aria-label").startswith(switch.inner_text())
            page.click("#language")
            assert page.inner_text("h1") == label
            assert page.evaluate("sum(view)") == report["totals"]["uncached"]
        file.write_text(render(report, names={"P01": "Проект"}, lang="en"), "utf8")
        page.goto(file.as_uri())
        page.reload()
        assert "Проект" in page.inner_text("#projectList")
        assert not errors
        browser.close()


@pytest.mark.parametrize(
    "lang,error,heading",
    [
        ("ru", "Неверные аргументы", "Параметры:"),
        ("en", "invalid arguments", "options:"),
    ],
)
def test_help_and_errors(lang, error, heading, capsys):
    for command in [
        [],
        ["scan"],
        ["doctor"],
        ["action", "preview"],
        ["diagnose"],
        ["experiment", "list"],
    ]:
        with pytest.raises(SystemExit) as result:
            main([*command, "--lang", lang, "--help"])
        assert result.value.code == 0
        assert heading in capsys.readouterr().out
    with pytest.raises(SystemExit) as result:
        main(["scan", "--days", "PRIVATE_path", f"--lang={lang}"])
    assert result.value.code == 2
    output = capsys.readouterr()
    assert error in output.err and "PRIVATE" not in output.err and not output.out
