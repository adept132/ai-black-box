import json
import runpy
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box.cli import main
from ai_black_box.episodes import RULES, analyze
from ai_black_box.report import render, sample

tools = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "tools/evaluate_episodes.py")
)
fixture = tools["fixture"]


def test_labels_and_metrics():
    evaluation = tools["evaluate"]()
    assert set(evaluation["metrics"]) == set(RULES)
    assert len({row["case"] for row in evaluation["cases"]}) == 18
    errors = {
        row["case"] for row in evaluation["cases"] if row["actual"] != row["expected"]
    }
    assert errors == {
        "sparse_reasoning",
        "scheduled_polling",
        "changing_banner",
        "useful_pages",
        "same_work_new_header",
        "independent_shards",
    }
    for metrics in evaluation["metrics"].values():
        assert [metrics[k] for k in ("tp", "fp", "tn", "fn")] == [2, 1, 2, 1]
        assert metrics["false_positive_rate"] == metrics["false_negative_rate"] == 1 / 3


@pytest.mark.parametrize(
    "change",
    [
        {"compacted": True},
        {"new_turn": True},
        {"new_turn": None},
        {"task_alias": None},
        {"task_alias": "T2"},
        {"gap_ms": None},
        {"project_alias": "P00"},
        {"has_image": True},
        {"timestamp_ms": -1},
        {"call_index": 6},
        {"group_alias": "G02"},
        {"project_alias": "P02"},
    ],
)
def test_no_cycle_across_break(change):
    data = fixture("tool_cycle", [0, 9000, 9000, 9000])
    data["calls"][2].update(change)
    assert not analyze(data)["episodes"]


def test_example_is_replayable_and_has_no_payload():
    data = fixture("tool_cycle", [0] + [9000] * 6)
    data["warnings"] = ["partial"]
    data["calls"][1]["text"] = "private"
    result = analyze(data)
    assert result["partial"]
    assert "private" not in json.dumps(result)
    (episode,) = result["episodes"]
    assert episode["confidence"] == "low"
    (fact,) = episode["evidence"]
    assert fact["stream"] == "L001" and (fact["first"], fact["last"]) == (2, 4)
    rows = data["calls"][fact["first"] - 1 : fact["last"]]
    assert fact["uncached"] == sum(x["uncached"] for x in rows)
    assert fact["tool_chars"] == 27000 and fact["span_ms"] == 20000


def test_siblings_require_parent_and_task():
    sizes = [0, 8100, 8200, 8300]
    data = fixture("sibling_overlap", sizes, sizes, 10)
    (episode,) = analyze(data)["episodes"]
    assert {x["stream"] for x in episode["evidence"]} == {"L002", "L003"}
    data["groups"][2]["parent"] = "L002"
    assert not analyze(data)["episodes"]
    data["groups"][2].update(parent="L001", orphan=True)
    result = analyze(data)
    assert result["excluded_calls"] == 4 and not result["episodes"]
    data["groups"][2]["orphan"] = False
    for row in data["calls"][4:]:
        row["task_alias"] = "T2"
    assert not analyze(data)["episodes"]


def test_ledger_report_is_unmodified():
    data = sample()
    before = deepcopy(data)
    a = analyze(data)
    assert a["observed_tasks"] > 0
    assert a == analyze(json.loads(json.dumps(data)))
    assert data == before


def test_long_task_partial_and_threshold():
    data = fixture("long_task", [0] * 10, 200000)
    (hit,) = analyze(data)["episodes"]
    assert hit["confidence"] == "medium"
    assert hit["evidence"][0]["max_gap_ms"] == 200000
    data["warnings"] = ["partial"]
    (hit,) = analyze(data)["episodes"]
    assert hit["confidence"] == "low"


@pytest.fixture
def episode_dir():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


@pytest.mark.parametrize("lang", ["en", "ru"])
@pytest.mark.parametrize("width", [360, 1366])
def test_review_navigation(episode_dir, new_page, lang, width):
    report = episode_dir / "examples.html"
    assert main(["demo", "--episodes", "--lang", lang, "--out", str(report)]) == 0
    page = new_page(offline=True, viewport={"width": width, "height": 768})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(report.as_uri())
    page.select_option("#fclass", "A")
    page.click("#episodeReview summary")
    assert page.locator("#episodeRule option").count() == 3
    assert page.locator(".episodeRange button").count() == 2
    page.select_option("#episodeRule", "tool_cycle")
    assert page.locator(".episodeRange button").count() == 3
    page.select_option("#episodeRule", "sibling_overlap")
    assert page.locator(".episodeRange").count() == 2
    if lang == "en":
        assert not any("А" <= c <= "я" for c in page.inner_text("#episodeReview"))
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    button = page.locator(".episodeRange button").last
    button.press("Enter")
    assert page.evaluate("current.log_alias==='L008' && current.call_index===4")
    page.keyboard.press("Escape")
    assert page.evaluate(
        "document.activeElement===Array.from(document.querySelectorAll('.episodeRange button')).at(-1)"
    )
    assert page.input_value("#fclass") == "A"
    assert not errors


def test_review_opt_in_and_empty(episode_dir, page):
    data = sample()
    before = deepcopy(data)
    target = episode_dir / "demo.html"
    target.write_text(render(data, True), "utf8")
    page.goto(target.as_uri())
    assert page.is_hidden("#episodeReview")
    assert page.evaluate("!Object.hasOwn(D,'episode_review')")
    target.write_text(render(data, True, episodes=True), "utf8")
    page.reload()
    page.click("#episodeReview summary")
    assert page.is_hidden("#episodeControls")
    assert "Совпадений" in page.inner_text("#episodeFacts")
    assert data == before


def test_challenge_includes_useful_repeats_and_retries():
    evaluation = tools["evaluate"](tools["CHALLENGE"])
    assert len(evaluation["cases"]) == 12
    false_alarms = {
        row["case"]
        for row in evaluation["cases"]
        if not row["expected"] and row["actual"]
    }
    assert false_alarms == {
        "waiting_for_pipeline",
        "retry_fixed_error_buffer",
        "useful_paged_read",
        "distinct_modules_same_template",
    }
    for rule, metrics in evaluation["metrics"].items():
        assert metrics["false_negative_rate"] == 0.5
        assert metrics["false_positive_rate"] == (1 if rule == "tool_cycle" else 0.5)
