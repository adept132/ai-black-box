import hashlib
import runpy
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHECK = runpy.run_path(str(ROOT / "tools/verify_python_package.py"))["check_metadata"]


def test_license_in_source_and_package():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))["project"]
    assert project["license"] == "Apache-2.0"
    assert set(project["license-files"]) == {"LICENSE", "NOTICE.md"}
    expected = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"
    assert hashlib.sha256((ROOT / "LICENSE").read_bytes()).hexdigest() == expected
    package = (ROOT / "tools/package-files.txt").read_text("utf8").splitlines()
    assert set(project["license-files"]).issubset(package)
    assert {"CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md"}.issubset(package)


def test_reject_incorrect_package_metadata(monkeypatch):
    monkeypatch.chdir(ROOT)
    files = {name: Path(name).read_bytes() for name in ("LICENSE", "NOTICE.md")}
    raw = (
        b"License-Expression: Apache-2.0\n"
        b"License-File: LICENSE\nLicense-File: NOTICE.md\n"
    )
    CHECK(raw, files)
    with pytest.raises(ValueError, match="License-Expression"):
        CHECK(raw.replace(b"Apache-2.0", b"MIT"), files)
    with pytest.raises(ValueError, match="License-File"):
        CHECK(raw.replace(b"License-File: NOTICE.md", b""), files)
    with pytest.raises(ValueError, match="Incorrect copy"):
        CHECK(raw, dict(files, LICENSE=b"shortened"))
