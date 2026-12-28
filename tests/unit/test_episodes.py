import json
import runpy
from copy import deepcopy
from pathlib import Path

import pytest

from ai_black_box.episodes import RULES, analyze
from ai_black_box.report import sample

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
