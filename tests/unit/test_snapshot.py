import runpy
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

snapshot = runpy.run_path(
    str(Path(__file__).resolve().parents[2] / "tools/public_snapshot.py")
)["snapshot"]


def test_snapshot_excludes_history_and_worktree():
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        src = base / "internal"

        def git(folder, *args):
            return subprocess.check_output(["git", "-C", str(folder), *args]).strip()

        src.mkdir()
        git(src, "init", "-q")
        for text in ["old", "public"]:
            (src / "sample").write_text(text)
            git(src, "add", "sample")
            git(
                src,
                "-c",
                "user.name=Internal",
                "-c",
                "user.email=internal@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                text,
            )
        git(src, "tag", "private-tag")
        (src / "sample").write_text("unstaged")
        (src / "extra").touch()
        dest = base / "external"
        with pytest.raises(ValueError):
            snapshot(src, dest, "internal@example.invalid")
        email = "123+test@users.noreply.github.com"
        snapshot(src, dest, email)
        assert git(dest, "rev-list", "--all", "--count") == b"1"
        assert not git(dest, "remote") and not git(dest, "tag")
        assert git(dest, "log", "-1", "--format=%ae") == email.encode()
        assert (dest / "sample").read_text() == "public" and not (
            dest / "extra"
        ).exists()
        assert git(src, "rev-list", "--all", "--count") == b"2"
        with pytest.raises(ValueError):
            snapshot(src, dest, email)
