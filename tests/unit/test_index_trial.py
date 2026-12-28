import os
import runpy
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import orjson
import pytest
import zstandard

from ai_black_box.analytics import Ledger

tool = runpy.run_path(str(Path(__file__).parents[2] / "tools/index_trial.py"))
Trial = tool["Trial"]
START, END = tool["START"], tool["END"]


def event(rid, amount):
    return (
        orjson.dumps(
            dict(
                type="token_usage_record",
                timestamp="2026-01-02T00:00:00Z",
                payload=dict(
                    thread_id="root",
                    turn_id="t",
                    response_id=rid,
                    usage=dict(
                        input_tokens=amount, cached_input_tokens=2, output_tokens=1
                    ),
                ),
            )
        )
        + b"\n"
    )


def test_trial_replacement_append_removal_and_recovery():
    with TemporaryDirectory() as folder:
        base = Path(folder)
        logs = base / "logs"
        logs.mkdir()
        db = base / "trial.db"
        history = base / "experiments.json"
        history.write_bytes(b"untouched")
        src = logs / "log.jsonl"
        other = logs / "other.jsonl.zst"
        header = b'{"type":"session_meta","payload":{"id":"root"}}\n'
        output = b'{"type":"response_item","payload":{"type":"function_call_output","output":"PRIVATE_TOOL"}}\n'
        src.write_bytes(header + output + event("a", 15))

        def check(trial, hits):
            assert trial.run([logs]) == Ledger([logs], START, END, "UTC").report()
            assert trial.hits == hits

        with closing(sqlite3.connect(db)) as conn:
            trial = Trial(conn)
            check(trial, 0)
            check(trial, 1)
            with src.open("ab") as f:
                f.write(event("b", 24))
            check(trial, 0)
            old = src.stat()
            src.write_bytes(header + output + event("a", 16) + event("b", 24))
            os.utime(src, ns=(old.st_atime_ns, old.st_mtime_ns))
            check(trial, 0)
            other.write_bytes(
                zstandard.ZstdCompressor().compress(header + event("a", 16))
            )
            with patch.object(tool["TrialLedger"], "report", side_effect=RuntimeError):
                with pytest.raises(RuntimeError):
                    trial.run([logs])
            check(trial, 1)
            check(trial, 2)
            src.unlink()
            check(trial, 1)
            assert conn.execute("SELECT count(*) FROM files").fetchone() == (1,)
            conn.execute("UPDATE files SET data=x'00'")
            check(trial, 0)
        assert b"PRIVATE_TOOL" not in db.read_bytes()
        db.unlink()
        with closing(sqlite3.connect(db)) as conn:
            check(Trial(conn), 0)
        assert history.read_bytes() == b"untouched"


def test_append_trial_rechecks_prefix_and_partial_tail(monkeypatch):
    tools = Path(__file__).parents[2] / "tools"
    monkeypatch.syspath_prepend(str(tools))
    trial = runpy.run_path(str(tools / "append_trial.py"))["PrefixTrial"]()
    with TemporaryDirectory() as folder:
        path = Path(folder) / "log.jsonl"
        header = b'{"type":"session_meta","payload":{"id":"root"}}\n'

        def check(blob, hits):
            path.write_bytes(blob)
            assert trial.run(path) == Ledger([path], START, END, "UTC").report()
            assert trial.hits == hits

        initial = header + event("a", 10)
        check(initial, 0)
        check(initial + event("b", 20), 1)
        replaced = header + event("a", 19) + event("b", 20)
        check(replaced, 0)
        check(replaced + event("c", 30)[:-1], 1)
        check(replaced + event("c", 30), 0)
        check(header, 0)


def test_prefetch_keeps_complete_frames_before_bad_tail():
    from concurrent.futures import ThreadPoolExecutor
    from io import BytesIO

    ahead = runpy.run_path(str(Path(__file__).parents[2] / "tools/prefetch_trial.py"))[
        "ahead"
    ]
    pack = zstandard.ZstdCompressor().compress
    raw = pack(b"one") + pack(b"two") + pack(b"tail")[:-2]
    with ThreadPoolExecutor(max_workers=1) as pool:
        blocks = ahead(pool, BytesIO(raw), len(raw), True)
        assert next(blocks) == b"one"
        assert next(blocks) == b"two"
        with pytest.raises(zstandard.ZstdError):
            list(blocks)
