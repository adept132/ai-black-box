from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import readiness

    return readiness


def test_both_queue_states(audit):
    runs = []
    for _ in range(3):
        run = []
        for n in audit.SIZES:
            row = dict(
                calls=n,
                u=n,
                edge="mock",
                scan_render_s=70,
                rss_mib=450,
                html_mib=14,
                load_ms=750,
                ready_ms=5000,
            )
            for k in ("half", "full", "closed_half", "closed_full"):
                row[k] = [410, 250]
                row[k + "_samples"] = [410, 250, 240]
            run.append(row)
        runs.append(run)
    stats = audit.budgets(runs)[500000]
    assert stats["load_ms"]["within_median"]
    assert not stats["ready_ms"]["within_median"]
    assert stats["closed_half"]["over_limit"] == 3
    assert stats["closed_half"]["observations"] == 9
    assert stats["closed_half"]["maximum"] == 410
    assert stats["closed_full"]["median"] == 250
    runs[1][1]["closed_full_samples"][1] = 320
    with pytest.raises(ValueError):
        audit.budgets(runs)
    del runs[1][1]["closed_full"]
    with pytest.raises(ValueError):
        audit.budgets(runs)


def test_budgets(audit):
    def run(ms):
        return [
            dict(
                calls=n,
                u=n,
                edge="mock",
                scan_render_s=90,
                rss_mib=513,
                html_mib=15,
                load_ms=ms,
                half=[450, 300],
                full=[210, 350],
            )
            for n in audit.SIZES
        ]

    runs = [run(x) for x in (4000, 1000, 2000)]
    stats = audit.budgets(runs)[100000]
    assert stats["load_ms"]["first"] == 4000 and stats["load_ms"]["median"] == 2000
    assert stats["half"]["first"] == 450 and stats["half"]["within_median"]
    assert not stats["full"]["within_median"] and not stats["rss_mib"]["within_median"]
    with pytest.raises(ValueError):
        audit.budgets(runs[:2])
    runs[0][0]["u"] += 1
    with pytest.raises(ValueError):
        audit.budgets(runs)


def test_verify_full_trial(audit):
    rows = [
        dict(
            task=t,
            repeat=r,
            arm=a,
            settings=None,
            inputs=None,
            seed=None,
            passed=True,
            infrastructure=False,
            ms=50,
            usage=dict(input=12, cached_input=3, uncached=9, output=2),
            public=160,
            hidden=10,
            expected=10,
            commands=8,
            errors=0,
            chars=300,
        )
        for t, r, a in audit.schedule("main")
    ]
    report = audit.aggregate(rows, "main")
    assert not audit.trial(report)["full_target_proven"]
    for field, value in (
        ("order", 3),
        ("status", "timeout"),
        ("hidden", 0),
        ("extra", "PRIVATE"),
    ):
        bad = dict(
            report,
            per_attempt=[
                dict(report["per_attempt"][0], **{field: value}),
                *report["per_attempt"][1:],
            ],
        )
        with pytest.raises(ValueError):
            audit.trial(bad)
    report["changes_pct"]["input"]["median"] = -99
    with pytest.raises(ValueError):
        audit.trial(report)
