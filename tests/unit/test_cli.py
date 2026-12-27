import json
import os
import subprocess
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path

import pytest


def run_cli(*args, **kwargs):
    return subprocess.run(
        [sys.executable, "-m", "ai_black_box", *args],
        capture_output=True,
        encoding="utf-8",
        timeout=10,
        check=False,
        **kwargs,
    )


def test_redirected_russian_with_legacy_codepage():
    result = run_cli(
        "--lang", "ru", "--help", env={**os.environ, "PYTHONIOENCODING": "cp1252"}
    )
    assert result.returncode == 0 and "Параметры" in result.stdout


def test_version():
    result = run_cli("--version")
    assert result.returncode == 0
    assert result.stdout.strip() == f"ai-black-box {version('ai-black-box')}"
    assert not result.stderr


def test_help():
    result = run_cli("--help")
    assert result.returncode == 0
    assert "doctor" in result.stdout


@pytest.mark.parametrize("args", [(), ("PRIVATE_path",), ("doctor", "--PRIVATE_token")])
def test_usage_errors_are_redacted(args):
    result = run_cli(*args)
    assert result.returncode == 2
    assert not result.stdout
    assert "PRIVATE_" not in result.stderr
    assert "--help" in result.stderr


def test_doctor_json():
    with tempfile.TemporaryDirectory() as directory:
        check_doctor(Path(directory))


def check_doctor(tmp_path):
    result = run_cli(
        "--verbose",
        "doctor",
        "--json",
        cwd=tmp_path,
        env={**os.environ, "CODEX_HOME": str(tmp_path / "PRIVATE_home")},
    )
    assert result.returncode == 0
    assert "INFO" in result.stderr
    assert "PRIVATE_" not in result.stdout + result.stderr
    assert not list(tmp_path.iterdir())
    payload = json.loads(result.stdout)
    assert payload["version"] == version("ai-black-box")
    assert payload["status"] == "ok"
    assert payload["coverage"] == {"scope": "runtime"}
    assert payload["warnings"] == []
    assert set(payload["data"]) == {"python", "system"}


def test_installed_console_script():
    executable = Path(sys.executable).with_name(
        "ai-black-box.exe" if os.name == "nt" else "ai-black-box"
    )
    result = subprocess.run(
        [executable, "doctor"], capture_output=True, text=True, timeout=10, check=True
    )
    assert "Python" in result.stdout
    assert not result.stderr
