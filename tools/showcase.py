"""Render repository media from the built-in synthetic demo. Requires Edge and Pillow."""

from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image
from playwright.sync_api import sync_playwright

from ai_black_box.report import render, sample

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def select_demo_dates(page):
    # Explicit bounds keep OS-specific empty date placeholders out of English media.
    page.fill("#d0", "2026-01-01")
    page.fill("#d1", "2026-01-30")
    page.locator("#d1").blur()
    if not page.evaluate("view.length === 1620"):
        raise ValueError("The date range must include the full demo")


def capture(lang):
    screenshots = ASSETS / "screenshots"
    if lang == "ru":
        screenshots = screenshots / "ru"
    screenshots.mkdir(exist_ok=True, parents=True)
    (ASSETS / "animations").mkdir(exist_ok=True)
    with TemporaryDirectory() as tmp, sync_playwright() as pw:
        source = Path(tmp) / "demo.html"
        source.write_text(render(sample(), demo=True, lang=lang), "utf8")
        browser = pw.chromium.launch(channel="msedge")
        page = browser.new_page(
            viewport={"width": 1366, "height": 884},
            offline=True,
            locale="en-US" if lang == "en" else "ru-RU",
        )
        page.goto(source.as_uri())
        if not page.evaluate("D.demo && view.length === 1620"):
            raise ValueError("Expected the built-in demo")
        if lang == "en":
            select_demo_dates(page)
        page.screenshot(path=screenshots / "overview.png")
        page.click("#inspect")
        page.screenshot(path=screenshots / "episode.png")
        page.keyboard.press("Escape")
        page.locator("#intelligence").evaluate("e=>e.scrollIntoView()")
        page.screenshot(path=screenshots / "projects.png")
        page.set_viewport_size({"width": 390, "height": 844})
        page.evaluate("scrollTo(0,0)")
        page.screenshot(path=screenshots / "mobile.png")
        page.set_viewport_size({"width": 1120, "height": 720})
        page.reload()
        page.evaluate("scrollTo(0,0)")
        if lang == "en":
            select_demo_dates(page)
            animate(page)
        browser.close()


def animate(page):
    frames, delays = [], []

    def frame(delay):
        image = Image.open(BytesIO(page.screenshot()))
        frames.append(image.convert("P", palette=Image.Palette.ADAPTIVE, colors=192))
        delays.append(delay)

    frame(1800)
    page.evaluate("""() => {
        const cursor = document.createElement("div");
        cursor.id = "pointerDemo";
        cursor.style.cssText = "position:fixed; pointer-events:none; z-index:90; width:18px; height:18px; border-radius:50%; background:#FFC471; border:2px solid #10252D;box-shadow:0 0 0 4px #FFFFFFaa";
        document.body.append(cursor);
    }""")
    target = page.locator("#inspect").bounding_box()
    x, y = target["x"] + target["width"] / 2, target["y"] + target["height"] / 2
    for i in range(13):
        t = i / 12
        t = 3 * t * t - 2 * t * t * t
        page.eval_on_selector(
            "#pointerDemo",
            "(el,[x,y])=>{el.style.left=x-9+'px';el.style.top=y-9+'px'}",
            [180 + (x - 180) * t, 345 + (y - 345) * t],
        )
        frame(70 if i < 12 else 420)
    page.eval_on_selector("#pointerDemo", "el=>el.remove()")
    page.click("#inspect")
    frame(2500)
    for i in range(1, 11):
        t = i / 10
        page.eval_on_selector(
            "#panel",
            "(el,t)=>el.scrollTop=(el.scrollHeight-el.clientHeight)*t",
            t * t * (3 - 2 * t),
        )
        frame(80)
    frame(2800)
    page.keyboard.press("Escape")
    page.select_option("#fclass", "A")
    frame(1900)
    page.click("#inspectClass")
    frame(2100)
    page.keyboard.press("Escape")
    page.click("#reset")
    select_demo_dates(page)
    frame(800)
    frames[0].save(
        ASSETS / "animations" / "walkthrough.gif",
        save_all=True,
        append_images=frames[1:],
        duration=delays,
        optimize=True,
        disposal=1,
    )


if __name__ == "__main__":
    capture("en")
    capture("ru")
