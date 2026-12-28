import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box import actions
from ai_black_box.analytics import Ledger
from ai_black_box.cli import main
from ai_black_box.experiments import measure
from ai_black_box.projects import local_config, local_names, results
from ai_black_box.report import render

START = 1767225600000
DAY = 86400000


@pytest.fixture
def workspace():
    with TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()
        for name in ("PRIVATE_Alpha", "PRIVATE_research", "logs"):
            (base / name).mkdir()
        a = base / "PRIVATE_Alpha"
        (a / ".git").mkdir()
        (a / "nested").mkdir()
        yield base, a, base / "PRIVATE_research"


def journal(base, node, initial, steps, parent=None):
    events = []

    def emit(ms, kind, **kw):
        events.append(
            dict(
                timestamp=datetime.fromtimestamp(ms / 1000, UTC).isoformat(),
                type=kind,
                payload=kw,
            )
        )

    emit(
        START,
        "session_meta",
        id=node,
        cwd=str(initial) if initial else None,
        parent_thread_id=parent,
    )
    for pos, (turn, cwd, amount) in enumerate(steps):
        ts = START + pos * DAY
        emit(ts, "event_msg", type="task_started", turn_id=turn)
        if cwd:
            emit(ts, "turn_context", turn_id=turn, cwd=str(cwd))
        emit(
            ts + 1000,
            "token_usage_record",
            thread_id=node,
            turn_id=turn,
            root_turn_id=turn,
            response_id=f"{node}-{pos}",
            usage=dict(input_tokens=amount, cached_input_tokens=0, output_tokens=10),
        )
        emit(ts + 2000, "event_msg", type="task_complete", turn_id=turn)
    (base / "logs" / (node + ".jsonl")).write_text(
        "".join(json.dumps(e) + "\n" for e in events), "utf8"
    )


def ledger(base):
    return Ledger([base / "logs"], START, START + 14 * DAY, "UTC")


def test_moving_session_and_shared_root(workspace):
    base, a, b = workspace
    journal(base, "main", a, [("x", a, 500), ("y", b, 110000), ("z", None, 150000)])
    journal(base, "second", a / "nested", [("w", None, 50)])
    journal(base, "sub", None, [("y", None, 40)], "main")
    book = ledger(base)
    report = book.report()
    assert report["coverage"]["mixed_threads"] == 1
    assert report["coverage"]["cwd_overrides"] == 1
    assert len(report["projects"]) == 2
    assert (
        sum(p["uncached"] for p in report["projects"])
        == report["totals"]["uncached"]
        == 260590
    )
    assert len(report["projects"][0]["groups"]) == 2
    assert report["projects"][1]["sources"] == {"turn": 1, "parent": 1}
    assert "PRIVATE_" not in json.dumps(report) and "PRIVATE_" not in render(report)
    assert book.report(book.scope(b))["totals"]["uncached"] == 110040
    only = book.report(book.scope(a))
    assert only["totals"]["uncached"] == 150550
    assert all(x["gap_ms"] is None for x in only["calls"])
    assert measure(book, b, START, START + 14 * DAY)["median_u"] == 110040


def test_stale_header_and_no_project(workspace):
    base, a, b = workspace
    journal(base, "m", a, [("a", b, 100), ("b", b, 200)])
    journal(base, "n", None, [("n", "relative", 300)])
    book = ledger(base)
    assert not book.scope(a)
    data = book.report()
    assert book.project_aliases[b] == "P01"
    assert data["projects"][0]["profile"] == "research"
    assert data["projects"][1]["alias"] == "P00"
    assert data["projects"][1]["action"] is None
    assert data["coverage"]["project_unknown"] == 1


def test_private_labels_and_filter(new_page, workspace):
    base, a, b = workspace
    journal(base, "main", a, [("x", a, 100), ("y", b, 200)])
    cfg = base / "labels.json"
    name = "PRIVATE_<img onerror=alert(1)>"
    cfg.write_text(json.dumps({str(a): dict(name=name, profile="analytics")}))
    out = base / "local.html"
    metrics = base / "metrics.json"
    args = [
        "scan",
        "--input",
        str(base / "logs"),
        "--out",
        str(out),
        "--json",
        str(metrics),
        "--from",
        "2026-01-01T00:00:00Z",
        "--to",
        "2026-01-15T00:00:00Z",
        "--project-config",
        str(cfg),
    ]
    assert main(args) == 0
    assert "PRIVATE_" not in out.read_text("utf8")
    assert main([*args, "--local-names", "--force"]) == 0
    assert "PRIVATE_" not in metrics.read_text("utf8")
    assert str(base) not in out.read_text("utf8")

    page = new_page(viewport={"width": 360, "height": 760})
    page.goto(out.as_uri())
    page.click('[data-project="P02"]')
    assert name in page.inner_text("#projectDetail")
    assert page.locator("img").count() == 0
    assert page.evaluate("view.length") == 1
    assert page.evaluate("document.documentElement.scrollWidth<=360")
    with page.expect_download() as event:
        page.click("#csv")
    assert "PRIVATE_" not in event.value.path().read_text("utf8")
    page.click("#compareProjects")
    assert page.locator("#projectWeeks tbody tr").count() == 2
    page.keyboard.press("Escape")
    page.click("#reset")
    assert page.evaluate("view.length") == 2

    cfg.write_text(json.dumps({str(a): dict(profile="bad")}))
    with pytest.raises(ValueError):
        local_config(cfg)


def test_experiments_opt_in(workspace, monkeypatch):
    base, a, b = workspace
    journal(base, "root", a, [("1", None, 100)])
    book = ledger(base)
    book.report()
    assert local_names(book, {}) == {"P01": a.name}
    monkeypatch.setattr(actions, "user_data_path", lambda *args, **kw: base / "data")
    folder = actions.storage(a)
    paths = [base / "logs"]
    e = dict(
        id="E1234567890abcdef",
        project=folder.name,
        action="trim-output",
        quality="same",
        delta=-10,
        status="finished",
        outcome="decreased",
        start=START,
        scope_version=2,
        rules=1,
        source=actions.source_key(paths),
    )
    actions.write(folder, e)
    assert results(book, [b]) == {}
    check = results(book, paths)
    assert check["P01"]["delta"] == -10
    assert e["id"] not in json.dumps(check)
    e["status"] = "cancelled"
    actions.write(folder, e)
    assert results(book, paths) == {}


def test_weekly_summary(workspace):
    base, a, b = workspace
    journal(base, "root", a, [(str(i), None, 100 if i < 7 else 40) for i in range(14)])
    journal(base, "other", a, [(str(i), None, 100 if i < 7 else 40) for i in range(14)])
    report = ledger(base).report()
    assert report["projects"][0]["weeks"] == [
        dict(n=14, median=100),
        dict(n=14, median=40),
    ]
    assert report["totals"]["root_turns"] == 28


def test_history_scope_and_status(workspace, monkeypatch):
    base, a, b = workspace
    journal(base, "root", a, [("1", None, 100)])
    book = ledger(base)
    book.report()
    monkeypatch.setattr(actions, "user_data_path", lambda *args, **kw: base / "data")
    paths = [base / "logs"]
    folder = actions.storage(a)
    entry = dict(
        id="E1111111111111111",
        project=folder.name,
        action="trim-output",
        start=START,
        status="active",
        source=actions.source_key(paths),
        scope_version=2,
        rules=1,
    )
    actions.write(folder, entry)
    history = results(book, paths, include_status=True)
    assert history["active"]["P01"]["due"] == START + actions.WEEK
    assert entry["id"] not in json.dumps(history)
    entry.update(rules=0)
    actions.write(folder, entry)
    assert results(book, paths, include_status=True)["incompatible"] == ["P01"]
    assert results(book, [b], include_status=True) == dict(
        active={}, finished={}, incompatible=[]
    )
    entry.update(project=actions.storage(b).name)
    actions.write(folder, entry)
    assert not results(book, paths, include_status=True)["incompatible"]


def test_calendar_scope_and_history(workspace, monkeypatch):
    base, a, b = workspace
    journal(base, "root", a, [("1", None, 100)])
    book = ledger(base)
    book.report()
    paths = [base / "logs"]
    monkeypatch.setattr(
        actions, "user_data_path", lambda *args, **kwargs: base / "data"
    )
    folder = actions.storage(a)
    metrics = dict(
        tasks=12,
        eligible=30,
        large=12,
        partial=False,
        coverage=1,
        models={"PRIVATE_MODEL": 4},
    )
    entry = dict(
        project=folder.name,
        action="trim-output",
        source=actions.source_key(paths),
        scope_version=2,
        rules=1,
        quality="same",
        outcome="decreased",
        delta=-9876,
        before=metrics,
        after=dict(metrics, large=6),
        manual="PRIVATE_TEXT",
    )
    monkeypatch.setattr(actions.time, "time", lambda: (START + 30 * DAY) / 1000)
    for i, state in enumerate(["finished", "finished", "cancelled", "active"]):
        actions.write(
            folder,
            dict(
                entry,
                id=f"E{i:016x}",
                status=state,
                start=START + i * DAY,
                cancelled=START + 5 * DAY,
            ),
        )
    history = results(book, paths, include_status=True)
    assert results(book, [b], include_status=True) == dict(
        active={}, finished={}, incompatible=[]
    )
    rows = history["timeline"]
    assert [row["state"] for row in rows] == [
        "active",
        "cancelled",
        "finished",
        "finished",
    ]
    assert all("delta" not in row and "baseline" not in row for row in rows[:2])
    assert rows[1]["cancelled"] == START + 5 * DAY
    assert (
        rows[2]["baseline"] == 40
        and rows[2]["observed"] == 20
        and rows[2]["delta"] == -20
    )
    assert history["finished"]["P01"] == rows[2]
    encoded = json.dumps(history)
    for private in (
        "PRIVATE_",
        folder.name,
        entry["source"],
        "E0000000000000001",
        "-9876",
    ):
        assert private not in encoded


def test_calendar_measurement_guards():
    from ai_black_box.projects import _calendar_entry

    before = dict(tasks=10, median_u=100, partial=False, coverage=1)
    after = dict(before, median_u=80)
    record = dict(
        start=START,
        action="handoff",
        status="finished",
        before=before,
        after=after,
        quality="same",
        outcome="decreased",
    )
    now = START + actions.WEEK
    assert _calendar_entry(record, "P01", now - 1)["delta"] is None
    assert _calendar_entry(record, "P01", now)["delta"] == -20
    assert _calendar_entry(dict(record, checked=now - 1), "P01", now)["delta"] is None
    for patch in [
        dict(tasks=9),
        dict(partial=True),
        dict(coverage=0.89),
        dict(median_u=float("nan")),
        dict(median_u="PRIVATE"),
        dict(coverage=None),
    ]:
        row = _calendar_entry(dict(record, after={**after, **patch}), "P01", now)
        assert row["status"] == "insufficient" and row["delta"] is None
        assert "baseline" not in row
    warning = _calendar_entry(dict(record, quality="worse"), "P01", now)
    assert warning["status"] == "quality_warning" and warning["delta"] is None
    points = dict(
        record,
        action="checkpoints",
        before=dict(before, compactions=1),
        after=dict(after, compactions=3),
    )
    assert _calendar_entry(points, "P01", now)["delta"] == 20


def test_profiles_are_local_and_scan_aliases_cannot_hide_model_change(workspace):
    from ai_black_box.experiments import compare

    base, a, _ = workspace
    journal(base, "one", a, [(str(i), None, 100) for i in range(10)])
    book = ledger(base)

    def collect(name):
        for row in book.rows["one"]:
            row["model"] = name
        profile = {}
        result = measure(
            book,
            a,
            START,
            START + 14 * DAY,
            profile=profile,
            experiment_id="experiment",
        )
        return result, profile

    before, left = collect("PRIVATE_A")
    after, right = collect("PRIVATE_B")
    assert before["models"] == after["models"]
    check = compare(
        "handoff", before, after, actions.WEEK, "same", profiles=(left, right)
    )
    assert check["reasons"] == ["model_mix"] and check["models_pp"] == 100
    assert check["status"] == "incomparable" and check["delta"] is None
    assert "PRIVATE_" not in json.dumps([left, right, check])
    assert next(iter(left["models"])) not in json.dumps(check)


def test_profile_boundaries_and_progress():
    from ai_black_box.experiments import compare
    from ai_black_box.projects import _calendar_entry

    profile = dict(version=1, models={"a": 100}, sizes=[12, 0, 0, 0])
    sample = dict(tasks=12, median_u=100, coverage=1, partial=False)

    def check(other, elapsed=actions.WEEK, **kw):
        return compare(
            "handoff",
            sample,
            dict(sample, **kw),
            elapsed,
            "same",
            profiles=(profile, other),
        )

    assert (
        check(dict(profile, models={"a": 75, "b": 25}, sizes=[9, 3, 0, 0]))["status"]
        == "unchanged"
    )
    assert check(dict(profile, models={"a": 74, "b": 26}))["reasons"] == ["model_mix"]
    assert check(dict(profile, sizes=[8, 4, 0, 0]))["reasons"] == ["task_mix"]
    assert check(dict(profile, models={"a": 89, "unknown": 11}))["reasons"] == [
        "unknown_models"
    ]
    assert check(dict(profile, sizes=[24, 0, 0, 0]), tasks=24)["status"] == "unchanged"
    assert check(dict(profile, sizes=[25, 0, 0, 0]), tasks=25)["reasons"] == [
        "intensity"
    ]
    assert check(None)["reasons"] == ["profile_missing"]
    assert check(profile, partial=True)["delta"] is None
    early = check(profile, actions.WEEK - 1)
    assert (
        early["status"] == "observing"
        and early["remaining_ms"] == 1
        and early["delta"] is None
    )
    item = dict(
        action="handoff",
        status="active",
        start=START,
        checked=START + DAY,
        after=dict(sample, private="SECRET"),
        observed_profile=profile,
    )
    row = _calendar_entry(item, "P01", START + 2 * DAY)
    assert row["progress"]["tasks"] == 12 and "delta" not in row
    assert "SECRET" not in json.dumps(row) and "models" not in json.dumps(row)


def test_calendar_from_two_measured_weeks(workspace):
    from statistics import quantiles

    from ai_black_box.projects import _calendar_entry

    base, a, _ = workspace
    journal(base, "root", a, [(str(i), None, 100 + i) for i in range(14)])
    journal(base, "child", None, [(str(i), None, 3 * i + 1) for i in range(14)], "root")
    book = ledger(base)
    mid, end = START + 7 * DAY, START + 14 * DAY
    item = dict(
        action="logs",
        start=mid,
        status="finished",
        before=measure(book, a, START, mid),
        after=measure(book, a, mid, end),
    )
    row = _calendar_entry(item, "P01", end)
    for offset, sample in zip((0, 7), row["series"], strict=True):
        days = range(offset, offset + 7)
        assert sample["tasks"] == 7
        assert [day["u"] for day in sample["days"]] == [101 + 4 * i for i in days]
        assert [day["child_u"] for day in sample["days"]] == [3 * i + 1 for i in days]
        for metric, values in (
            ("task_u", [101 + 4 * i for i in days]),
            ("call_u", [v for i in days for v in (100 + i, 3 * i + 1)]),
        ):
            q = quantiles(values, n=100, method="inclusive")
            assert sample[metric] == pytest.approx([q[i - 1] for i in (50, 75, 90, 95)])
