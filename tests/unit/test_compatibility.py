import json
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
import zstandard

from ai_black_box.analytics import Ledger


@pytest.fixture
def folder():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


NOW = "1970-01-01T00:00:00Z"
END = "1970-01-01T00:00:01Z"
META = dict(type="session_meta", payload=dict(id="synthetic"))
USAGE = dict(input_tokens=120, cached_input_tokens=20, output_tokens=7)
CONTROL = dict(
    type="event_msg",
    timestamp=NOW,
    payload=dict(
        type="token_count", info=dict(last_token_usage=USAGE, total_token_usage=USAGE)
    ),
)


def record(rid, stamp=NOW, usage=USAGE):
    return dict(
        type="token_usage_record",
        timestamp=stamp,
        payload=dict(
            thread_id="synthetic",
            response_id=rid,
            usage=usage,
            thread_token_usage=USAGE,
        ),
    )


def journal(path, *events):
    data = b"".join(json.dumps(e).encode() + b"\n" for e in (META, *events))
    if path.suffix == ".zst":
        data = zstandard.ZstdCompressor().compress(data)
    path.write_bytes(data)


@pytest.mark.parametrize("suffix", [".jsonl", ".jsonl.zst"])
def test_mixed_window(folder, suffix):
    journal(folder / ("mixed" + suffix), CONTROL, CONTROL, record("later", END))
    ledger = Ledger([folder], 0, 1000, "UTC")
    report = ledger.report()
    assert ledger.code == 3 and not report["archive_only"]
    assert report["coverage"]["mixed_without_detail"] == 1
    assert report["coverage"]["unsupported"] == 0
    assert report["totals"]["calls"] == 0
    assert Ledger([folder], 1000, 2000, "UTC").code == 0


@pytest.mark.parametrize("suffix", [".jsonl", ".jsonl.zst"])
def test_confirmed_totals(folder, suffix):
    journal(
        folder / ("source" + suffix),
        record("a"),
        CONTROL,
        dict(type="future_event", payload=dict(usage=USAGE)),
        record("b"),
    )
    journal(folder / "copy.jsonl.zst", record("a"))
    ledger = Ledger([folder], 0, 1000, "UTC")
    totals = ledger.report()["totals"]
    assert ledger.code == 0
    assert ledger.c["duplicate"] == ledger.c["unknown_events"] == 1
    assert [totals[k] for k in ("calls", "input", "cached", "uncached", "output")] == [
        2,
        240,
        40,
        200,
        14,
    ]
    journal(
        folder / "partial.jsonl",
        record("a", usage=dict(USAGE, input_tokens=90)),
        record("bad", usage=dict(input_tokens=45, output_tokens=0)),
        CONTROL,
    )
    partial = Ledger([folder], 0, 1000, "UTC")
    assert partial.code == 3
    assert partial.c["invalid_usage"] == partial.c["conflicts"] == 1
    assert partial.report()["totals"]["uncached"] == 100
