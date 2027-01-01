"""Exercise installed CLI against synthetic data in disposable environments."""

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))["project"][
    "version"
]
GUARD = """
import sys
from pathlib import Path

def guard(event, args):
    if event.startswith('socket.') and event not in ('socket.__new__', 'socket.gethostname'):
        Path('network.attempt').write_text(event)
        raise PermissionError('Offline check')

sys.addaudithook(guard)
Path('guard.loaded').touch()
"""


def digest(folder):
    return {
        p.relative_to(folder): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in folder.rglob("*")
        if p.is_file()
    }


def lifecycle(work, previous):
    work.mkdir()
    env = work / "env"
    logs = work / "журналы"
    shutil.copytree(ROOT / "tests/fixtures", logs)
    inputs = digest(logs)
    (work / "sitecustomize.py").write_text(GUARD, "utf8")
    bin_dir = env / ("Scripts" if os.name == "nt" else "bin")
    exe = bin_dir / ("ai-black-box.exe" if os.name == "nt" else "ai-black-box")
    python = bin_dir / ("python.exe" if os.name == "nt" else "python")
    offline = dict(
        os.environ,
        PYTHONPATH=str(work),
        PYTHONUTF8="1",
        UV_OFFLINE="1",
        HOME=str(work),
        USERPROFILE=str(work),
        CODEX_HOME=str(work / "codex"),
        XDG_DATA_HOME=str(work / "data"),
        XDG_CACHE_HOME=str(work / "cache"),
        LOCALAPPDATA=str(work / "local"),
        APPDATA=str(work / "appdata"),
    )

    def cli(*args, code=0):
        marker = work / "guard.loaded"
        marker.unlink(missing_ok=True)
        result = subprocess.run(
            [exe, *args], cwd=work, env=offline, capture_output=True
        )
        if result.returncode != code:
            raise RuntimeError((args[0], result.returncode, result.stderr[:500]))
        if not marker.exists() or (work / "network.attempt").exists():
            raise RuntimeError(
                (work / "network.attempt").read_text()
                if marker.exists()
                else "Guard missing"
            )
        return result.stdout

    def install(source, version):
        subprocess.run(
            [
                "uv",
                "sync",
                "--locked",
                "--no-dev",
                "--no-editable",
                "--python",
                sys.executable,
            ],
            # A DLL loaded from a hard-linked uv cache can block cleanup on Windows.
            env=dict(os.environ, UV_PROJECT_ENVIRONMENT=str(env), UV_LINK_MODE="copy"),
            cwd=source,
            check=True,
        )
        if cli("--version").decode().strip() != f"ai-black-box {version}":
            raise RuntimeError("Unexpected installed version")

    reports = work / "saved reports"
    reports.mkdir()

    def scan(label, lang):
        html = reports / f"{label}.html"
        data = reports / f"{label}.json"
        cli(
            "scan",
            "--input",
            logs,
            "--from",
            "2026-01-01T00:00:00Z",
            "--to",
            "2026-01-01T01:00:00Z",
            "--tz",
            "UTC",
            "--lang",
            lang,
            "--out",
            html,
            "--json",
            data,
            code=3,
        )
        raw = data.read_bytes()
        page = html.read_bytes()
        if b"PRIVATE_" in raw or b"PRIVATE_" in page or b"</html>" not in page.lower():
            raise RuntimeError("Fixture marker leaked or HTML incomplete")
        parsed = json.loads(raw)
        totals = parsed["totals"]
        if totals["calls"] != 7 or totals["uncached"] != 316001:
            raise RuntimeError("Unexpected scan totals")
        return {
            key: parsed[key] for key in ("schema_version", "totals", "calls", "groups")
        }

    # Exercise both installed distributions against the same disposable state.
    state = work / "state"
    project = work / "synthetic"
    project.mkdir()
    (project / ".git").mkdir()
    synthetic = work / "fixture.jsonl"
    synthetic.write_text(
        (logs / "parent.jsonl")
        .read_text("utf8")
        .replace('"PRIVATE_PATH_XYZ"', json.dumps(str(project))),
        "utf8",
    )
    target = project / "AGENTS.md"
    target.write_bytes(b"synthetic\r\n")

    def experiment(*command):
        script = """
from ai_black_box import actions
from ai_black_box.cli import main
from pathlib import Path
import sys
actions.user_data_path = lambda *a,**kw: Path.cwd()/"state"
actions.time.time = lambda: 1767229200
main(sys.argv[1:])
"""
        result = subprocess.run(
            [
                python,
                "-c",
                script,
                *command,
                "--project",
                project,
                "--input",
                synthetic,
                "--json",
            ],
            cwd=work,
            env=offline,
            capture_output=True,
            check=True,
        )
        if (
            work / "network.attempt"
        ).exists() or b"PRIVATE_" in result.stdout + result.stderr:
            raise RuntimeError("Unexpected experiment disclosure")
        return json.loads(result.stdout)

    eid = None
    if previous:
        version = tomllib.loads((previous / "pyproject.toml").read_text("utf8"))[
            "project"
        ]["version"]
        if version not in ("0.8.7", "0.9.8", "0.15.9"):
            raise ValueError("Unsupported baseline")
        install(previous, version)
        baseline = scan("baseline", "en")
        cli("demo", "--out", reports / "previous.html")
        if version == "0.15.9":
            key = experiment("action", "preview", "trim-output")["data"]["preview_id"]
            eid = experiment("action", "apply", key)["data"]["experiment_id"]
            if eid.encode() not in target.read_bytes():
                raise RuntimeError("Missing test rule")
            original = (digest(state), target.read_bytes())
    before = digest(reports)
    install(ROOT, VERSION)
    if digest(reports) != before:
        raise RuntimeError("Upgrade changed existing reports")
    json.loads(cli("doctor", "--json"))
    for lang in ("en", "ru"):
        current = scan(lang, lang)
        if previous and current != baseline:
            raise RuntimeError("Upgrade changed core scan results")
    if eid:
        for _ in range(2):
            data = experiment("experiment", "check", eid, "--read-only")
            if (
                not data["data"]["rule_verified"]
                or (digest(state), target.read_bytes()) != original
            ):
                raise RuntimeError("State changed during upgrade")
        if (
            experiment("experiment", "revert", eid)["status"] != "cancelled"
            or target.read_bytes() != b"synthetic\r\n"
        ):
            raise RuntimeError("Rollback failed")
    saved = digest(reports)
    if previous:
        install(previous, version)
        if (
            eid
            and experiment("experiment", "list")["data"]["experiments"][0]["status"]
            != "cancelled"
        ):
            raise RuntimeError("Downgrade lost cancellation")
        if saved != digest(reports) or scan("downgrade", "en") != baseline:
            raise RuntimeError("Downgrade changed saved reports or scan results")
        saved = digest(reports)
    subprocess.run(
        ["uv", "pip", "uninstall", "--python", python, "ai-black-box"],
        cwd=work,
        check=True,
    )
    if (
        exe.exists()
        or subprocess.check_output(
            [
                python,
                "-I",
                "-c",
                "import importlib.util as u;print(u.find_spec('ai_black_box'))",
            ],
            cwd=work,
        ).strip()
        != b"None"
    ):
        raise RuntimeError("Incomplete uninstall")
    if inputs != digest(logs) or saved != digest(reports):
        raise RuntimeError("Input or output changed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        # macOS exposes temporary folders through /var, a symlink. Only
        # canonicalize our own workspace, never user-supplied scan inputs.
        root = Path(tmp).resolve(strict=True)
        lifecycle(root / "fresh install", None)
        if len(sys.argv) < 2:
            raise ValueError("Provide at least one baseline checkout")
        for i, path in enumerate(sys.argv[1:]):
            lifecycle(root / f"upgrade {i}", Path(path).resolve())
    result = " | ".join(
        [
            platform.platform(),
            platform.machine(),
            platform.python_version(),
            VERSION,
            "fresh + upgrade + downgrade, offline scan EN/RU, HTML + JSON, uninstall passed",
        ]
    )
    print(result)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as summary:
            print(result, file=summary)
