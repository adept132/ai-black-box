import json
from pathlib import Path

from ai_black_box.analytics import Ledger
from ai_black_box.scanner import instant

FIX = Path(__file__).parents[1] / "fixtures"
START = instant("2026-01-01T00:00:00Z")


def example():
    return Ledger([FIX], START, START + 3600000, "UTC")


def test_reference():
    b = example()
    r = b.report()
    assert b.code == 3
    assert r["totals"] == dict(
        calls=7,
        input=594000,
        cached=277999,
        uncached=316001,
        output=650,
        reasoning=70,
        root_turns=2,
        child_uncached=1000,
    )
    assert all(
        b.c[k] == 1
        for k in ("duplicate", "inherited", "invalid_usage", "invalid_lines")
    )
    assert "PRIVATE_" not in json.dumps(r)
    assert sum(x["own"] for x in r["groups"]) == 316001
    assert (
        Ledger([FIX, FIX], START, START + 3600000, "UTC").report()["totals"]
        == r["totals"]
    )
    assert Ledger([FIX], START, START + 1000, "UTC").report()["calls"] == []
