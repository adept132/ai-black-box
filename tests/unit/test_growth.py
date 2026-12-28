import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.analytics import Ledger
from ai_black_box.growth import Growth, evidence
from ai_black_box.report import render, sample


def scan(events):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for stream, items in enumerate(events):
            lines = [
                dict(type="session_meta", payload=dict(id=str(stream))),
                dict(type="turn_context", payload=dict(model="private-model")),
            ]
            for i, event in enumerate(items):
                if isinstance(event, dict) and "type" in event:
                    lines.append(event)
                    continue
                row = dict(event)
                t = row.pop("second", i)
                size = row.pop("size", 100 + i * 10)
                cached = row.pop("cached", 0)
                payload = dict(
                    thread_id=str(stream),
                    turn_id="task",
                    response_id=f"private-{stream}-{i}",
                    usage=dict(
                        input_tokens=size, cached_input_tokens=cached, output_tokens=75
                    ),
                )
                payload.update(row)
                lines.append(
                    dict(
                        timestamp=f"2026-01-01T00:00:{t:02d}Z",
                        type="token_usage_record",
                        payload=payload,
                    )
                )
            (folder / f"{stream}.jsonl").write_text(
                "".join(json.dumps(x) + "\n" for x in lines), encoding="utf8"
            )
        return Ledger([folder], 1767225600000, 1767225660000, "UTC").report()[
            "context_growth"
        ]


def annotation(**kw):
    return {
        **dict(
            mode="append",
            unit="input_tokens",
            previous_response_id="private-0-0",
            spans=[["user", 100, 104], ["tool", 105, 110]],
        ),
        **kw,
    }


@pytest.mark.parametrize(
    "change",
    [
        {"mode": "replace"},
        {"unit": "chars"},
        {"previous_response_id": "other"},
        {"spans": [["tool", 100, 108], ["tool", 107, 109]]},
        {"spans": [["user", 99, 103]]},
        {"spans": [["tool", 100, 111]]},
        {"spans": [["tool", False, 110]]},
        {"spans": [["private-name", 100, 110]]},
        {"spans": [["user", 100, 100]]},
        {"spans": None},
    ],
)
def test_invalid_evidence(change):
    assert (
        evidence(annotation(**change), {"id": "private-0-0", "usage": [100]}, 110)
        is None
    )


def test_linked_growth_and_cache_only():
    g = scan(
        [
            [
                dict(cached=90),
                dict(abb_context=annotation()),
                dict(size=110, cached=90),
                dict(size=100, cached=90),
            ],
            [dict(), dict(size=120)],
        ]
    )
    assert g["observed"] == dict(
        growth=30,
        positive=2,
        pairs=4,
        delta_input=20,
        delta_cached=0,
        delta_uncached=20,
        with_tool=0,
    )
    assert g["estimates"] == dict(user=4, tool=5, assistant=0, instructions=0)
    assert g["unknown_reasons"] == dict(partial=1, missing=20)
    assert g["excluded"] == dict(first=2)
    assert g["peaks"][0]["growth"] == 20
    assert "private" not in json.dumps(g)


def test_no_transfer_across_boundaries():
    g = scan(
        [
            [{}, dict(second=0), {}],
            [{}, dict(turn_id="other")],
            [{}, dict(type="compacted"), {}],
            [{}, dict(type="turn_context", payload=dict(model="new")), {}],
            [
                {},
                dict(
                    type="response_item",
                    payload=dict(
                        type="message", role="user", content=[dict(type="input_image")]
                    ),
                ),
                {},
            ],
            [{}, dict(usage={}), {}],
        ]
    )
    assert g["observed"]["pairs"] == 0
    assert g["excluded"] == dict(
        first=6, order=2, turn=1, compaction=1, model=1, image=1, gap=1
    )


def test_no_attribution_from_tool_length_or_roles():
    g = scan(
        [
            [
                {},
                dict(
                    type="response_item",
                    payload=dict(type="function_call_output", output="private" * 1500),
                ),
                dict(
                    type="response_item", payload=dict(type="message", role="assistant")
                ),
                {},
            ]
        ]
    )
    assert g["observed"]["with_tool"] == g["signals"]["mixed"] == g["unknown"] == 30
    assert "private" not in json.dumps(g)


def test_conflicting_annotations():
    g = scan(
        [
            [
                {},
                dict(abb_context=annotation()),
                dict(
                    size=110,
                    response_id="private-0-1",
                    abb_context=annotation(spans=[["user", 100, 110]]),
                ),
            ]
        ]
    )
    assert g["unknown_reasons"] == {"invalid": 10}


@pytest.mark.parametrize(("lang", "width"), [("en", 360), ("ru", 1366)])
def test_growth_panel(page, lang, width):
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "demo.html"
        out.write_text(render(sample(), True, lang=lang), encoding="utf8")
        page.set_viewport_size(dict(width=width, height=850))
        page.goto(out.as_uri())
        page.locator('#jump a[href="#growth"]').press("Enter")
        assert page.locator(".growthBars meter").evaluate_all(
            "items=>items.map(x=>x.value)"
        ) == [50, 140, 60, 20, 330]
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if lang == "en":
            assert not any("А" <= c <= "я" for c in page.inner_text("#growth"))
        page.locator(".growthPeak button").first.click()
        assert page.evaluate(
            "current.log_alias===D.context_growth.peaks[0].stream && current.call_index===D.context_growth.peaks[0].index"
        )
        page.keyboard.press("Escape")
        assert page.evaluate(
            "document.activeElement===document.querySelector('.growthPeak button')"
        )
        page.goto("about:blank")


def test_cache_loss_without_input_growth():
    g = scan([[dict(size=100, cached=100), dict(size=100, cached=0)]])
    assert g["observed"]["growth"] == 0
    assert g["observed"]["delta_uncached"] == 100
    assert g["usage"]["eligible"] == dict(calls=1, uncached=100)
    assert g["usage"]["first"] == dict(calls=1, uncached=0)
    assert not g["peaks"]


@pytest.mark.parametrize(("lang", "width"), [("en", 360), ("ru", 1366)])
def test_usage_overview(page, lang, width):
    with TemporaryDirectory() as tmp:
        out = Path(tmp) / "usage.html"
        out.write_text(render(sample(), True, lang=lang), encoding="utf8")
        page.set_viewport_size(dict(width=width, height=820))
        page.goto(out.as_uri())
        page.select_option("#fclass", "A")
        page.locator('#jump a[href="#usageOverview"]').press("Enter")
        page.wait_for_selector(".usageList button")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert page.evaluate("""() => {
          const group=D.context_growth.usage.eligible;
          const s=$('usageBody').innerText;
          return s.includes(pct(group.calls,all.length)) && s.includes(pct(group.uncached,D.totals.uncached));
        }""")
        if lang == "en":
            assert not any("А" <= c <= "я" for c in page.inner_text("#usageOverview"))
        for key in ("turn", "compaction", "first", "eligible", "excluded", "all"):
            page.locator(f'.usageGroups [data-reason="{key}"]').press("Enter")
            top = page.locator(".usageList button").first
            top.press("Enter")
            assert page.evaluate(
                """key=>current===all.filter(x=>key==="all"||x.pair===key||
              (key==="excluded" && x.pair!=="eligible")).sort(byU)[0]""",
                key,
            )
            page.keyboard.press("Escape")
            assert top.evaluate("el=>el===document.activeElement")
        page.locator("#usageBody > button").press("Enter")
        assert page.evaluate(
            "document.activeElement===document.querySelectorAll('.usageList button')[10]"
        )
        assert page.input_value("#fclass") == "A"
        page.goto("about:blank")


def test_tool_group_boundaries():
    ledger = Growth()
    for chars in (0, 1, 511, 512, 1999, 2000, 7999, 8000):
        call = dict(
            input=105,
            cached=80,
            uncached=25,
            tool_chars=chars,
            log_alias="L001",
            call_index=2,
        )
        ledger.accumulate(call, (100, 80), None, ("tool", "assistant"), "missing", None)
    ledger.accumulate(call, None, "gap", ("tool",), "missing", None)
    groups = ledger.result()["tool_groups"]
    assert {k: v["pairs"] for k, v in groups.items()} == {
        "no_tool": 0,
        "no_text": 1,
        "1_511": 2,
        "512_1999": 2,
        "2000_7999": 2,
        "8000_plus": 1,
    }
    assert groups["no_tool"]["median"] is groups["no_tool"]["p95"] is None
    for row in groups.values():
        assert row["mixed"] == row["pairs"] == row["up"] == row["positive"]
        assert row["uncached"] == 25 * row["pairs"]
        assert row["growth"] == 5 * row["pairs"]


def test_tool_group_quantiles_and_cache_loss():
    ledger = Growth()
    for i in range(-1, 19):
        call = dict(
            input=100 + i,
            cached=50 if i else 40,
            uncached=50 + i if i else 60,
            tool_chars=0,
            log_alias="L001",
            call_index=i + 3,
        )
        ledger.accumulate(call, (100, 50), None, (), "missing", None)
    group = ledger.result()["tool_groups"]["no_tool"]
    assert group == dict(
        pairs=20,
        positive=18,
        mixed=0,
        growth=171,
        median=8.5,
        p95=17,
        uncached=1180,
        up=19,
        flat=0,
        down=1,
    )


@pytest.fixture
def folder():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


def test_window_preserves_original_adjacency(page, folder):
    report = sample()
    target = folder / "gaps.html"
    target.write_text(render(report, True), encoding="utf8")
    page.goto(target.as_uri())
    result = page.evaluate("""() => {
        const stream=Object.values(logs)[0];
        const [a,b,c]=stream.slice(3,6);
        const cut=growthWindow([a,c]);
        const reverse=growthWindow([c,b,a]);
        return [cut.total.pairs,cut.excluded,reverse.total.pairs,reverse.total.di,c.input-a.input];
    }""")
    assert result[:3] == [0, {"turn": 1, "outside": 1}, 2]
    assert result[3] == result[4]


@pytest.mark.parametrize("lang,width", [("ru", 1280), ("en", 360)])
def test_growth_selection_and_return(page, folder, lang, width):
    report = sample()
    rows = report["calls"]
    # Give the synthetic selection enough increases for multiple pages.
    for row in rows:
        if row["pair"] == "eligible":
            row["input"] += row["call_index"] * 100
            row["cached"] = row["input"] - row["uncached"]
    target = folder / "selection.html"
    target.write_text(render(report, True, lang=lang), encoding="utf8")
    page.set_viewport_size(dict(width=width, height=820))
    page.goto(target.as_uri())
    page.click("#growth > summary")
    page.select_option("#growthScope", "view")
    page.select_option("#fproject_alias", "P01")
    page.select_option("#frole", index=1)
    page.fill("#d0", page.evaluate("shift(first,1)"))
    page.locator("#d0").dispatch_event("change")
    selected = page.evaluate("view.map(x=>[x.log_alias,x.call_index])")
    keys = {tuple(k) for k in selected}
    pairs = [
        (a, b)
        for a, b in zip(rows, rows[1:], strict=False)
        if b["pair"] == "eligible"
        and all((c["log_alias"], c["call_index"]) in keys for c in (a, b))
    ]
    assert len(pairs) > 20
    total = page.evaluate("growthWindow(view).total")
    assert total["pairs"] == len(pairs)
    assert total["growth"] == sum(max(0, b["input"] - a["input"]) for a, b in pairs)
    assert total["u"] == sum(b["uncached"] for _, b in pairs)
    assert page.locator("#growthBody").is_hidden()
    page.click(".gainPages > summary")
    page.locator(".gainPages .line button").last.press("Enter")
    card = page.locator(".gainCard").first
    assert card.locator(":scope > button").evaluate("b=>b===document.activeElement")
    card.locator("summary").press("Enter")
    match = card.locator("details button").first
    match.press("Enter")
    page.keyboard.press("Escape")
    assert match.evaluate("b=>b===document.activeElement")
    assert page.locator(".gainPages [role=status]").inner_text().startswith("11")
    assert page.evaluate("view.map(x=>[x.log_alias,x.call_index])") == selected
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    if lang == "en":
        assert not any("А" <= c <= "я" for c in page.inner_text("#growthWindow"))
    page.select_option("#growthScope", "all")
    assert page.locator("#growthBody").is_visible()
