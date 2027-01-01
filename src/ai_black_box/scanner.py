"""Snapshot discovery and bounded JSONL decoding."""

import os
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import orjson
import zstandard as zstd
from tzlocal import get_localzone

LIMIT = 32 * 1024**2
ERRORS = [
    "invalid_lines",
    "invalid_usage",
    "missing_fields",
    "conflicts",
    "unsupported",
    "mixed_without_detail",
    "unreadable",
    "incomplete_tail",
    "oversize",
    "broken_archive",
    "unknown_owner",
]


EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MILLISECOND = timedelta(milliseconds=1)


def instant(s):
    if not isinstance(s, str):
        raise ValueError
    t = datetime.fromisoformat(s)
    if t.tzinfo is None:
        raise ValueError
    return (t - EPOCH) // MILLISECOND


def window(a):
    try:
        zone = ZoneInfo(a.tz) if a.tz else get_localzone()
        if a.start is not None or a.to is not None:
            if a.days is not None:
                raise ValueError
            start, end = instant(a.start), instant(a.to)
        else:
            now = datetime.now(UTC)
            start, end = (
                int(
                    (now - timedelta(days=30 if a.days is None else a.days)).timestamp()
                    * 1000
                ),
                int(now.timestamp() * 1000),
            )
        if start >= end or not zone.key:
            raise ValueError
        return start, end, zone
    except (ZoneInfoNotFoundError, OverflowError, OSError) as e:
        raise ValueError from e


def roots(a):
    if a.input:
        return [Path(a.input).absolute()]
    base = Path(
        a.home or os.environ.get("CODEX_HOME") or Path.home() / ".codex"
    ).absolute()
    return [base / "sessions", base / "archived_sessions"]


def linked(p):
    return p.is_symlink() or p.is_junction()


def discover(paths, c):
    files = []

    def failed(_):
        c.update(unreadable=1)

    def add(p):
        if not linked(p) and p.name.lower().endswith((".jsonl", ".jsonl.zst")):
            c["files_seen"] += 1
            try:
                files.append((p, p.stat().st_size))
            except OSError:
                failed(None)

    for root in paths:
        if linked(root) or any(linked(p) for p in root.parents):
            continue
        if root.is_file():
            add(root)
        elif root.is_dir():
            for folder, dirs, names in root.walk(on_error=failed):
                dirs[:] = [d for d in dirs if not linked(folder / d)]
                for name in names:
                    add(folder / name)
    return sorted(files)


def chunks(f, size, compressed):
    decoder = None
    if compressed and not size:
        raise zstd.ZstdError("empty archive")
    while size:
        block = f.read(min(size, 4096 if compressed else 262144))
        if not block:
            raise OSError
        size -= len(block)
        if not compressed:
            yield block
            continue
        while block:
            if decoder is None:
                decoder = zstd.ZstdDecompressor(
                    max_window_size=128 * 1024**2
                ).decompressobj()
            yield decoder.decompress(block)
            block = decoder.unused_data
            if decoder.eof:
                decoder = None
    if decoder is not None:
        raise zstd.ZstdError("truncated")


def lines(blocks, c):
    buf = bytearray()
    skip = False
    for block in blocks:
        view = memoryview(block)
        pos = 0
        while pos < len(block):
            end = block.find(b"\n", pos)
            stop = len(block) if end < 0 else end
            if not skip and len(buf) + stop - pos > LIMIT:
                c["oversize"] += 1
                skip = True
                yield None
            if end < 0:
                if not skip:
                    buf.extend(view[pos:])
                break
            if not skip:
                # Most events fit one block. Copy only lines crossing a boundary.
                if buf:
                    buf.extend(view[pos:end])
                try:
                    obj = orjson.loads(buf if buf else view[pos:end])
                    if (
                        not isinstance(obj, dict)
                        or not isinstance(obj.get("payload", {}), dict)
                        or not isinstance(obj.get("type", ""), str)
                    ):
                        raise ValueError
                except ValueError:
                    c["invalid_lines"] += 1
                    obj = None
                yield obj
            buf.clear()
            skip = False
            pos = end + 1
    if buf or skip:
        c["incomplete_tail"] += 1


def read_events(stream, size, compressed, counters):
    return lines(chunks(stream, size, compressed), counters)


def scan(paths, start, end, consume=None, progress=False):
    c = Counter(
        dict.fromkeys(
            ERRORS
            + [
                "rejected_inside",
                "rejected_outside",
                "rejected_unknown",
                "unsupported_inside",
                "unsupported_outside",
                "unsupported_unknown",
                "files_seen",
                "files_read",
                "compressed",
                "inherited",
                "duplicate",
                "unknown_events",
                "records",
            ],
            0,
        )
    )
    files = discover(paths, c)
    for i, (p, size) in enumerate(files, 1):
        compressed = p.suffix.lower() == ".zst"
        c["compressed"] += compressed
        if progress and (i == len(files) or i % 100 == 0):
            label = "Сканирование" if progress == "ru" else "Scan"
            print(f"{label} {i}/{len(files)}", file=sys.stderr)
        state = {}
        records_before = c["records"]
        usage = False
        legacy = set()
        try:
            if linked(p):
                raise OSError
            with p.open("rb") as f:
                for line, e in enumerate(read_events(f, size, compressed, c)):
                    if e is not None:
                        kind = e.get("type")
                        if kind == "token_usage_record":
                            usage = True
                            try:
                                state["usage_ms"] = instant(e.get("timestamp"))
                                c["records"] += start <= state["usage_ms"] < end
                            except (ValueError, OverflowError, OSError):
                                c["invalid_usage"] += 1
                                c["rejected_unknown"] += 1
                                e = None
                        elif kind == "event_msg":
                            if e.get("payload", {}).get("type") == "token_count":
                                try:
                                    t = instant(e.get("timestamp"))
                                except (ValueError, OverflowError, OSError):
                                    legacy.add("unknown")
                                else:
                                    legacy.add(
                                        "inside" if start <= t < end else "outside"
                                    )
                        elif kind not in (
                            "session_meta",
                            "turn_context",
                            "response_item",
                            "compacted",
                        ):
                            c["unknown_events"] += 1
                    if consume:
                        consume(state, e, line, c)
            c["files_read"] += 1
            if legacy and not usage:
                c["unsupported"] += 1
                # Count each legacy file once, prioritising any in-window event.
                bucket = next(
                    k for k in ("inside", "unknown", "outside") if k in legacy
                )
                c["unsupported_" + bucket] += 1
            elif "inside" in legacy and c["records"] == records_before:
                # A different window's usage record cannot establish coverage here.
                c["mixed_without_detail"] += 1
        except OSError:
            c["unreadable"] += 1
        except zstd.ZstdError:
            c["broken_archive"] += 1
    return c, 4 if not c["files_read"] else 3 if any(c[k] for k in ERRORS) else 0
