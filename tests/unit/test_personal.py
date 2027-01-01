import pytest

from ai_black_box.actions import WEEK
from ai_black_box.experiments import compare
from ai_black_box.projects import _calendar_entry


@pytest.mark.parametrize(
    ("patch", "reason"),
    [
        (dict(quality="unknown"), "quality_unknown"),
        (dict(quality="worse"), "quality_worse"),
        (dict(coverage=0.99), "incomplete_coverage"),
        (dict(partial=True), "partial"),
        (dict(sizes=[7, 3, 0, 0]), "task_mix"),
        (dict(median_u=None), "usage_missing"),
        (dict(models={"other": 20}), "model_mix"),
        (dict(median_u=110), None),
        (dict(median_u=100), None),
        (dict(median_u=75), None),
    ],
)
def test_personal_check(patch, reason):
    before = dict(
        tasks=10, eligible=20, large=10, coverage=1, partial=False, median_u=100
    )
    profile = dict(version=1, models={"one": 20}, sizes=[10, 0, 0, 0])
    after = dict(before, large=5, median_u=75)
    after.update({k: v for k, v in patch.items() if k in before})
    profiles = (
        profile,
        {**profile, **{k: v for k, v in patch.items() if k in profile}},
    )
    quality = patch.get("quality", "better")
    result = compare("trim-output", before, after, WEEK, quality, profiles=profiles)
    view = result["personal"]
    assert not view["savings_confirmed"]
    if reason:
        assert reason in view["blockers"]
        assert view["usage"] == "blocked" and view["median_u_delta"] is None
    else:
        assert result["delta_pp"] == -25
        assert view["median_u_delta"] == after["median_u"] - 100
        assert (
            view["usage"]
            == {75: "lower", 100: "unchanged", 110: "higher"}[after["median_u"]]
        )
    record = dict(
        action="trim-output",
        start=WEEK,
        status="finished",
        before=before,
        after=after,
        quality=quality,
        outcome=result["status"],
        baseline_profile=profiles[0],
        observed_profile=profiles[1],
    )
    row = _calendar_entry(record, "P01", WEEK * 2)
    assert row["samples"][1]["coverage"] == after["coverage"]
    if after["partial"]:
        assert row["status"] == "insufficient"
    else:
        assert row["personal"] == view
    assert "models" not in row
    assert (
        "profile_missing"
        in compare("trim-output", before, after, WEEK, "same")["personal"]["blockers"]
    )
