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
