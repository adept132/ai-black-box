import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.analytics import Ledger
from ai_black_box.growth import evidence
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
