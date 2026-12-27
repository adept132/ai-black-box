from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright
from test_metrics import example

from ai_black_box.report import render, sample


def test_file_report():
    with TemporaryDirectory() as tmp, sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page()
        page.set_default_timeout(3000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "request",
            lambda r: errors.append(r.url) if not r.url.startswith("file:") else None,
        )
        out = Path(tmp) / "report.html"
        for data, demo in [(sample(), True), (example().report(), False)]:
            html = render(data, demo)
            assert "PRIVATE_" not in html
            out.write_text(html, "utf8")
            page.goto(out.as_uri())
            assert not errors
            assert page.locator("#table tbody tr").count() == min(
                100, len(data["calls"])
            )
            page.select_option("#fclass", "A")
            page.click("#inspect")
            assert page.locator("#neighbors tbody tr").count() >= 2
            assert "PRIVATE_" not in page.input_value("#md")
            page.click("#transfer")
            assert page.is_disabled("#clip") == demo
            page.keyboard.press("Escape")
            with page.expect_download() as d:
                page.click("#csv")
            csv = d.value.path().read_text("utf8")
            assert "PRIVATE_" not in csv and len(csv.splitlines()) == 1 + sum(
                x["class"] == "A" for x in data["calls"]
            )
            page.click("#reset")
            assert page.evaluate("view.length") == len(data["calls"])
            page.set_viewport_size(dict(width=360, height=780))
            assert page.evaluate("document.documentElement.scrollWidth<=360")
            assert not errors
        demo_data = sample()
        out.write_text(render(demo_data, True), "utf8")
        page.goto(out.as_uri())
        for size in [0, 9, 10]:
            page.evaluate(
                """size=>{
              const b=$('border').value
              const data=[-1,1].flatMap(side=>Array.from({length:size},(_,i)=>({
               day:shift(b,side),task_alias:i===0?'shared':side+'-'+i,model:side>0?'M1':'M2',
               pause_bin:2,low:side<0,new_turn:true,uncached:500,output:100
              })))
              compare(data)
            }""",
                size,
            )
            text = page.inner_text("#weeks")
            assert ("Мало данных" in text) == (size < 10)
            if size:
                assert "общих задач 1" in text
        assert not errors
        browser.close()
