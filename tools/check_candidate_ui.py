"""Exercise the actual extracted bilingual Windows demos without network access."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def verify(page, path, lang, touch):
    issues = []
    page.on("pageerror", lambda _: issues.append("script"))
    page.on(
        "request",
        lambda r: (
            issues.append("network") if r.url.startswith(("http:", "https:")) else None
        ),
    )
    page.goto(path.resolve().as_uri())
    page.locator("#inspect").wait_for()
    assert page.locator("html").get_attribute("lang") == lang
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

    def activate(target):
        if touch:
            page.tap("#" + target)
        else:
            assert page.locator("#" + target + ":focus").count()
            page.keyboard.press("Enter")

    if not touch:
        for _ in range(4):
            page.keyboard.press("Tab")
    activate("inspect")
    assert page.evaluate("current.uncached") == 138000
    assert page.get_attribute("#panel", "aria-describedby") == "episodeStatus"
    if not touch:
        page.keyboard.press("Tab")
    for target, expected in (
        ("prevCall", 5973),
        ("nextCall", 138000),
        ("nextCall", 110892),
        ("returnCall", 138000),
    ):
        if not touch and not page.locator("#" + target + ":focus").count():
            page.keyboard.press("Tab")
        activate(target)
        assert page.evaluate("current.uncached") == expected
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    if touch:
        page.tap("#close")
    else:
        page.keyboard.press("Escape")
        assert page.locator("#inspect:focus").count()
    assert not page.locator("#panel").is_visible()
    assert not issues


def main(folder):
    checks = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        for lang, file in (("ru", "demo.html"), ("en", "demo-en.html")):
            for touch, width in ((False, 1366), (True, 360)):
                page = browser.new_page(
                    offline=True,
                    viewport=dict(width=width, height=800),
                    has_touch=touch,
                )
                verify(page, folder / file, lang, touch)
                page.close()
                checks.append(
                    dict(
                        lang=lang,
                        width=width,
                        input="emulated_touch" if touch else "keyboard",
                    )
                )
        print(json.dumps(dict(edge=browser.version, passed=checks)))
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    main(parser.parse_args().folder)
