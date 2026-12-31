"""Delegation joins use public aliases only. No text comparison required."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from test_metrics import START
from test_regression import journal

from ai_black_box.analytics import Ledger
from ai_black_box.delegation import summarize
from ai_black_box.report import render, sample


def streams():
    tree = [
        dict(log_alias="L001", parent=None, group_alias="G01", orphan=False),
        dict(log_alias="L002", parent="L001", group_alias="G01", orphan=False),
    ]
    rows = [
        dict(
            group_alias="G01",
            log_alias=g["log_alias"],
            uncached=10,
            timestamp_ms=t + i * 1000,
            call_index=j + 1,
            project_alias="P01",
            task_alias="T1",
            gap_ms=2000 if j else None,
            new_turn=False if j else None,
            compacted=False,
        )
        for i, g in enumerate(tree)
        for j, t in enumerate((0, 2000))
    ]
    return tree, rows


def test_interval_intersection():
    tree, rows = streams()
    d = summarize(tree, rows)
    assert d["shared_tasks"] == 1 and len(d["episodes"]) == 1
    assert d["episodes"][0]["overlap_ms"] == 1000
    assert len(d["episodes"][0]["evidence"]) == 2
    assert not summarize(tree, rows, {3})["episodes"]
    rows[2]["timestamp_ms"] = 2000
    rows[3]["timestamp_ms"] = 4000
    assert not summarize(tree, rows)["episodes"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("new_turn", True),
        ("new_turn", None),
        ("compacted", True),
        ("gap_ms", None),
        ("call_index", 3),
        ("project_alias", "P02"),
        ("task_alias", None),
        ("task_alias", "T9"),
    ],
)
def test_no_stitching(field, value):
    tree, rows = streams()
    rows[-1][field] = value
    assert not summarize(tree, rows)["episodes"]


def test_gap_boundary_and_invalid_links():
    tree, rows = streams()
    for duration, expected in [(300000, 1), (300001, 0)]:
        rows[3].update(timestamp_ms=1000 + duration, gap_ms=duration)
        assert len(summarize(tree, rows)["episodes"]) == expected
    for issue in ("missing", "cycle", "conflict"):
        tree[0]["link_issue"] = issue
        assert summarize(tree, rows)["coverage"] == dict(unreliable=4)


def test_branch_and_broken_roots():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, parent in (
            ("root", None),
            ("left", "root"),
            ("right", "root"),
            ("leaf", "left"),
            ("orphan", "absent"),
            ("a", "b"),
            ("b", "a"),
        ):
            journal(root, name, parent)
        d = Ledger([root], START, START + 10000, "UTC").report()
        assert sum(x["own"] for x in d["groups"]) == d["totals"]["uncached"] == 1400
        assert (
            sum(x["own"] + x["children"] for x in d["groups"] if not x["parent"])
            == 1400
        )
        assert max(x["children"] for x in d["groups"]) == 600
        assert {x["link_issue"] for x in d["groups"]} == {"missing", "cycle", None}
        assert d["delegation"]["coverage"]["unreliable"] == 3
        assert "absent" not in json.dumps(d["delegation"])


@pytest.mark.parametrize("lang,width", [("en", 360), ("ru", 1366)])
def test_episode_navigation(page, lang, width):
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / "report.html"
        report = sample(episodes=True)
        target.write_text(render(report, True, lang=lang), encoding="utf8")
        page.set_viewport_size(dict(width=width, height=820))
        page.goto(target.as_uri())
        page.locator('#jump a[href="#delegation"]').press("Enter")
        buttons = page.locator(".delegationSide button")
        buttons.first.wait_for()
        assert buttons.count() == 4
        page.locator("#delegationBody details summary").first.press("Enter")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if lang == "en":
            assert not any("А" <= c <= "я" for c in page.inner_text("#delegation"))
        seen = {}
        for e in report["delegation"]["episodes"]:
            key = e["project"] + " · " + e["task"]
            page.select_option("#delegationTask", value=key)
            page.select_option("#delegationPair", index=seen.get(key, 0))
            seen[key] = seen.get(key, 0) + 1
            assert page.locator("#delegationFragment").input_value() == "original"
            for i, side in enumerate(e["evidence"]):
                for j, k in enumerate(("first", "last")):
                    button = buttons.nth(2 * i + j)
                    button.press("Enter")
                    assert page.evaluate("[current.log_alias,current.call_index]") == [
                        side["stream"],
                        side[k],
                    ]
                    page.keyboard.press("Escape")
                    assert button.evaluate("b=>b===document.activeElement")
        page.goto("about:blank")


def test_conflicting_spawn_metadata():
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        journal(root, "main")
        file = journal(root, "child", "main")
        lines = file.read_text("utf8").splitlines()
        meta = json.loads(lines[0])
        meta["payload"]["source"] = dict(
            subagent=dict(thread_spawn=dict(parent_thread_id="other"))
        )
        lines[0] = json.dumps(meta)
        file.write_text("\n".join(lines) + "\n", "utf8")
        report = Ledger([root], START, START + 10000, "UTC").report()
        assert report["coverage"]["conflicts"] == 1
        assert report["delegation"]["coverage"] == {"unreliable": 2}
        assert report["totals"]["uncached"] == 400


def test_all_branches_once_per_task():
    tree, rows = streams()
    tree.append(dict(tree[1], log_alias="L003"))
    rows.extend([dict(r, log_alias="L003") for r in rows[-2:]])
    ordered = []
    for i in range(0, 6, 2):
        ordered.extend(rows[i : i + 2])
        ordered.append(
            dict(
                rows[i + 1],
                call_index=3,
                timestamp_ms=rows[i + 1]["timestamp_ms"] + 2000,
            )
        )
    d = summarize(tree, ordered)
    assert d["overlapping_tasks"] == 1
    assert sorted(e["relation"] for e in d["episodes"]) == [
        "direct",
        "direct",
        "siblings",
    ]
    assert (
        len(
            {frozenset(side["stream"] for side in e["evidence"]) for e in d["episodes"]}
        )
        == 3
    )


def test_merge_touching_fragments_and_preserve_breaks():
    tree, rows = streams()
    left = [
        dict(
            rows[1], timestamp_ms=ts, call_index=i + 1, gap_ms=ts - prev if i else None
        )
        for i, (prev, ts) in enumerate([(0, 0), (0, 9000), (9000, 12000)])
    ]
    right = [
        dict(rows[3], timestamp_ms=ts, call_index=i + 1, gap_ms=gap)
        for i, (ts, gap) in enumerate(
            [
                (1000, None),
                (2000, 1000),
                (3000, 1000),
                (5000, None),
                (10000, 5000),
                (11000, 1000),
            ]
        )
    ]
    d = summarize(tree, left + right)
    e = d["episodes"][0]
    assert e["overlap_ms"] == 1000 and e["total_ms"] == 8000
    assert e["longest_index"] == 1 and e["fragments"] == 5
    # L001 #2 closes both disjoint intersections; charge it only once.
    assert (e["calls"], e["uncached"]) == (6, 60)
    assert d["snapshot"]["all"]["uncached"] == 60
    assert d["snapshot"]["all"]["intervals"] == 2
    assert [(r["start_ms"], r["end_ms"], r["fragments"]) for r in e["runs"]] == [
        (1000, 3000, 2),
        (5000, 11000, 3),
    ]
    assert [(s["first"], s["last"]) for s in e["runs"][1]["evidence"]] == [
        (1, 3),
        (4, 6),
    ]
    assert d["tasks"][0]["runs"] == 2 and d["tasks"][0]["pairs"] == 1
    assert e["evidence"][0]["last"] == 2


def test_run_picker(page):
    with TemporaryDirectory() as tmp:
        file = Path(tmp) / "report.html"
        report = sample()
        ep = report["delegation"]["episodes"][0]
        assert ep["fragments"] == 3
        file.write_text(render(report, True), encoding="utf8")
        page.goto(file.as_uri())
        page.click("#delegation > summary")
        page.click(".delegationSummary summary")
        page.locator(".delegationSummary button").first.click()
        assert page.evaluate("document.activeElement.id") == "delegationTask"
        page.get_by_role("button", name="К самому длинному участку").click()
        assert page.locator("#delegationFragment").input_value() == "run"
        assert page.locator("#delegationFragment option").count() == 4
        for mode, expected in [
            ("run", [4, 6, 4, 6]),
            ("original", [4, 5, 4, 5]),
            ("1", [5, 6, 4, 5]),
            ("2", [5, 6, 5, 6]),
        ]:
            page.select_option("#delegationFragment", value=mode)
            buttons = page.locator(".delegationSide button")
            for j, idx in enumerate(expected):
                assert f"#{idx} ·" in buttons.nth(j).inner_text()
        buttons.last.press("Enter")
        assert page.evaluate("current.call_index") == 6
        page.keyboard.press("Escape")
        assert buttons.last.evaluate("el=>el===document.activeElement")
        page.goto("about:blank")


def test_three_streams_one_interval():
    tree, rows = streams()
    tree.append(dict(tree[1], log_alias="L003"))
    rows.extend(dict(r, log_alias="L003") for r in rows[:2])
    for i, row in enumerate(rows):
        row.update(timestamp_ms=i % 2 * 2000, uncached=i + 1)
    d = summarize(tree, rows)
    assert d["version"] == 3
    summary = d["snapshot"]
    assert d["dialogs"]["G01"] == d["tasks"][0]["comparison"] == summary
    assert summary["scope_uncached"] == 21
    assert summary["all"] == dict(
        pairs=3, intervals=1, union_ms=2000, peak_streams=3, calls=3, uncached=12
    )
    assert summary["direct"]["uncached"] == 12
    assert summary["direct"]["peak_streams"] == 3
    assert summary["siblings"]["uncached"] == 10
    assert summary["branches"]["peak_streams"] == 0
    assert sum(e["uncached"] for e in d["episodes"]) == 24
    tree[2]["parent"] = "L002"
    nested = summarize(tree, rows)["snapshot"]
    assert nested["all"] == summary["all"]
    assert nested["branches"]["uncached"] == 8
    assert nested["siblings"]["pairs"] == 0


def test_parallel_dialogs_and_touching_boundaries():
    tree, rows = streams()
    more = [
        dict(
            g,
            log_alias="L00" + str(i + 3),
            group_alias="G02",
            parent=None if not i else "L003",
        )
        for i, g in enumerate(tree)
    ]
    second = [
        dict(row, group_alias="G02", log_alias=more[i // 2]["log_alias"])
        for i, row in enumerate(rows)
    ]
    for offset, expected, peak, blocks in [
        (0, 1000, 4, 1),
        (1000, 2000, 2, 1),
        (1001, 2000, 2, 2),
    ]:
        d = summarize(
            tree + more,
            rows + [dict(r, timestamp_ms=r["timestamp_ms"] + offset) for r in second],
        )
        assert d["snapshot"]["all"] == dict(
            pairs=2,
            intervals=blocks,
            union_ms=expected,
            peak_streams=peak,
            calls=4,
            uncached=40,
        )
        assert d["snapshot"]["scope_uncached"] == 80
        assert all(t["comparison"]["all"]["union_ms"] == 1000 for t in d["tasks"])


@pytest.mark.parametrize("lang,width", [("en", 360), ("ru", 1366)])
def test_branch_scope_switch(page, lang, width):
    with TemporaryDirectory() as tmp:
        file = Path(tmp) / "branches.html"
        data = sample(episodes=True)
        file.write_text(render(data, True, lang=lang), encoding="utf8")
        page.set_viewport_size(dict(width=width, height=830))
        page.goto(file.as_uri())
        page.click("#delegation > summary")
        page.wait_for_selector("#branchScope")
        assert page.locator(".branchRow").count() == 4
        assert "00:01:55" in page.locator(".branchRow").first.inner_text()
        for scope in ("task", "dialog", "snapshot"):
            page.select_option("#branchScope", value=scope)
            assert page.evaluate("""()=>{
              const d=D.delegation,id=$('delegationDialog').value;
              const task=d.tasks.find(t=>t.dialog===id && t.project+' · '+t.task===$('delegationTask').value);
              const expected=({task:task.comparison,dialog:d.dialogs[id],snapshot:d.snapshot})[$('branchScope').value];
              return [...document.querySelectorAll('.branchRow')].every(row=>{
                const m=expected[row.dataset.relation];
                const values=[m.pairs,m.intervals,m.union_ms/1000,m.peak_streams,m.calls,m.uncached];
                return [...row.querySelectorAll('span')].every((v,i)=>v.textContent.startsWith(n(values[i])));
              });
            }""")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if lang == "en":
            assert not any(
                "А" <= c <= "я" for c in page.inner_text(".branchComparison")
            )
        page.goto("about:blank")


@pytest.mark.parametrize("lang,width", [("en", 360), ("ru", 1280)])
def test_queue_review(page, lang, width):
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / "queue.html"
        report = sample(similarity=True)
        target.write_text(render(report, True, lang=lang), encoding="utf8")
        page.set_viewport_size(dict(width=width, height=890))
        page.goto(target.as_uri())
        page.click("#delegation > summary")
        page.click("#reviewQueue > summary")
        page.wait_for_selector(".queueCard")
        assert page.locator(".queueCard").count() == 6
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if lang == "en":
            assert not any("А" <= c <= "я" for c in page.inner_text("#reviewQueue"))
        page.select_option("#queueSort", "matches")
        assert ("Match" if lang == "en" else "Совпадение") in page.locator(
            ".queueMetrics strong"
        ).first.inner_text()
        page.select_option("#queueSignal", "match")
        assert page.locator(".queueCard").count() == 3
        page.select_option("#queueSignal", "missing")
        assert page.locator(".queueCard").count() == 6
        page.select_option("#queueSignal", "")
        page.fill("#queuePage", "2")
        page.locator("#queuePage").press("Tab")
        assert page.locator("#queueNext").is_disabled()
        page.select_option("#queueSort", "u")
        page.select_option("#queueRelation", "direct")
        page.click("#queueNext")
        before = page.inner_text("#reviewQueue")
        assert "7–7 / 7" in before
        for button in page.locator(".queueSide button").all():
            button.press("Enter")
            page.keyboard.press("Escape")
            assert button.evaluate("el=>el===document.activeElement")
            assert page.inner_text("#reviewQueue") == before
        page.select_option("#queueRelation", "siblings")
        assert page.locator(".queueCard").count() == 5
        page.select_option("#queueTask", index=1)
        page.select_option("#frole", index=1)
        assert page.locator(".queueCard").count() == 0
        page.select_option("#frole", index=0)
        assert page.locator(".queueCard").count() == 5
        page.goto("about:blank")


def test_queue_boundary_filter(page):
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / "queue.html"
        report = sample(similarity=True)
        # Filter out just the middle call in one stream. Neither adjacent
        # interval survives, and the outer calls cannot create a new one.
        stream = report["delegation"]["episodes"][0]["evidence"][0]["stream"]
        for row in report["calls"]:
            row["model"] = (
                "hide"
                if row["log_alias"] == stream and row["call_index"] == 2
                else "keep"
            )
        target.write_text(render(report, True), encoding="utf8")
        page.goto(target.as_uri())
        page.click("#delegation > summary")
        page.click("#reviewQueue > summary")
        page.wait_for_selector(".queueCard")
        page.select_option("#queueRelation", "siblings")
        assert page.locator(".queueCard").count() == 5
        page.select_option("#fmodel", "keep")
        assert page.locator(".queueCard").count() == 2
        assert not page.locator(
            f'.queueSide button[aria-label^="{stream}"][aria-label$="#2"]'
        ).count()
        page.goto("about:blank")


def test_queue_breaks():
    tree, rows = streams()
    d = summarize(tree, rows, {3})
    assert d["coverage"]["breaks"] == 1 and not d["episodes"]


def test_cached_queue_preserves_order_and_review(page):
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / "cached.html"
        html = render(sample(similarity=True), True, lang="en")
        target.write_text(
            html.replace("all.length >= 50000", "all.length >= 1"), "utf8"
        )
        page.goto(target.as_uri())
        page.click("#delegation > summary")
        page.click("#reviewQueue > summary")
        page.wait_for_selector(".queueVerdict")
        page.locator(".queueVerdict").first.select_option("waiting")
        initial = page.inner_text("#reviewQueue")
        for order in ("u", "matches", "duration"):
            page.select_option("#queueSort", order)
        assert page.inner_text("#reviewQueue") == initial
        page.select_option("#frole", index=1)
        assert not page.locator(".queueCard").count()
        page.select_option("#frole", index=0)
        assert page.locator(".queueVerdict").first.input_value() == "waiting"
        assert page.inner_text("#reviewQueue") == initial
        assert page.evaluate("""() => {
          const snapshot=()=>JSON.stringify([view.map(x=>x[queueIndex]),peaks.map(x=>x[queueIndex]),
             $("cards").textContent,$("reviewQueue").innerText,
             $("tree").textContent,$("pauses").textContent]);
          for (const option of $("sort").options) {
            $("sort").value=option.value;
            $("fclass").value="";
            draw();
            $("fclass").value="A";
            draw();
            if (!selectionMasks.has(view)) return false;
            const fast=snapshot();
            selections.clear();
            draw();
            if (snapshot()!==fast) return false;
          }
          return true;
        }""")
        page.goto("about:blank")
