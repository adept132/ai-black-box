from pathlib import Path
from tempfile import TemporaryDirectory

import zstandard

from ai_black_box.scanner import scan


def test_frames_and_partial():
    with TemporaryDirectory() as folder:
        root = Path(folder)
        pack = zstandard.ZstdCompressor().compress
        (root / "a.jsonl.zst").write_bytes(pack(b"{}\n") + pack(b"{}\n"))
        (root / "b.jsonl").write_bytes(b"{}")
        (root / "c.jsonl.zst").write_bytes(pack(b"{}\n")[:-2])
        (root / "d.jsonl").write_bytes(
            b'{"type":"event_msg","payload":{"type":"token_count"}}\n'
        )
        c, code = scan([root], 0, 1)
        assert code == 3 and c["unknown_events"] == 2
        assert c["incomplete_tail"] and c["broken_archive"] == c["unsupported"] == 1
        assert scan([root / "missing"], 0, 1)[1] == 4


def test_split_lines_same_as_whole_block(monkeypatch):
    from collections import Counter

    from ai_black_box import scanner

    monkeypatch.setattr(scanner, "LIMIT", 32)
    blob = ('{"type":"проверка"}\r\n' + "x" * 33 + "\n[]\n{}\n{}").encode()
    for width in range(1, len(blob) + 1):
        counts = Counter()
        blocks = (blob[i : i + width] for i in range(0, len(blob), width))
        assert list(scanner.lines(blocks, counts)) == [
            {"type": "проверка"},
            None,
            None,
            {},
        ]
        assert counts == Counter(oversize=1, invalid_lines=1, incomplete_tail=1)


def test_profile_does_not_disclose_log_data():
    import runpy
    from zoneinfo import ZoneInfo

    profile = runpy.run_path(str(Path(__file__).parents[2] / "tools/profile_scan.py"))[
        "profile"
    ]
    with TemporaryDirectory() as folder:
        root = Path(folder)
        raw = b'{"type":"session_meta","payload":{"id":"private_marker"}}\n'
        (root / "private_marker.jsonl").write_bytes(raw)
        (root / "archive.jsonl.zst").write_bytes(
            zstandard.ZstdCompressor().compress(raw)
        )
        result = profile([root], 0, 1000, ZoneInfo("UTC"))
        assert "private_marker" not in str(result) and folder not in str(result)
        assert result["calls"] == 0 and result["status"] == 0
        times = result["seconds"]
        total = times.pop("total")
        assert all(t >= 0 for t in times.values())
        assert abs(total - sum(times.values())) < 0.001
