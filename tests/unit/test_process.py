"""Reopen the local experiment from independent CLI processes."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from test_metrics import FIX, START


def test_reopen():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        project = root / "repo"
        subprocess.run(["git", "init", "-q", project], check=True)
        source = root / "sessions"
        source.mkdir()
        (source / "p.jsonl").write_text(
            (FIX / "parent.jsonl")
            .read_text()
            .replace('"PRIVATE_PATH_XYZ"', json.dumps(str(project))),
            "utf8",
        )
        script = """from ai_black_box import cli,actions
from pathlib import Path
import sys
store=Path(sys.argv.pop(1))
actions.user_data_path=lambda *a,**k: store
actions.time.time=lambda: float(NOW)
raise SystemExit(cli.main())
""".replace("NOW", str(START / 1000 + 3600))

        def run(*args):
            p = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    script,
                    str(root / "state"),
                    *args,
                    "--json",
                    "--project",
                    project,
                    "--input",
                    source,
                ],
                capture_output=True,
                timeout=10,
                check=False,
            )
            assert p.returncode in (0, 3)
            return json.loads(p.stdout)

        preview = run("action", "preview", "trim-output")["data"]
        result = run("action", "apply", preview["preview_id"])
        eid = result["data"]["experiment_id"]
        assert (project / "AGENTS.md").read_text("utf8") == preview["diff"]
        assert (
            run("experiment", "list")["data"]["experiments"][0]["experiment_id"] == eid
        )
        baseline = run("experiment", "check", eid)["data"]["before"]
        assert run("experiment", "check", eid)["data"]["before"] == baseline
        assert run("experiment", "revert", eid)["status"] == "cancelled"
        assert not (project / "AGENTS.md").exists()
