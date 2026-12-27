import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright


def test_offline_pilot():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 360, "height": 800})
        page.set_default_timeout(3500)
        traffic = []
        page.on("request", lambda req: traffic.append(req.url))
        page.goto((Path(__file__).resolve().parents[2] / "docs/PILOT.html").as_uri())
        status = page.locator("#status")
        scores = page.locator("li")
        expect(scores.first).to_contain_text("нет данных 5")
        card = page.locator("details").first
        card.locator("summary").click()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        fields = card.locator("select,input")
        fields.nth(0).select_option("1")
        expect(scores.first).to_contain_text("нет данных 5")
        fields.nth(1).fill("121")
        expect(scores.first).to_contain_text("0 из 5")
        fields.nth(1).fill("120")
        expect(scores.first).to_contain_text("1 из 5")
        expect(fields.nth(5)).to_be_disabled()
        fields.nth(4).select_option("1")
        expect(fields.nth(5)).to_be_enabled()
        with page.expect_download() as evt:
            page.locator("#save").click()
        copy = json.loads(evt.value.path().read_bytes())
        assert copy["rows"][0] == [1, 120, 0, 0, 1, 0, 0, 0]

        def load(data):
            page.locator("#load").set_input_files(
                {
                    "name": "data.json",
                    "mimeType": "application/json",
                    "buffer": json.dumps(data).encode(),
                }
            )

        page.reload()
        load(copy)
        expect(scores.first).to_contain_text("1 из 5")
        copy["rows"][0][7] = "PRIVATE_"
        load(copy)
        expect(page.locator("#notice")).to_contain_text("не подходит")
        expect(scores.first).to_contain_text("1 из 5")
        copy["rows"] = [
            [
                1,
                120 if i < 4 else 121,
                1 if i < 3 else 2,
                1 if i < 3 else 2,
                1,
                1 if i < 2 else 2,
                1 if i < 2 else 2,
                1,
            ]
            for i in range(5)
        ]
        load(copy)
        expect(status).to_contain_text("Все пять целей")
        copy["rows"][0][1] = 121
        load(copy)
        expect(status).to_contain_text("Часть целей")
        assert all(url.startswith(("file:", "blob:")) for url in traffic)
        browser.close()
