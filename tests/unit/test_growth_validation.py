"""Regression checks for the reproducible, paired synthetic evaluation."""

import json
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory

from ai_black_box.analytics import Ledger
from ai_black_box.report import render

TOOLS = Path(__file__).resolve().parents[2] / "tools"


def test_paired_scores():
    trial = runpy.run_path(str(TOOLS / "evaluate_growth.py"))
    results = trial["paired"]()
    assert {row["growth"] for row in results.values()} == {24635}
    assert results["hidden"] == results["baseline"] == results["overlap"]
    assert results["mix"]["error_pct"] == results["mix"]["mae"] == 0
    assert results["partial"]["error_pct"] == results["partial"]["unknown_pct"] == 54.2
    assert results["mislabeled"]["coverage_pct"] == 100
    assert results["mislabeled"]["error_pct"] == 25.3
    assert results["event_only"]["error_pct"] == 75.48
    assert (
        results["control_tool"]["error_pct"]
        == results["control_unknown"]["error_pct"]
        == 100
    )
    assert results["baseline"]["p95"] == 722.75
    assert results["baseline"]["mae"] == 246.35


def test_growth_private_markers():
    trial = runpy.run_path(str(TOOLS / "evaluate_growth.py"))
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        trial["fixture"](
            folder / "private-file.jsonl",
            "partial",
            [("user", 20), ("tool", 30)],
            tool_event=True,
        )
        start = trial["START"]
        result = Ledger([folder], start, start + 60000, "UTC").report(
            include_growth=True
        )
        assert result["context_growth"]["unknown"] == 30
        for body in [
            json.dumps(result),
            render(result, lang="ru"),
            render(result, lang="en"),
        ]:
            for marker in (
                "private-marker",
                "private-model",
                "private-1",
                "private-2",
                "private-file.jsonl",
                folder.name,
            ):
                assert marker not in body
