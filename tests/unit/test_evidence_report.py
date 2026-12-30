import json
from pathlib import Path

import pytest

from ai_black_box.actions import WEEK


@pytest.fixture
def tools(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import evidence_report
    import trim_replay

    return evidence_report, trim_replay


def inputs():
    sample = dict(
        tasks=12,
        eligible=60,
        large=12,
        median_u=230,
        median_output=40,
        excluded_tasks=1,
        child_share=0.4,
        coverage=1,
        partial=False,
    )
    data = dict(
        action="trim-output",
        status="finished",
        manual=False,
        project_sessions=True,
        rule_verified=True,
        start=1,
        due=1 + WEEK,
        remaining_ms=0,
        quality="same",
        before=sample,
        after=dict(sample, large=6),
        models_pp=0,
        sizes_pp=0,
        reasons=[],
        experiment_id="PRIVATE_ID",
    )
    return (
        dict(
            schema=1,
            tasks=12,
            eligible=60,
            transitions=12,
            original=200000,
            kept=40000,
            guarded=50000,
            strict=100000,
            control_differences=3,
            shortened=12,
            strict_shortened=6,
            no_reference=5,
            missed_outputs=1,
            refs=7,
            retained=6,
            prefix=4,
            wins=2,
            losses=0,
            ties=10,
        ),
        dict(data=data, status="decreased", warnings=[]),
    )


def test_filter_and_fallback(tools):
    _, tool = tools
    base = "plain\n" * 2000
    assert tool.replay(base)[0] == base
    assert tool.replay("FAILED a")[0] == "FAILED a"
    raw = base + "FAILED a\n"
    text, m = tool.replay(raw)
    assert "FAILED a" in text and "2001:" in text and len(text) <= len(raw) // 5
    assert m["wins"] == 1 and m["prefix"] == 0 and m["retained"] == 1
    missed = "panic: lost\n" + base + "warning\n"
    text, m = tool.replay(missed)
    assert text == missed and m["losses"] == 1 and m["missed_outputs"] == 1
    plain = base + "error\n"
    text, m = tool.replay(plain)
    assert text == plain and m["strict"] == len(plain) > m["guarded"]
    assert tool.body("Time\nOutput:\n lines") == "lines"
    assert tool.body([{"text": "a"}, {"text": "b"}]) == "a\nb"


@pytest.mark.parametrize("lang", ["en", "ru"])
def test_allowlist_and_early(tools, lang):
    report, _ = tools
    replay, check = inputs()
    replay["prompt"] = "PRIVATE_PROMPT"
    check["data"]["before"]["models"] = {"PRIVATE_MODEL": 1}
    check["data"].update(
        status="active",
        remaining_ms=1,
        after=dict(check["data"]["after"], median_u=987654321),
    )
    check["status"] = "observing"
    html = report.render(replay, check, lang)
    assert "PRIVATE" not in html and "987" not in html and "http" not in html
    assert report.evidence(replay, check)[2:4] == (None, "pending")


@pytest.mark.parametrize(
    "change",
    [
        {"quality": "worse"},
        {"manual": True},
        {"due": WEEK},
        {"rule_verified": False},
        {"sizes_pp": 26},
        {"models_pp": 26},
        {"project_sessions": False},
        {"reasons": ["partial"]},
        {"remaining_ms": 1},
    ],
)
def test_bad_outcomes_rejected(tools, change):
    report, _ = tools
    replay, check = inputs()
    check["data"].update(change)
    with pytest.raises(ValueError):
        report.render(replay, check, "en")


def test_hostile_and_mismatched(tools):
    report, _ = tools
    replay, check = inputs()
    for change in (
        dict(tasks=13),
        dict(refs="<script>"),
        dict(kept=True),
        dict(strict=500),
        dict(retained=100),
    ):
        with pytest.raises(ValueError):
            report.render(dict(replay, **change), check, "ru")


def test_neutral_negative_unknown(tools):
    report, _ = tools
    replay, check = inputs()
    for n, status in ((6, "decreased"), (12, "unchanged"), (15, "increased")):
        check["status"] = status
        check["data"]["after"]["large"] = n
        assert report.evidence(replay, check)[3] == status
    check["data"]["quality"] = "unknown"
    assert report.evidence(replay, check)[3] == "review"
    check["data"]["quality"] = "worse"
    check["status"] = "quality_warning"
    assert "Quality declined" in report.render(replay, check, "en")


def test_scoped_replay(tools):
    from tempfile import TemporaryDirectory

    from test_actions import START, weekly_fixture

    _, tool = tools
    with TemporaryDirectory() as tmp:
        project = Path(tmp).resolve() / "PRIVATE_PROJECT"
        project.mkdir()
        logs = project.parent / "logs"
        logs.mkdir()
        weekly_fixture(project, 0, 9000)
        result = tool.audit(project, [logs], START + 3600000)
        assert result["transitions"] == result["tasks"] == 10
        assert result["original"] == result["strict"] == 90000
        assert "PRIVATE" not in json.dumps(result)


def test_control_breakdown(tools):
    report, _ = tools
    replay, check = inputs()
    assert "Zeros after" not in report.render(replay, check, "en")
    replay["control_compaction_zero"] = 2
    assert "other mismatches — 1" in report.render(replay, check, "en")
    replay["control_compaction_zero"] = 4
    with pytest.raises(ValueError):
        report.render(replay, check, "en")
