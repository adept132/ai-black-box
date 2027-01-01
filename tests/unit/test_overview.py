from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.analytics import Ledger
from ai_black_box.report import render, sample


@pytest.fixture
def folder():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


def load(page, folder, data):
    out = folder / "index.html"
    out.write_text(render(data, True), "utf8")
    page.goto(out.as_uri())


@pytest.mark.parametrize(
    ("stamp", "expected"),
    [
        ("1970-01-01T00:00:00Z", "inside"),
        ("1970-01-01T00:00:01Z", "outside"),
        ("?", "unknown"),
        (None, "empty"),
    ],
)
def test_coverage(page, folder, stamp, expected):
    import json

    log = folder / "source.jsonl"
    event = dict(type="event_msg", timestamp=stamp, payload=dict(type="token_count"))
    log.write_text(json.dumps(event) + "\n" if stamp else "", "utf8")
    ledger = Ledger([log], 0, 1000, "UTC")
    assert ledger.code == (3 if stamp else 0)
    if stamp:
        assert ledger.c["unsupported_" + expected] == 1
    load(page, folder, ledger.report())
    missing = expected in ("inside", "unknown")
    assert ("Детализация недоступна" if missing else "Нет событий") in page.inner_text(
        "#lead"
    )
    assert page.locator("#cards strong").first.inner_text() == ("—" if missing else "0")
    assert not page.is_visible("#intelligence")
    assert not page.is_visible("#inspect")


def test_partial_and_no_matches(page, folder):
    data = sample()
    data["warnings"] = ["partial"]
    data["coverage"].update(unsupported=1, unsupported_inside=1)
    load(page, folder, data)
    assert "По доступным вызовам" in page.inner_text("#health")
    page.fill("#d0", "2026-01-20")
    page.fill("#d1", "2026-01-02")
    assert "Дата начала позже даты окончания" in page.inner_text("#dateError")
    page.click("#reset")
    page.select_option("#fproject_alias", "P01")
    page.select_option("#fgroup_alias", "G02")
    assert "Нет совпадений" in page.inner_text("#lead")
    assert not page.is_visible("#center")
    page.click("#reset")
    assert page.is_visible("#center")


def test_first_screen_and_call_identity(page, folder):
    load(page, folder, sample())
    for width, height in [(360, 800), (1366, 768), (1280, 720)]:
        page.set_viewport_size(dict(width=width, height=height))
        for selector in ["#cards", "#inspect", "#center", "#inspectClass"]:
            rect = page.locator(selector).bounding_box()
            assert rect["y"] + rect["height"] <= height
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert "178" in page.inner_text("#lead") and "58,7%" in page.inner_text("#lead")
    page.click("#inspectClass")
    assert page.evaluate("current.uncached") == 113793
    page.keyboard.press("Escape")
    for category, amount in [("", 138000), ("A", 113793)]:
        page.select_option("#fclass", category)
        page.click("#inspect")
        assert page.evaluate("current.uncached") == amount
        title = page.inner_text("#title")
        page.keyboard.press("Escape")
        page.click("#center")
        assert page.inner_text("#title") == title
        assert title in page.inner_text("#action h2")
        page.keyboard.press("Escape")


def test_mixed_archive(page, folder):
    from test_metrics import FIX, START

    log = folder / "legacy.jsonl"
    log.write_text(
        '{"type":"event_msg","timestamp":"2026-01-01T00:01:00Z",'
        '"payload":{"type":"token_count"}}\n',
        "utf8",
    )
    ledger = Ledger([FIX, log], START, START + 3600000, "UTC")
    report = ledger.report()
    assert report["coverage"]["unsupported"]
    assert not report["archive_only"]
    load(page, folder, report)
    assert "По доступным вызовам" in page.inner_text("#health")
    assert page.locator("#cards strong").first.inner_text() == "7"
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == "lead"


@pytest.fixture
def demo(page, folder):
    page.set_viewport_size(dict(width=1366, height=768))
    load(page, folder, sample())
    return page


def test_navigation_and_return(demo):
    p = demo
    assert (
        p.locator("#chart").bounding_box()["y"]
        < p.locator("#intelligence").bounding_box()["y"]
    )
    p.eval_on_selector("#table", "t=>t.scrollTop=t.scrollHeight")
    p.click("#next")
    assert p.inner_text("#page").startswith("Строки 101–200")
    assert p.eval_on_selector("#table", "t=>t.scrollTop") == 0
    assert p.locator("[data-row]").first.get_attribute("data-row") == "100"
    p.click('[data-row="130"]')
    pos = p.eval_on_selector("#table", "t=>t.scrollTop")
    p.keyboard.press("Escape")
    assert p.evaluate("document.activeElement.dataset.row") == "130"
    assert p.eval_on_selector("#table", "t=>t.scrollTop") == pos > 0
    p.select_option("#sort", "output")
    assert p.eval_on_selector("#table", "t=>t.scrollTop") == 0
    assert p.inner_text("#page").startswith("Строки 1–100")
    p.eval_on_selector("#table", "t=>t.scrollTop=100")
    p.select_option("#fclass", "A")
    assert p.eval_on_selector("#table", "t=>t.scrollTop") == 0


def test_date_recovery(demo):
    p = demo
    p.fill("#d0", "2026-01-10")
    p.fill("#d1", "2026-01-03")
    assert p.is_disabled("#csv") and p.is_visible("#swap")
    assert p.get_by_role("alert").is_visible()
    assert p.get_attribute("#d0", "aria-invalid") == "true"
    p.click("#swap")
    assert p.input_value("#d0") == "2026-01-03"
    assert p.input_value("#d1") == "2026-01-10"
    p.fill("#d0", "2026-01-10")
    assert "Один день" in p.inner_text("#selection") and p.is_enabled("#csv")
    p.fill("#d0", "2025-12-10")
    assert "пределах снимка" in p.inner_text("#dateError")
    assert p.is_disabled("#csv") and not p.is_visible("#swap")
    p.click("#clearDates")
    assert not p.input_value("#d0") and p.is_enabled("#csv")


def test_project_filter_routes(demo):
    p = demo
    fields = {
        "fclass": "D",
        "fflags": "large_tool",
        "fmodel": "M1",
        "frole": "Основной",
        "d0": "2026-01-01",
        "d1": "2026-01-08",
    }

    def csv():
        assert all(p.input_value("#" + key) == v for key, v in fields.items())
        with p.expect_download() as event:
            p.click("#csv")
        return event.value.path().read_bytes()

    for key, value in fields.items():
        if key.startswith("d"):
            p.fill("#" + key, value)
        else:
            p.select_option("#" + key, value)
    p.click('[data-project="P01"]')
    ranked = csv()
    p.select_option("#fproject_alias", "")
    p.select_option("#fproject_alias", "P01")
    assert csv() == ranked
    p.select_option("#fgroup_alias", "G02")
    assert p.is_visible("#clearGroup")
    assert p.input_value("#fproject_alias") == "P01"
    p.click("#clearGroup")
    assert csv() == ranked


def test_dialog_scope_and_labels(demo):
    p = demo
    assert "вход − кеш" in p.inner_text("#units")
    assert p.locator('[data-g="G01"]').count() == 1
    assert "Поток" in p.inner_text("#tree")
    p.click('[data-g="G01"]')
    assert p.evaluate("new Set(view.map(x=>x.log_alias)).size") == 2
    p.click("#reset")
    assert "Передать контекст" in p.inner_text("#projectDetail")
    p.click("#inspect")
    assert all(
        k in p.inner_text("#title")
        for k in ["Проект P", "диалог G", "поток L", "вызов "]
    )
    p.keyboard.press("Escape")
    p.select_option("#fclass", "A")
    for size in [21, 11, 5, 2, 1]:
        p.evaluate("""n=>{all.splice(0,all.length,...view.slice(0,n));draw()}""", size)
        assert f"Эпизодов {size} ·" in p.inner_text("#lead")


def test_week_filters_and_medians(demo):
    p = demo
    p.select_option("#fproject_alias", "P01")
    assert "P01" in p.inner_text("#weekScope")

    def fixed():
        p.click("#compareProjects")
        row = p.locator("#projectWeeks tbody tr").first.locator("td").all_inner_texts()
        label = p.inner_text("#windowDates")
        p.keyboard.press("Escape")
        return row, label

    row, label = fixed()
    assert "Фиксированные" in label
    assert row[-1] == "0 / 0"
    for i in range(2):
        observed = p.locator("#weeks tbody tr").nth(i).locator("td").all_inner_texts()
        assert observed[5:7] == row[1 + i * 2 : 3 + i * 2]
    p.click("#next")
    old = p.inner_text("#weekScope")
    p.fill("#border", "2026-01-20")
    assert old != p.inner_text("#weekScope")
    assert p.inner_text("#page").startswith("Строки 101–200")
    assert fixed() == (row, label)


def test_global_coverage(page, folder):
    import json

    log = folder / "usage.jsonl"

    def event(stamp):
        return (
            json.dumps(dict(timestamp=stamp, type="token_usage_record", payload={}))
            + "\n"
        )

    data = event("1970-01-01T00:00:01Z")
    log.write_text(data, "utf8")
    assert Ledger([log], 0, 1000, "UTC").report()["archive_only"]
    log.write_text(data + event("1970-01-01T00:00:00Z") + event("?") + "bad\n", "utf8")
    report = Ledger([log], 0, 1000, "UTC").report()
    assert not report["archive_only"]
    assert all(
        report["coverage"]["rejected_" + k] == 1
        for k in ("inside", "outside", "unknown")
    )
    load(page, folder, report)
    page.click("#health")
    text = page.inner_text("#coverage")
    assert "повреждённых строк 1" in text and "invalid_lines" not in text
    assert text.count("Отклонённых записей расхода · 1") == 3


def test_incomplete_task_counts(page, folder):
    from test_projects import journal, ledger

    (folder / "logs").mkdir()
    journal(folder, "root", folder, [("a", None, 150), ("b", None, 90)])
    log = folder / "logs/root.jsonl"
    lines = log.read_bytes().splitlines(keepends=True)
    log.write_bytes(b"".join(lines[:-1]))
    load(page, folder, ledger(folder).report())
    assert (
        page.locator("#weeks tbody tr").first.locator("td").nth(5).inner_text() == "2"
    )
    page.click("#compareProjects")
    cells = page.locator("#projectWeeks tbody tr").first.locator("td").all_inner_texts()
    assert cells[1:3] == ["1", "150"]
    assert cells[-1] == "1 / 0"
    page.keyboard.press("Escape")


def test_keyboard_chart_and_period(demo):
    p = demo
    p.fill("#d0", "2026-01-02")
    p.fill("#d1", "2026-01-09")
    assert p.locator("#chart button[tabindex='0']").count() == 1
    assert p.locator("#dayRows tbody tr").count() == 8
    p.focus("#jump a:last-child")
    p.keyboard.press("Tab")
    assert p.evaluate("document.activeElement.dataset.day") == "2026-01-02"
    p.keyboard.press("End")
    assert "2026-01-09" in p.inner_text("#activeDay")
    p.keyboard.press("ArrowLeft")
    assert "2026-01-08" in p.inner_text("#activeDay")
    p.keyboard.press("Enter")
    assert p.input_value("#d0") == p.input_value("#d1") == "2026-01-08"
    p.keyboard.press("Tab")
    assert p.evaluate("document.activeElement.id") == "restoreDays"
    p.keyboard.press("Enter")
    assert (p.input_value("#d0"), p.input_value("#d1")) == ("2026-01-02", "2026-01-09")
    assert p.evaluate("document.activeElement.dataset.day") == "2026-01-08"
    p.keyboard.press("Tab")
    assert p.evaluate("document.activeElement.parentElement.id") == "dailyValues"


def test_touch_chart_and_mobile_neighbors(new_page, folder):
    touch = new_page(viewport={"width": 360, "height": 800}, has_touch=True)
    try:
        load(touch, folder, sample())
        day = touch.locator("#chart button").nth(2)
        assert day.bounding_box()["width"] >= 44
        day.tap()
        assert "2026-01-03" in touch.inner_text("#activeDay")
        touch.tap("#restoreDays")
        touch.tap("#inspect")
        assert touch.get_by_role("dialog", name="Проект", exact=False).is_visible()
        assert not touch.is_visible("#neighbors")
        values = touch.locator("#trio strong")
        assert values.count() == 3
        for el in values.all():
            assert el.evaluate(
                "el=>{const r=el.getBoundingClientRect();return r.x>=0 && r.right<=innerWidth && r.bottom<=innerHeight && el.scrollWidth<=el.clientWidth}"
            )
        assert values.nth(1).inner_text().replace("\xa0", "") == "138000"
        touch.focus("#fullCalls summary")
        touch.keyboard.press("Enter")
        touch.keyboard.press("Tab")
        assert touch.evaluate("document.activeElement.id") == "neighbors"
        touch.keyboard.press("ArrowRight")
        assert touch.eval_on_selector(
            "#neighbors",
            """el=>new Promise(resolve=>{
            let frames=60;
            function check(){
                if(el.scrollLeft>0 || !--frames) resolve(el.scrollLeft>0);
                else requestAnimationFrame(check);
            }
            check();
        })""",
        )
        assert touch.evaluate(
            "document.documentElement.scrollWidth<=360 && $('panel').scrollWidth<=$('panel').clientWidth"
        )
    finally:
        touch.close()


def test_dialog_names_live_status_and_focus(demo):
    p = demo
    p.click("#inspect")
    assert p.get_by_role("dialog", name="Проект").is_visible()
    status = p.get_by_role("status").filter(has_text="по убыванию U")
    assert "Пик 1 из" in status.inner_text()
    p.get_by_role("button", name="Следующий по U").click()
    assert "Пик 2 из" in status.inner_text()
    assert p.evaluate("$('episodeStatus').textContent.includes(n(current.uncached))")
    p.click("#earlier")
    assert p.evaluate("document.activeElement.id") == "later"
    p.keyboard.press("Escape")
    assert p.evaluate("document.activeElement.id") == "inspect"
    p.click("#inspectClass")
    p.click("#transfer")
    assert p.get_by_role("textbox", name="Запрос для Codex").is_visible()
    assert p.evaluate("document.activeElement.id") == "request"
    assert p.eval_on_selector(
        "#request", "el=>el.scrollTop===0 && el.selectionStart===0"
    )
    p.keyboard.press("Escape")
    assert p.evaluate("document.activeElement.id") == "inspectClass"
    p.click("#compareProjects")
    assert p.get_by_role(
        "dialog", name="Завершённые задачи одного проекта"
    ).is_visible()
    p.keyboard.press("Escape")
    assert p.evaluate("document.activeElement.id") == "compareProjects"


def test_visible_scope_and_hidden_diagnostics(demo):
    p = demo
    p.select_option("#fproject_alias", "P01")
    p.select_option("#fclass", "A")
    assert "P01" in p.inner_text("#activeScope")
    assert "Класс · A" in p.inner_text("#activeScope")
    assert "Весь снимок без фильтров" in p.inner_text("#projectScope")
    assert not p.is_visible("#resolution")
    p.get_by_text("Как определён проект").click()
    assert p.is_visible("#resolution")
    assert p.locator("header svg").get_attribute("aria-hidden") == "true"
    p.click("#reset")
    assert not p.inner_text("#activeScope")


def test_missing_day_is_distinct_from_zero(page, folder):
    from test_projects import journal, ledger

    (folder / "logs").mkdir()
    journal(folder, "root", folder, [("a", None, 0), ("b", None, 90)])
    load(page, folder, ledger(folder).report())
    assert "Вне кеша 0" in page.inner_text("#activeDay")
    page.focus("#chart button")
    page.keyboard.press("End")
    assert "Нет наблюдений" in page.inner_text("#activeDay")
    page.keyboard.press("Enter")
    assert not page.input_value("#d0")
    page.keyboard.press("Home")
    assert "Вне кеша 0" in page.inner_text("#activeDay")
    page.keyboard.press("Enter")
    assert page.input_value("#d0") == "2026-01-01"
    assert page.is_visible("#restoreDays")


@pytest.mark.parametrize("allowed", [True, False])
def test_transfer_feedback(page, folder, allowed):
    out = folder / "real.html"
    data = sample()
    out.write_text(render(data, names={"P01": "PRIVATE_ALIAS"}), "utf8")
    page.goto(out.as_uri())
    page.evaluate(
        """ok=>Object.defineProperty(navigator,'clipboard',{value:{writeText: async text=>{
        if(!ok) throw Error('denied');
        window.copied=text;
    }}})""",
        allowed,
    )
    page.click("#inspectClass")
    page.get_by_role("button", name="Подготовить запрос для Codex").click()
    text = page.input_value("#request")
    assert "handoff" in text and "PRIVATE_" not in text and "P01" not in text
    assert "не запускай эксперимент" in text
    page.click("#clip")
    status = page.locator("#prompt [role=status]")
    assert status.get_attribute("aria-live") == "polite"
    if allowed:
        assert "Скопировано" in status.inner_text()
        assert page.evaluate("window.copied") == text
    else:
        assert "Ctrl+C" in status.inner_text()
        assert page.evaluate("$('request').selectionEnd===$('request').value.length")
    page.keyboard.press("Escape")
    assert list(folder.iterdir()) == [out]


def test_demo_disclosure_and_manual_note(demo):
    p = demo
    p.click("#inspectClass")
    assert "Копирование запроса и применение отключены" in p.inner_text("#action")
    p.keyboard.press("Escape")
    p.get_by_text("Заметка для ручного использования", exact=True).first.click()
    assert p.locator("#projectDetail textarea").input_value().startswith("## ")
    assert "вручную" in p.inner_text("#projectDetail")
    assert p.locator("#projectDetail blockquote").count() == 0


def test_project_preview_text(page, folder):
    data = sample()
    data["projects"][0]["action"] = "trim-output"
    out = folder / "preview.html"
    out.write_text(render(data), "utf8")
    page.goto(out.as_uri())
    page.get_by_text("Предпросмотр изменения AGENTS.md", exact=True).click()
    assert "--local-preview" in page.inner_text("#projectDetail code")
    assert page.inner_text("#projectDetail blockquote") == page.evaluate(
        "D.rules['trim-output'][0]"
    )
    assert page.inner_text("#projectDetail blockquote") != page.input_value(
        "#projectDetail textarea"
    )


def test_report_history_states(page, folder):
    data = sample()
    out = folder / "history.html"

    def show(history):
        out.write_text(render(data, experiments=history), "utf8")
        page.goto(out.as_uri())
        page.click("#compareProjects")
        assert "Снимок создан" in page.inner_text("#snapshot")
        text = page.inner_text("#checks")
        page.keyboard.press("Escape")
        return text

    assert "История не включена" in show(None)
    history = dict(finished={}, active={}, incompatible=[])
    assert "Нет завершённых проверок" in show(history)
    history["incompatible"] = ["P01"]
    history["active"]["P02"] = dict(action="handoff", due=2051222400000)
    text = show(history)
    assert "Есть несовместимые замеры" in text and "Проверить после" in text
    assert "experiment check E_ID" in text and "experiment list" in text
    x = dict(
        action="trim-output",
        samples=[dict(tasks=10, eligible=50), dict(tasks=9, eligible=40)],
        delta=-12,
        status="decreased",
        quality="same",
    )
    history["finished"]["P01"] = x
    text = show(history)
    assert "Мало данных" in text and "-12" not in text and "10 / 9" in text
    x["samples"][1]["tasks"] = 10
    text = show(history)
    assert "-12 п. п." in text and "Снизилось" in text and "Без изменений" in text
    x["samples"][1]["partial"] = True
    assert "Неполное покрытие" in show(history)


@pytest.mark.parametrize("named", [False, True])
def test_private_exports(page, folder, named):
    page.set_viewport_size(dict(width=360, height=800))
    report = sample()
    out = folder / "private.html"
    names = {"P01": "PRIVATE_NAME"} if named else {}
    out.write_text(render(report, names=names), "utf8")
    page.goto(out.as_uri())
    text = page.inner_text("#scope")
    assert "Личный отчёт" in text and "точное время" in text
    assert ("содержит названия" in text) == named
    assert page.evaluate("document.documentElement.scrollWidth<=360")
    assert "все строки выборки" in page.inner_text("#csvScope")
    page.click("#previewCard")
    assert page.is_visible("#md")
    md = page.input_value("#md")
    assert "PRIVATE_" not in md and "2026-" not in md and "P01" not in md
    page.keyboard.press("Escape")
    with page.expect_download() as event:
        page.click("#csv")
    csv = event.value.path().read_text("utf8")
    assert "PRIVATE_" not in csv and "2026-" in csv
    assert len(csv.splitlines()) == 1 + len(report["calls"])


def test_reuse_unchanged_sections(demo):
    p = demo
    p.evaluate(
        """()=>{ window.initial=[$('projectDetail').firstChild,$('weeks').firstChild,$('table').firstChild]; }"""
    )
    p.eval_on_selector("#table", "t=>t.scrollTop=120")
    p.evaluate("draw()")
    assert p.evaluate(
        "initial[2]===$('table').firstChild && $('table').scrollTop===120"
    )
    p.select_option("#fclass", "A")
    assert p.evaluate(
        "initial[0]===$('projectDetail').firstChild && initial[1]===$('weeks').firstChild"
    )
    assert p.evaluate(
        "view.every(x=>x.class==='A') && sum(view)===sum(all.filter(x=>x.class==='A'))"
    )
    p.select_option("#fclass", "")
    assert p.evaluate("sum(view)===D.totals.uncached && view.length===all.length")
    p.select_option("#fproject_alias", "P02")
    assert p.evaluate(
        "initial[0]!==$('projectDetail').firstChild && initial[1]!==$('weeks').firstChild"
    )


def test_repeat_range_and_partial_first_second(page, folder):
    data = sample()
    load(page, folder, data)
    page.click("#health")
    assert page.locator("#repeat").is_hidden()
    start, end = data["period"]
    data["period"] = [start + 1, end]
    out = folder / "personal.html"
    out.write_text(render(data), "utf8")
    page.goto(out.as_uri())
    page.click("#health")
    args = page.locator("#rangeArgs")
    assert args.is_visible()
    from ai_black_box.scanner import instant

    flag, left, stop, right, tz, zone = args.input_value().split()
    assert [flag, stop, tz] == ["--from", "--to", "--tz"]
    assert zone == data["timezone"]
    assert [instant(left), instant(right)] == data["period"]
    label = page.locator("button[data-day]").first.get_attribute("aria-label")
    assert "неполные сутки" in label


def test_peak_trace_and_dialog_header(page, folder):
    load(page, folder, sample())
    try:
        for category in ["", "A"]:
            page.select_option("#fclass", category)
            assert page.locator(".trace").is_visible()
            assert page.locator(".plot .peakBar").count() == 1
            assert page.eval_on_selector(".peakBar", "el => el.style.height") == "100%"
            assert 1 < page.locator(".plot i").count() <= 35
            page.click("#inspect")
            stream = page.evaluate("current.log_alias")
            assert stream in page.get_attribute(".trace", "aria-label")
            page.keyboard.press("Escape")
        for width in [360, 1366]:
            page.set_viewport_size(dict(width=width, height=768))
            page.click("#center")
            page.eval_on_selector("#panel", "el => el.scrollTop = el.scrollHeight")
            assert page.eval_on_selector(
                "#close",
                "el => el.getBoundingClientRect().top >= el.closest('dialog').getBoundingClientRect().top",
            )
            page.click("#close")
            assert page.evaluate("document.activeElement.id") == "center"
    finally:
        page.set_viewport_size(dict(width=1366, height=768))


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_adjacent_keyboard(page, folder, lang):
    out = folder / "demo.html"
    out.write_text(render(sample(), True, lang=lang), "utf8")
    page.goto(out.as_uri())
    key = page.keyboard.press
    for target in [".skip", "#language", "#health", "#inspect"]:
        key("Tab")
        assert page.locator(target + ":focus").count()
    key("Enter")
    assert page.locator("#close:focus").count()
    assert page.get_attribute("#panel", "aria-describedby") == "episodeStatus"
    assert page.evaluate("$('episodeStatus').textContent.includes(n(138000))")
    key("Tab")
    prev = page.locator("#prevCall")
    assert prev.evaluate("el=>el===document.activeElement")
    assert (
        "Previous call 14" if lang == "en" else "Предыдущий вызов 14"
    ) in prev.get_attribute("aria-label")
    key("Enter")
    assert page.evaluate("current.uncached") == 5973
    key("Tab")
    key("Space")
    assert page.evaluate("current.call_index") == 15
    key("Enter")
    assert page.evaluate("current.uncached") == 110892
    key("Tab")
    assert page.locator("#returnCall:focus").count()
    key("Enter")
    assert page.evaluate("current.uncached") == 138000
    assert page.locator("#close:focus").count()
    key("Escape")
    assert page.locator("#inspect:focus").count()
    key("Tab")
    key("Enter")
    assert page.locator("#action:focus").count()
    key("Escape")
    assert page.locator("#center:focus").count()


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_adjacent_touch_and_filters(new_page, folder, lang):
    out = folder / "demo.html"
    out.write_text(render(sample(), True, lang=lang), "utf8")
    touch = new_page(viewport={"width": 360, "height": 780}, has_touch=True)
    try:
        touch.goto(out.as_uri())
        touch.select_option("#fclass", "C")
        before = touch.evaluate("view.length")
        touch.tap("#inspect")
        for selector, value in [
            ("#nextCall", 110892),
            ("#returnCall", 138000),
            ("#prevCall", 5973),
        ]:
            assert touch.locator(selector).bounding_box()["height"] >= 44
            touch.tap(selector)
            assert touch.evaluate("current.uncached") == value
            assert touch.evaluate("$('panel').scrollWidth <= $('panel').clientWidth")
            if value != 138000:
                assert (
                    "Outside" if lang == "en" else "Вне фильтра"
                ) in touch.inner_text("#episodeStatus")
        touch.tap("#close")
        assert touch.input_value("#fclass") == "C"
        assert touch.evaluate("view.length") == before
        assert touch.locator("#inspect:focus").count()
    finally:
        touch.context.close()


def test_stream_boundaries(demo):
    for edge, button, opposite in [
        (1, "prevCall", "nextCall"),
        (-2, "nextCall", "prevCall"),
    ]:
        demo.evaluate("edge=>openRow(logs.L003.at(edge))", edge)
        demo.click("#" + button)
        assert demo.is_disabled("#" + button)
        assert demo.locator("#" + opposite + ":focus").count()
        assert demo.evaluate("current.log_alias") == "L003"
        demo.keyboard.press("Escape")


@pytest.mark.parametrize("lang", ["en", "ru"])
def test_mixed_coverage_message(page, folder, lang):
    data = sample()
    data.update(calls=[], warnings=["partial"], archive_only=False)
    data["coverage"]["mixed_without_detail"] = 1
    out = folder / "mixed.html"
    out.write_text(render(data, lang=lang), "utf8")
    page.goto(out.as_uri())
    assert "token_count" in page.inner_text("#lead")
    assert page.locator("#cards strong").first.inner_text() == "—"
    reason = (
        "only token_count controls" if lang == "en" else "только контрольные события"
    )
    assert reason in page.text_content("#coverage")


@pytest.mark.parametrize("lang", ["en", "ru"])
def test_partial_week_totals(page, folder, lang):
    data = sample()
    data.update(warnings=["partial"], archive_only=False)
    out = folder / "weeks.html"
    out.write_text(render(data, True, lang=lang), "utf8")
    page.goto(out.as_uri())
    page.select_option("#fproject_alias", "P01")
    warning = "Gaps may affect" if lang == "en" else "Пропуски могут влиять"
    assert warning in page.inner_text("#weekScope")
    for i, (lo, hi) in enumerate(
        zip(
            data["comparisons"]["bounds"][:-1],
            data["comparisons"]["bounds"][1:],
            strict=True,
        )
    ):
        rows = [
            x
            for x in data["calls"]
            if x["project_alias"] == "P01" and lo <= x["timestamp_ms"] < hi
        ]
        cells = page.locator("#weeks tbody tr").nth(i).locator("td").all_inner_texts()
        assert [int("".join(filter(str.isdigit, x))) for x in cells[-2:]] == [
            len(rows),
            sum(r["uncached"] for r in rows),
        ]
    page.click("#compareProjects")
    assert warning in page.inner_text("#windowDates")


def test_week_totals_match_separate_scans(page, folder):
    from test_projects import DAY, START, journal, ledger

    logs = folder / "logs"
    logs.mkdir()
    journal(folder, "root", folder, [(str(i), None, 100 + i) for i in range(15)])
    load(page, folder, ledger(folder).report())
    for i in range(2):
        lo = START + i * 7 * DAY
        totals = Ledger([logs], lo, lo + 7 * DAY, "UTC").report()["totals"]
        cells = page.locator("#weeks tbody tr").nth(i).locator("td").all_inner_texts()
        assert cells[-2:] == [str(totals["calls"]), str(totals["uncached"])]
    page.fill("#border", "2026-01-09")
    assert page.locator("#weeks tbody tr").count() == 0


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_restore_snapshot_filters(page, folder, lang):
    out = folder / "saved.html"
    out.write_text(render(sample(), True, lang=lang), "utf8")
    page.goto(out.as_uri())
    page.select_option("#fproject_alias", "P01")
    page.fill("#d0", "2026-01-04")
    before = page.evaluate("view.map(x=>x.timestamp_ms)")
    assert before
    page.click("#savedFilters summary")
    page.click("#saveFilters")
    assert page.evaluate("localStorage.length") == 1
    page.click("#reset")
    assert page.evaluate("view.length") > len(before)
    page.reload()
    assert page.evaluate("view.map(x=>x.timestamp_ms)") == before
    page.click("#savedFilters summary")
    page.click("#forgetFilters")
    page.reload()
    assert page.input_value("#fproject_alias") == ""
    assert not page.evaluate("localStorage.length")
    page.evaluate(
        "localStorage.setItem('abb.filters.v1.' + D.snapshot_id + '.' + language, 'invalid')"
    )
    page.reload()
    assert page.evaluate("view.length===all.length")


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_periods_match_scans_and_empty_baseline(page, folder, lang):
    from test_projects import DAY, START, journal, ledger

    logs = folder / "logs"
    logs.mkdir()
    journal(folder, "root", folder, [(str(i), None, 100 + i) for i in range(10)])
    out = folder / "periods.html"
    out.write_text(render(ledger(folder).report(), lang=lang), "utf8")
    page.set_viewport_size(dict(width=360, height=800))
    page.goto(out.as_uri())
    page.click("#periodCompare summary")
    page.fill("#aStart", "2026-01-02")
    page.fill("#aEnd", "2026-01-04")
    page.fill("#bStart", "2026-01-07")
    page.fill("#bEnd", "2026-01-10")
    for i, (lo, hi) in enumerate([(1, 4), (6, 10)]):
        totals = Ledger([logs], START + lo * DAY, START + hi * DAY, "UTC").report()[
            "totals"
        ]
        for j, k in enumerate(["calls", "uncached"]):
            cell = (
                page.locator("#periodResult tbody tr").nth(j).locator("td").nth(i + 1)
            )
            assert cell.inner_text() == str(totals[k])
    rows = page.locator("#periodResult tbody tr")
    assert rows.nth(2).locator("td").all_inner_texts()[1:] == ["3", "4"]
    averages = rows.nth(3).locator("td").all_inner_texts()[1:]
    assert averages == ["102", "107,5" if lang == "ru" else "107.5"]
    assert page.inner_text("#periodResult").count("%") == 2
    page.fill("#bEnd", "2026-01-11")
    assert rows.nth(3).locator("td").nth(2).inner_text() == "86"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.evaluate(
        "$('periodResult').scrollWidth <= $('periodResult').clientWidth"
    )
    page.fill("#aStart", "2026-01-11")
    assert not page.locator("#periodResult table").count()
    page.fill("#aEnd", "2026-01-12")
    assert "%" not in page.inner_text("#periodResult")
    assert (
        page.locator("#periodResult tbody tr").first.locator("td").nth(1).inner_text()
        == "0"
    )


def test_storage_blocked_and_incomplete_period(page, folder):
    page.add_init_script(
        "Object.defineProperty(window,'localStorage',{get(){throw new Error()}})"
    )
    data = sample()
    data.update(warnings=["partial"], archive_only=False)
    data["period"][0] += 1000
    load(page, folder, data)
    page.click("#savedFilters summary")
    page.click("#saveFilters")
    assert "недоступно" in page.inner_text("#saveStatus")
    page.click("#periodCompare summary")
    page.fill("#aStart", "2026-01-01")
    assert "Неполные сутки" in page.inner_text("#periodResult")
    assert (
        page.locator("#periodResult tbody tr").nth(3).locator("td").nth(1).inner_text()
        == "—"
    )
    assert "В снимке есть пропуски" in page.inner_text("#periodResult")
    page.select_option("#fproject_alias", "P01")
    assert page.evaluate("view.length>0")


def test_filter_storage_privacy_and_new_snapshot(page, folder):
    data = sample()
    out = folder / "private.html"

    def write():
        out.write_text(render(data, names={"P01": "PRIVATE_PROJECT"}), "utf8")

    write()
    page.goto(out.as_uri())
    page.select_option("#fproject_alias", "P01")
    page.click("#savedFilters summary")
    page.click("#saveFilters")
    stored = page.evaluate("Object.entries(localStorage)")
    assert len(stored) == 1
    assert "PRIVATE_PROJECT" not in str(stored) and "P01" not in str(stored)
    assert page.evaluate("JSON.parse(Object.values(localStorage)[0])") == [
        [1, 0, 0, 0, 0, 0],
        "",
        "",
    ]
    write()
    page.reload()
    assert page.input_value("#fproject_alias") == ""
    assert page.evaluate("Object.entries(localStorage)") == stored


def test_html_decoding_preserves_every_call(page, folder):
    from ai_black_box.actions import recommend

    data = sample()
    load(page, folder, data)
    decoded = page.evaluate("all.map(({action,day,role,...call})=>[call,action])")
    assert decoded == [[call, recommend(call)] for call in data["calls"]]


@pytest.mark.parametrize(
    ("lang", "width"), [("en", 360), ("ru", 1366), ("ru", 360), ("en", 1366)]
)
def test_large_report_navigation(page, folder, lang, width):
    page.set_viewport_size({"width": width, "height": 768})
    out = folder / "large.html"
    html = render(sample(), True, lang=lang)
    out.write_text(html.replace("all.length >= 50000", "all.length >= 1"), "utf8")
    page.goto(out.as_uri())
    assert page.evaluate("selections.size") == 1
    initial = page.evaluate("view.slice(0, 101).map(x => x.timestamp_ms)")
    page.select_option("#fclass", "A")
    page.click("#savedFilters summary")
    page.click("#saveFilters")
    active = "Saved filters active" if lang == "en" else "Набор активен"
    assert active in page.inner_text("#savedPreview")
    page.click("#reset")
    assert active not in page.inner_text("#savedPreview")
    assert "A" in page.inner_text("#savedPreview")
    page.select_option("#sort", "timestamp_ms")
    page.select_option("#sort", "uncached")
    page.click("#restoreFilters")
    page.click("#reset")
    assert page.evaluate("view.slice(0, 101).map(x => x.timestamp_ms)") == initial
    page.fill("#pageNumber", "999")
    page.press("#pageNumber", "Enter")
    assert page.evaluate("page") == 0
    page.fill("#pageNumber", "2")
    page.press("#pageNumber", "Enter")
    assert page.evaluate("document.activeElement.id") == "table"
    assert page.evaluate("renderedRows[0].timestamp_ms") == initial[100]
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.focus("#border")
    page.wait_for_selector("#weeks table")
    page.click("#forgetFilters")
    assert page.is_hidden("#savedPreview")


@pytest.mark.parametrize(
    ("lang", "width"), [("en", 360), ("ru", 1366), ("ru", 360), ("en", 1366)]
)
def test_calendar_and_scenarios(page, folder, lang, width):
    from ai_black_box.report import demo_calendar

    page.set_viewport_size({"width": width, "height": 800})
    out = folder / "calendar.html"
    out.write_text(
        render(sample(), True, experiments=demo_calendar(), lang=lang), "utf8"
    )
    page.goto(out.as_uri())
    page.click("#calendar summary")
    assert page.locator("#timeline li").count() == 5
    assert (
        "Interim check" if lang == "en" else "Промежуточный замер"
    ) in page.inner_text("#timeline")
    page.select_option("#calendarProject", "P03")
    text = page.inner_text("#timeline")
    assert ("Not comparable" if lang == "en" else "Несопоставимо") in text
    assert ("Model mix changed" if lang == "en" else "Изменился состав моделей") in text
    assert "-4" not in text
    page.click("#timeline .comparability summary")
    assert "75" in page.inner_text("#timeline")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.select_option("#calendarProject", "P01")
    assert page.locator("#timeline li").count() == 2
    page.select_option("#calendarState", "finished")
    assert page.locator("#timeline li").count() == 1
    assert "12" in page.inner_text("#timeline") and "-4" in page.inner_text("#timeline")
    assert page.locator("#timeline .personalWeeks strong").count() == 2
    assert (
        "Comparison checks passed" if lang == "en" else "Условия сравнения выполнены"
    ) in page.inner_text("#timeline .personalResult")
    page.select_option("#calendarProject", "P02")
    assert "-10" in page.inner_text("#timeline")
    assert (
        "Quality has not been assessed" if lang == "en" else "Качество не оценено"
    ) in page.inner_text("#timeline")
    assert (
        "does not establish savings" if lang == "en" else "не подтверждает экономию"
    ) in page.inner_text("#timeline .personalResult")
    page.select_option("#calendarState", "cancelled")
    assert page.locator("#timeline .experimentFields").count() == 0
    page.click("#scenario summary")
    page.fill("#periods", "2")
    page.fill("#reduction", "25")
    assert page.evaluate(
        'document.getElementById("scenarioResult").textContent.includes(n(16689760))'
    )
    page.fill("#reduction", "101")
    assert not page.locator("#scenarioResult strong").count()
    page.fill("#reduction", "0")
    page.select_option("#fclass", "A")
    assert page.evaluate("scenarioBase===sum(view) && scenarioBase!==D.totals.uncached")
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    if lang == "en":
        assert not any(
            "А" <= c <= "я"
            for c in page.inner_text("#calendar") + page.inner_text("#scenario")
        )
    page.evaluate("scenarioBase=Number.MAX_SAFE_INTEGER")
    page.fill("#periods", "365")
    assert page.evaluate(
        'document.getElementById("scenarioResult").textContent.includes(n(9007199254740991n*365n))'
    )


@pytest.mark.parametrize(
    ("lang", "width"), [("en", 360), ("ru", 1366), ("en", 1366), ("ru", 360)]
)
def test_daily_experiment_metrics(page, folder, lang, width):
    from ai_black_box.report import demo_calendar

    out = folder / "daily.html"
    page.set_viewport_size({"width": width, "height": 800})
    out.write_text(
        render(sample(), True, experiments=demo_calendar(), lang=lang), "utf8"
    )
    page.goto(out.as_uri())
    page.click("#calendar summary")
    page.select_option("#calendarProject", "P01")
    page.select_option("#calendarState", "finished")
    page.click(".trends summary")
    page.wait_for_selector(".dailyBars")
    assert page.locator(".dailyBars button").count() == 14
    assert page.locator(".dailyBars [data-missing=true]").count() == 1
    assert page.evaluate("""() => {
      const rows=document.querySelectorAll(".trends tbody tr");
      return rows[1].cells[1].textContent===n(192000)
        && rows[1].cells[2].textContent===n(128000)
        && rows[2].cells[1].textContent===n(100*621500/(621500+192000))
        && rows[4].cells[1].textContent==="18"
        && rows[12].cells[1].textContent===n(15375)
        && rows[16].cells[2].textContent===n(2917);
    }""")
    page.select_option(".trends select", "child_calls")
    page.locator(".dailyBars button").nth(11).press("Enter")
    assert ("No data" if lang == "en" else "Нет данных") in page.inner_text(
        ".dayReading"
    )
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    if lang == "en":
        assert not any("А" <= c <= "я" for c in page.inner_text(".trends"))
    page.select_option("#calendarState", "active")
    page.click(".trends summary")
    page.wait_for_selector(".dailyBars")
    page.locator(".dailyBars button").last.press("Enter")
    assert (
        "Not measured yet" if lang == "en" else "Ещё нет замера"
    ) in page.inner_text(".dayReading")


@pytest.mark.parametrize(("lang", "width"), [("en", 360), ("ru", 1280)])
def test_source_scenarios(page, folder, lang, width):
    page.set_viewport_size({"width": width, "height": 800})
    out = folder / "sources.html"
    out.write_text(render(sample(), True, lang=lang), "utf8")
    page.goto(out.as_uri())
    page.click("#scenario summary")
    page.fill("#reduction", "101")
    page.select_option("#scenarioMode", "sources")
    assert page.locator(".estimate").count() == 3
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    if lang == "en":
        assert not any("А" <= c <= "я" for c in page.inner_text("#scenario"))
    page.evaluate("scenarioBase=1000; scenarioCached=1000")
    page.fill("#periods", "2")
    # Base removes 14% of 2000, then caches 5% of 1720. Round savings only once.
    assert page.evaluate("""() => [...document.querySelectorAll(".estimate b")].every(
        (el,i)=>el.textContent.endsWith(n([187,366,704][i])+" U"))""")
    assert page.evaluate(
        """document.querySelectorAll(".estimate")[1].innerText.includes(pct(2086,3720))"""
    )
    page.fill("#repeatShare", "51")
    assert not page.locator(".estimate").count()
    assert "100%" in page.inner_text("#scenarioResult")
    page.fill("#repeatShare", "50")
    page.fill("#cacheGain", "100")
    assert page.evaluate(
        'document.querySelectorAll(".estimate b")[1].textContent.endsWith(n(2000)+" U")'
    )
    page.fill("#toolCut", "0.5")
    assert not page.locator(".estimate").count()
    page.fill("#toolCut", "0")
    page.select_option("#fclass", "A")
    assert page.evaluate(
        "scenarioCached===sum(view,'cached') && scenarioBase===sum(view)"
    )
    page.select_option("#scenarioMode", "simple")
    assert not page.locator("#scenarioResult strong").count()


def test_source_scenario_limits(page, folder):
    out = folder / "limits.html"
    out.write_text(render(sample(), True), "utf8")
    page.goto(out.as_uri())
    assert page.evaluate("""() => {
      const total=9007199254740991n*365n;
      const run=(u, rates, factor=2) => modelScenario(u,0n,[100,0,0],rates,factor);
      return run(total,[0,0,0,0]).saved===0n &&
        run(total,[75,0,0,100],4).saved===total &&
        run(total,[100,0,0,100]).cacheShare==="—" &&
        run(0n,[100,0,0,100]).saved===0n &&
        run(1000n,[1,0,0,0],1).saved===5n &&
        run(1000n,[50,0,0,50]).remaining===250n;
    }""")


@pytest.mark.parametrize(("lang", "width"), [("en", 360), ("ru", 1280)])
def test_priorities(page, folder, lang, width):
    out = folder / "ranking.html"
    page.set_viewport_size({"width": width, "height": 800})
    out.write_text(render(sample(), True, lang=lang), "utf8")
    page.goto(out.as_uri())
    page.click("#priorities > summary")
    cards = page.locator(".priorityCard")
    cards.first.wait_for()
    assert cards.count() > 0
    cards.first.locator("summary").click()
    assert cards.first.locator(".trialPlan b").count() == 2
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    if lang == "en":
        assert not any("А" <= c <= "я" for c in page.inner_text("#priorities"))
    cards.first.locator("button").first.click()
    assert page.locator("#panel .trialPlan").count() == 1
    page.keyboard.press("Escape")
    page.fill("#priorityRates input[name=handoff]", "101")
    assert cards.count() == 0
    page.fill("#priorityRates input[name=handoff]", "0")
    assert cards.count() > 0
    page.select_option("#fclass", "A")
    assert page.evaluate("""() => [...document.querySelectorAll(".priorityCard")].every(
      card=>card.innerText.includes(actionNames.handoff)||card.innerText.includes(actionNames["trim-output"])||card.innerText.includes(actionNames["issue-draft"]))""")
    assert page.evaluate("""() => {
      const row=(action,project_alias,uncached,i)=>({action,project_alias,uncached,task_alias:String(i)});
      const rows=[row("handoff","P00",50000,0),row("issue-draft","P01",90000,0),
        row("split-work","P02",100000,0), row("trim-output","P02",900,0),
        ...Array.from({length:20},(_,i)=>row("handoff","P01",50,i))];
      const rank=(rate,partial=false)=>rankSignals(rows,partial,{handoff:rate,"trim-output":10});
      const a=rank(10);
      return a.length===4 && a[2].action==="handoff" && a[2].confidence===3 &&
        a[2].saving===100n && a[3].confidence===1 && a[3].saving===90n &&
        a[2].calls===20 && a[2].examples.length===3 && a[2].u===1000 &&
        a.slice(0,2).every(g=>g.review && g.saving===null) &&
        a.map(g=>g.u).join()==="100000,90000,1000,900" &&
        [0,1,100].every(rate=>rank(rate).every((g,i)=>g.key===a[i].key)) &&
        rank(10,true).every(g=>g.confidence===1) &&
        rankSignals([],false,{}).length===0;
    }""")


@pytest.mark.parametrize(("lang", "width"), [("ru", 360), ("en", 1366)])
def test_jump_to_tools_and_back(page, folder, lang, width):
    out = folder / "jump.html"
    page.set_viewport_size({"width": width, "height": 800})
    out.write_text(render(sample(), True, lang=lang), "utf8")
    page.goto(out.as_uri())
    for section in ("scenario", "calendar", "priorities"):
        page.locator(f'#jump a[href="#{section}"]').press("Enter")
        page.wait_for_selector(f"#{section}[open] > summary")
        assert page.evaluate("document.activeElement.parentElement.id") == section
        if section == "priorities":
            page.wait_for_selector(".priorityCard")
            more = page.locator("#priorityList > button")
            assert more.is_visible()
            more.press("Enter")
            assert page.evaluate(
                "document.activeElement===document.querySelectorAll('.priorityCard strong')[10]"
            )
            page.keyboard.press("Tab")
            assert page.evaluate(
                "document.activeElement===document.querySelectorAll('.priorityCard')[10].querySelector('button')"
            )
        page.locator(f"#{section} .backToSections").press("Enter")
        assert page.evaluate("document.activeElement.id") == "jump"
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert page.evaluate("localStorage.length") == 0
