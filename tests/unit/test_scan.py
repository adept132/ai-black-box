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
