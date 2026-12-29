"""Synthetic import limits and no-clobber output checks."""

import csv
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

from ai_black_box import adapters, usage_import
from ai_black_box.cli import main

LINE = b'{"prompt_tokens":31,"completion_tokens":11}'
HEADER = "Date,Input (w/ Cache Write),Input (w/o Cache Write),Cache Read,Output Tokens,Total Tokens\n"


@pytest.fixture
def folder():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


@pytest.mark.parametrize("suffix", ["json", "jsonl"])
@pytest.mark.parametrize("offset", [-1, 0, 1])
def test_boundary(folder, suffix, offset):
    p = folder / ("log." + suffix)
    size = adapters.LIMIT + offset
    extra = b"\n" + LINE if suffix == "jsonl" else b""
    p.write_bytes(LINE.ljust(size - bool(extra)) + extra)
    data = adapters.summarize("litellm", [p])
    assert p.stat().st_size == size + (len(LINE) if extra else 0)
    if offset == 1:
        assert data["reasons"] == {"size_limit": 1}
        assert data["totals"]["output"] == (11 if extra else None)
    else:
        assert data["status"] == "ok" and data["totals"]["output"] == (
            22 if extra else 11
        )


@pytest.mark.parametrize("n", [140000, 1048576, 1048577])
def test_csv_limit(folder, n):
    p = folder / "data.csv"
    previous = csv.field_size_limit()
    p.write_text(HEADER + "x" * n + ",5,19,7,11,42\n", encoding="utf8")
    data = adapters.summarize("cursor", [p])
    assert csv.field_size_limit() == previous
    if n > 1048576:
        assert data["reasons"] == {"csv_field_limit": 1}
    else:
        assert data["totals"]["uncached"] == 24


@pytest.mark.parametrize(
    "tail,reason",
    [
        (b'{"prompt_tokens":', "incomplete_tail"),
        (b'{"text":"x', "incomplete_tail"),
        (b'{"text":"\xe2', "incomplete_tail"),
        (b'{"x":\n', "invalid_json"),
        (b"not-json", "invalid_json"),
        (LINE, None),
    ],
)
def test_tail(folder, tail, reason):
    p = folder / "log.jsonl"
    raw = LINE + b"\n" + tail
    p.write_bytes(raw)
    data = adapters.summarize("litellm", [p])
    assert data["reasons"] == ({reason: 1} if reason else {})
    assert data["totals"]["output"] == (11 if reason else 22)
    assert p.read_bytes() == raw


@pytest.mark.parametrize("error,code", [(OSError, 5), (KeyboardInterrupt, 130)])
def test_write_failure(folder, monkeypatch, capsys, error, code):
    src = folder / "in"
    src.mkdir()
    p = src / "PRIVATE_86.json"
    p.write_bytes(LINE)
    dest = folder / "out.html"

    def fail(fd):
        assert not dest.exists()
        raise error("PRIVATE_86")

    monkeypatch.setattr(os, "fsync", fail)
    assert (
        main(
            [
                "import-usage",
                "--source",
                "litellm",
                "--input",
                str(p),
                "--out",
                str(dest),
            ]
        )
        == code
    )
    streams = capsys.readouterr()
    assert not streams.out and "PRIVATE_86" not in streams.err
    assert list(folder.iterdir()) == [src] and p.read_bytes() == LINE


def test_racing_writer(folder, monkeypatch):
    dest = folder / "report.html"
    monkeypatch.setattr(os, "fsync", lambda fd: dest.write_bytes(b"other"))
    with pytest.raises(FileExistsError):
        usage_import.write_report(dest, "mine")
    assert dest.read_bytes() == b"other" and list(folder.iterdir()) == [dest]


def test_duplicate_file(folder):
    p = folder / "log.json"
    p.write_bytes(LINE)
    data = adapters.summarize("litellm", [p, p])
    assert data["totals"]["output"] == 11 and data["reasons"] == {"duplicate_file": 1}
    assert p.read_bytes() == LINE
