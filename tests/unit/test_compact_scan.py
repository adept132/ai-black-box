"""One-shot HTML scans must agree with the reusable and export paths."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from test_metrics import FIX, START, example

from ai_black_box.analytics import Ledger
from ai_black_box.report import render


@pytest.mark.parametrize("growth", [True, False])
def test_release_records_matches_reusable_ledger(growth):
    book = example()
    expected = book.report(include_growth=growth)
    assert book.report(include_growth=growth) == expected
    got = book.report(release_records=True, include_growth=growth)
    assert got == expected
    assert not book.records and not any(book.rows.values())
    assert got["coverage"]["invalid_lines"] == 1
    assert got["coverage"]["invalid_usage"] == 1
    assert got["totals"]["uncached"] == 316001
    with pytest.raises(RuntimeError):
        book.report()


@pytest.mark.parametrize("mode", ["episodes", "similarity"])
def test_release_refuses_private_joins(mode):
    book = Ledger([FIX], START, START + 3600000, "UTC", **{mode: True})
    with pytest.raises(ValueError):
        book.report(release_records=True)
    assert book.records


def test_half_open_and_malformed():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "boundary.jsonl"
        times = [
            "2025-12-31T23:59:59Z",
            "2026-01-01T00:00:00Z",
            "2026-01-01T00:59:59Z",
            "2026-01-01T01:00:00Z",
        ]
        lines = [
            json.dumps(
                dict(timestamp=times[0], type="session_meta", payload=dict(id="stream"))
            )
        ]
        for i, t in enumerate(times):
            lines.append(
                json.dumps(
                    dict(
                        timestamp=t,
                        type="token_usage_record",
                        payload=dict(
                            thread_id="stream",
                            response_id=str(i),
                            usage=dict(
                                input_tokens=i + 1,
                                cached_input_tokens=0,
                                output_tokens=1,
                            ),
                        ),
                    )
                )
            )
        lines.insert(3, "{invalid")
        path.write_text("\n".join(lines) + "\n", encoding="utf8")
        book = Ledger([path.parent], START, START + 3600000, "UTC")
        assert book.code == 3
        report = book.report(release_records=True)
        assert report["totals"]["uncached"] == 5
        assert report["groups"][0]["own"] == 5
        assert [x["gap_ms"] for x in report["calls"]] == [None, None]


@pytest.mark.parametrize("size", [4095, 4096, 4097, 8192])
def test_chunk_boundaries_and_html_escaping(size):
    report = example().report()
    call = dict(report["calls"][0], model="</script>PRIVATE_CANARY")
    report["calls"] = [call] * size
    standard = render(report)
    assert len(report["calls"]) == size
    compact = render(report, as_bytes=True, release_calls=True)
    assert not report["calls"]
    for html in (standard, compact.decode()):
        assert "</script>PRIVATE_CANARY" not in html
        start = html.index('{"schema_version"')
        payload, _ = json.JSONDecoder().raw_decode(html[start:])
        assert len(payload["calls"]) == size
        assert len(payload["pair_codes"]) == size
        assert payload["calls"][0] == payload["calls"][-1]
