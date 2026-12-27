"""Discover the bundled skill with a local Codex app-server, without model turns."""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def probe(installed=True):
    with tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp) / "project"
        home = Path(tmp) / "home"
        home.mkdir()
        project.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=project, check=True)
        dest = project / ".agents/skills/ai-black-box"
        if installed:
            shutil.copytree(
                Path(__file__).resolve().parents[1] / "skills/ai-black-box", dest
            )
        binary = shutil.which("codex.cmd" if os.name == "nt" else "codex")
        messages = [
            dict(
                id=1,
                method="initialize",
                params=dict(clientInfo=dict(name="blackbox_test", version="1")),
            ),
            dict(method="initialized"),
            dict(
                id=2,
                method="skills/list",
                params=dict(cwds=[str(project)], forceReload=True),
            ),
        ]
        proc = subprocess.Popen(
            [binary, "app-server"],
            cwd=project,
            env={**os.environ, "CODEX_HOME": str(home)},
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        )
        try:
            for message in messages:
                proc.stdin.write(json.dumps(message) + "\n")
                proc.stdin.flush()
                if "id" not in message:
                    continue
                for line in proc.stdout:
                    reply = json.loads(line)
                    if reply.get("id") == message["id"]:
                        break
                if "error" in reply:
                    raise RuntimeError(reply["error"]["message"])
            skills = reply["result"]["data"][0]["skills"]
            ok = any(
                s["name"] == "ai-black-box"
                and Path(s["path"]).resolve() == (dest / "SKILL.md").resolve()
                and s.get("enabled", True)
                for s in skills
            )
            print("Local skill discovered:", ok)
            if ok != installed:
                raise RuntimeError("Unexpected skill discovery result")
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    probe(installed=False)
    probe()
