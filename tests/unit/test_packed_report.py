import base64
import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from test_metrics import example

from ai_black_box import report
from ai_black_box.actions import recommend


def test_large_sort_matches_stable_reference(page):
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "sort.html"
        path.write_bytes(report.render(report.sample(), as_bytes=True))
        page.goto(path.as_uri())
        assert page.evaluate("""() => {
            const rows = Array.from({length:50001}, (_,i) => ({
                uncached: i % 17, timestamp_ms: (50001-i) % 13
            }));
            for (const max of [100, Number.MAX_SAFE_INTEGER]) {
                rows[25000].uncached = max;
                const expected = rows.slice().sort((a,b) =>
                    b.uncached-a.uncached || a.timestamp_ms-b.timestamp_ms);
                if (!sortUncached(rows.slice()).every((r,i)=>r===expected[i])) return false;
            }
            return true;
        }""")
        page.goto("about:blank")


def test_packed_chunks_and_unicode(monkeypatch):
    monkeypatch.setattr(report, "PACK_AT", 4096)
    data = example().report()
    marker = "</script><script>PRIVATE_CANARY</script>Русский"
    data["calls"] = [
        dict(data["calls"][0], model=marker, call_index=i) for i in range(4097)
    ]
    data["totals"]["calls"] = len(data["calls"])
    html = report.render(data, as_bytes=True, release_calls=True)
    assert not data["calls"] and b"PRIVATE_CANARY" not in html
    blob = html.split(b'type="application/octet-stream">')[1].split(b"</script>")[0]
    decoded = json.loads(gzip.decompress(base64.b64decode(blob, validate=True)))
    assert len(decoded["calls"]) == 4097
    assert decoded["dictionaries"][decoded["columns"].index("model")] == [marker]
    assert decoded["calls"][-1][decoded["columns"].index("call_index")] == 4096


@pytest.mark.parametrize("lang,width", [("ru", 360), ("en", 1280)])
def test_offline_packed_report(page, monkeypatch, lang, width):
    monkeypatch.setattr(report, "PACK_AT", 1)
    data = report.sample(similarity=True)
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "large.html"
        path.write_bytes(report.render(data, lang=lang, as_bytes=True))
        page.set_viewport_size(dict(width=width, height=900))
        requests = []
        page.on("request", lambda r: requests.append(r.url))
        page.goto(path.as_uri())
        page.locator("html:not(.opening) #cards").wait_for()
        assert page.evaluate("document.documentElement.lang") == lang
        assert not page.locator("#overview").count()
        assert page.evaluate(
            'performance.getEntriesByName("overview-painted")[0].startTime < performance.getEntriesByName("report-ready")[0].startTime'
        )
        calls = page.evaluate("D.calls.map(({action,day,role,...call})=>[call,action])")
        assert calls == [[x, recommend(x)] for x in data["calls"]]
        page.click("#delegation > summary")
        page.click("#reviewQueue > summary")
        target = page.locator(".queueSide button").first
        target.press("Enter")
        page.keyboard.press("Escape")
        assert target.evaluate("b=>b===document.activeElement")
        assert requests == [path.as_uri()]
        page.click("#language")
        other = "ru" if lang == "en" else "en"
        page.wait_for_url(path.as_uri() + "?lang=" + other)
        page.locator(f'html[lang="{other}"]:not(.opening) #cards').wait_for()
        assert page.evaluate("view.length") == len(calls)
        page.goto("about:blank")


@pytest.mark.parametrize(
    "lang,warning", [("ru", "Неполные данные"), ("en", "Partial data")]
)
def test_static_totals_survive_missing_decoder(page, monkeypatch, lang, warning):
    monkeypatch.setattr(report, "PACK_AT", 1)
    data = example().report()
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "partial.html"
        path.write_bytes(report.render(data, lang=lang, as_bytes=True))
        page.set_viewport_size(dict(width=360, height=900))
        page.add_init_script("window.DecompressionStream=undefined")
        page.goto(path.as_uri())
        page.locator("#overviewStatus").filter(
            has_text="DecompressionStream"
        ).wait_for()
        assert warning in page.inner_text("#overviewHealth")
        assert page.locator("#overviewCards strong").first.inner_text() == "7"
        assert "DecompressionStream" in page.inner_text("#overviewStatus")
        assert page.is_hidden("#filters")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.goto("about:blank")
