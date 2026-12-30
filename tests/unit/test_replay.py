import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.cli import main
from ai_black_box.replay import replay


@pytest.fixture
def folder():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


def fixture(folder, capsys):
    logs = folder / "logs"
    logs.mkdir()
    events = []

    def add(kind, **payload):
        events.append(
            dict(
                type=kind,
                payload=payload,
                timestamp=f"2026-01-01T00:00:{len(events):02d}Z",
            )
        )

    def call(i, **kw):
        add(
            "token_usage_record",
            thread_id="private-stream",
            response_id=f"private-{i}",
            turn_id="private-turn",
            usage=dict(
                input_tokens=100 + i * 10, cached_input_tokens=0, output_tokens=2
            ),
            **kw,
        )

    add("session_meta", id="private-stream")
    add("turn_context", model="private-model")
    call(0)
    add("response_item", type="function_call_output", output="")
    call(1)
    add("response_item", type="custom_tool_call_output", output="private-result")
    add("response_item", type="message", role="assistant", content="private-comment")
    call(
        2,
        abb_context=dict(
            mode="append",
            unit="input_tokens",
            previous_response_id="private-1",
            spans=[["tool", 110, 117]],
        ),
    )
    add(
        "response_item",
        type="message",
        role="user",
        content=[dict(type="input_image", image_url="private-image")],
    )
    call(3)
    call(4)
    add(
        "response_item",
        type="function_call_output",
        output=[dict(type="output_image", image_url="private-image")],
    )
    call(5)
    call(6)
    call(7, abb_context={})
    call(8)
    add("turn_context", model="other")
    call(9)
    call(10)
    logfile = logs / "input.jsonl"
    lines = [json.dumps(x) for x in events]
    lines.insert(-1, "{")
    logfile.write_text("\n".join(lines) + "\n", encoding="utf8")
    html = folder / "out.html"
    out = folder / "out.json"
    assert (
        main(
            [
                "scan",
                "--from",
                "2026-01-01T00:00:00Z",
                "--to",
                "2026-01-02T00:00:00Z",
                "--input",
                str(logs),
                "--json",
                str(out),
                "--out",
                str(html),
            ]
        )
        == 3
    )
    capsys.readouterr()
    assert "private-" not in out.read_text("utf8")
    assert "private-" not in html.read_text("utf8")
    assert '"growth_version"' not in html.read_text("utf8")
    return out, json.loads(out.read_bytes())


def test_growth_roundtrip(folder, capsys):
    out, data = fixture(folder, capsys)
    calls = data["calls"]
    assert data["growth_version"] == 1
    expected = data.pop("context_growth")
    assert expected["excluded"] == dict(first=1, image=4, model=1, gap=1)
    assert expected["tool_coverage"] == dict(
        event_pairs=2, text_pairs=1, event_growth=20
    )
    assert expected["observed"]["with_tool"] == 10
    assert expected["signals"] == dict(tool=10, mixed=10, none=20)
    assert expected["unknown_reasons"] == dict(missing=20, partial=3, invalid=10)
    assert [c["growth"]["reason"] for c in calls] == [
        "first",
        None,
        None,
        "image",
        "image",
        "image",
        "image",
        None,
        None,
        "model",
        "gap",
    ]
    assert calls[3]["growth"]["input_image"] and not calls[3]["has_image"]
    assert calls[5]["growth"]["result_image"]
    assert calls[2]["growth"]["events"] == ["tool", "assistant"]
    assert calls[2]["growth"]["estimates"]["tool"] == 7
    assert replay(calls) == expected
    command = ["replay-growth", "--input", str(out)]
    assert main(command) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "verified"
    out.write_text(json.dumps(data), "utf8")
    assert main(command) == 0
    assert json.loads(capsys.readouterr().out) == dict(
        status="recomputed", context_growth=expected
    )
    data["context_growth"] = {}
    out.write_text(json.dumps(data), "utf8")
    assert main(command) == 3
    assert json.loads(capsys.readouterr().out)["status"] == "mismatch"


@pytest.mark.parametrize(
    "field,value",
    [
        ("reason", "secret"),
        ("events", ["secret"]),
        ("estimates", {"tool": 123}),
        ("result_image", True),
    ],
)
def test_invalid_snapshot(folder, capsys, field, value):
    out, data = fixture(folder, capsys)
    data["calls"][2]["growth"][field] = value
    out.write_text(json.dumps(data), "utf8")
    assert main(["replay-growth", "--input", str(out)]) == 2
    msg = capsys.readouterr().out
    assert "secret" not in msg and json.loads(msg)["status"] == "invalid"


@pytest.mark.parametrize("lang", ["en", "ru"])
def test_legacy_report(folder, capsys, lang):
    out = folder / "snapshot.json"
    out.write_text(
        json.dumps(
            dict(
                schema_version=2,
                calls=[{}],
                context_growth=dict(observed=dict(growth=70, secret="private")),
            )
        ),
        "utf8",
    )
    assert main(["replay-growth", "--input", str(out), "--lang", lang]) == 3
    msg = json.loads(capsys.readouterr().out)
    assert msg["status"] == "legacy" and msg["stored"] == {"growth": 70}
    assert ("Нет полей" if lang == "ru" else "No per-call") in msg["warning"]


def test_coverage_labels(folder, capsys, page):
    fixture(folder, capsys)
    page.goto((folder / "out.html").as_uri())
    page.click("#growth > summary")
    assert page.locator(".toolCoverage strong").all_text_contents() == [
        "Событие инструмента",
        "Из них с непустым текстом",
    ]
    assert "20" in page.locator(".toolCoverage div").first.inner_text()
    assert "10" in page.locator(".toolCoverage div").last.inner_text()


def test_usage_reconciles_and_replays_061(folder, capsys):
    out, data = fixture(folder, capsys)
    groups = data["context_growth"]["usage"]
    assert sum(row["calls"] for row in groups.values()) == data["totals"]["calls"]
    assert sum(row["uncached"] for row in groups.values()) == data["totals"]["uncached"]
    for key, row in groups.items():
        selected = [
            c["uncached"]
            for c in data["calls"]
            if (c["growth"]["reason"] or "eligible") == key
        ]
        assert row == dict(calls=len(selected), uncached=sum(selected))
    cmd = ["replay-growth", "--input", str(out)]
    del data["context_growth"]["usage"]
    out.write_text(json.dumps(data), "utf8")
    assert main(cmd) == 0
    assert json.loads(capsys.readouterr().out)["context_growth"]["usage"] == groups
    data["totals"]["uncached"] += 1
    out.write_text(json.dumps(data), "utf8")
    assert main(cmd) == 3
    assert json.loads(capsys.readouterr().out)["status"] == "mismatch"


def test_costly_gap_navigation(page, folder, capsys):
    fixture(folder, capsys)
    page.goto((folder / "out.html").as_uri())
    page.click("#usageOverview > summary")
    for key in ("gap", "first", "model", "image"):
        page.click(f'.usageGroups [data-reason="{key}"]')
        selected = page.locator(".usageList button").first
        selected.click()
        assert page.evaluate("current.pair") == key
        assert "Рост не рассчитан" in page.inner_text("#facts")
        assert "Изменение входа" not in page.inner_text("#facts")
        page.click("#nextCall" if key == "first" else "#prevCall")
        page.click("#returnCall")
        assert page.evaluate("current.pair") == key
        page.keyboard.press("Escape")
        assert selected.evaluate("el=>el===document.activeElement")
    assert page.evaluate("!D.columns.includes('growth') && !D.columns.includes('pair')")


def test_tool_groups_replay(folder, capsys):
    out, data = fixture(folder, capsys)
    cmd = ["replay-growth", "--input", str(out)]
    groups = data["context_growth"].pop("tool_groups")
    out.write_text(json.dumps(data), "utf8")
    assert main(cmd) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "verified"
    assert result["context_growth"]["tool_groups"] == groups
    groups["no_text"]["pairs"] += 1
    data["context_growth"]["tool_groups"] = groups
    out.write_text(json.dumps(data), "utf8")
    assert main(cmd) == 3


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_tool_groups_report(folder, capsys, page, lang):
    fixture(folder, capsys)
    page.set_viewport_size(dict(width=360, height=800))
    page.goto((folder / "out.html").as_uri() + "?lang=" + lang)
    page.click("#growth > summary")
    page.click(".toolDiagnostics > summary")
    assert page.locator(".toolGroup").count() == 6
    body = page.inner_text(".toolDiagnostics")
    assert ("Малая выборка" if lang == "ru" else "Small sample") in body
    assert ("не доказывает" if lang == "ru" else "does not establish") in body
    assert page.evaluate("document.documentElement.scrollWidth") <= 360


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_audit_metrics(folder, capsys, lang):
    out, data = fixture(folder, capsys)
    data["coverage"]["private-key"] = "private-value"
    out.write_text(json.dumps(data), "utf8")
    args = ["audit-metrics", "--input", str(out), "--lang", lang]
    assert main(args) == 0
    raw = capsys.readouterr().out
    assert "private-" not in raw
    result = json.loads(raw)
    assert result["reported_partial"] is True
    assert result["savings"] is None
    assert result["totals"] == data["totals"]
    assert result["observed"] == data["context_growth"]["observed"]
    assert result["usage"] == data["context_growth"]["usage"]
    assert result["shares"]["eligible_calls"] == round(
        result["observed"]["pairs"] / len(data["calls"]), 6
    )
    assert ("Exported" if lang == "en" else "Сверены") in result["scope"]
    data["totals"]["child_uncached"] += 1
    data["context_growth"]["observed"]["delta_cached"] -= 1
    data["context_growth"]["usage"]["first"]["calls"] += 1
    out.write_text(json.dumps(data), "utf8")
    assert main(args) == 3
    assert json.loads(capsys.readouterr().out)["differences"] == [
        "totals.child_uncached",
        "observed.delta_cached",
        "usage.first.calls",
    ]


@pytest.mark.parametrize(
    "key,value",
    [
        ("child", 1),
        ("task_alias", "private-name"),
        ("output", -1),
        ("reasoning", True),
        ("uncached", 999999),
    ],
)
def test_audit_invalid_row(folder, capsys, key, value):
    out, data = fixture(folder, capsys)
    data["calls"][0][key] = value
    out.write_text(json.dumps(data), "utf8")
    assert main(["audit-metrics", "--input", str(out)]) == 2
    captured = capsys.readouterr()
    assert not captured.out and captured.err and "private" not in captured.err


def test_audit_empty(folder, capsys):
    out, data = fixture(folder, capsys)
    data["calls"] = []
    for section in (
        data["totals"],
        data["context_growth"]["observed"],
        *data["context_growth"]["usage"].values(),
    ):
        section.update(dict.fromkeys(section, 0))
    out.write_text(json.dumps(data), "utf8")
    assert main(["audit-metrics", "--input", str(out)]) == 3
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "empty"
    assert all(v is None for v in result["shares"].values())


def test_growth_associations_ties_and_constants():
    from ai_black_box.metric_audit import associations

    assert associations([]) == dict(pairs=0, current_chars=None, prior_chars=None)
    assert associations([(1, 0, 1), (1, 0, 1), (3, 0, 4)]) == dict(
        pairs=3, current_chars=1, prior_chars=None
    )
    assert associations([(1, 1, -1), (2, 2, -2)])["current_chars"] == -1
    assert associations([(1, 1, 0)])["prior_chars"] is None
