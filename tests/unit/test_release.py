"""Keep the downloadable archives, CLI version and release guides in sync."""

import re
import runpy
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))["project"][
    "version"
]
TAG = runpy.run_path(str(ROOT / "tools/prepare_release.py"))["tag_for"](VERSION)


def test_version_and_install_guides():
    for guide in ["START-HERE.md", "START-HERE.en.md"]:
        text = (ROOT / guide).read_text("utf8")
        for suffix in ["Windows-x64.zip", "SHA256SUMS.txt"]:
            assert f"AI-Black-Box-{TAG}-{suffix}" in text
        assert VERSION in text and "CHECK-RUNTIME.ps1" in text
        assert "CHECK-INSTALL.ps1" in text and "reg.exe query" in text
        for lang in ("en", "ru"):
            assert f"demo --lang {lang} --out" in text
    assert f"$Version = '{VERSION}'" in (ROOT / "tools/verify-package.ps1").read_text(
        "utf8"
    )
    assert f"ai-black-box --version ({VERSION} " in (
        ROOT / "skills/ai-black-box/SKILL.md"
    ).read_text("utf8")


def test_release_links_in_windows_archive():
    included = set((ROOT / "tools/package-files.txt").read_text("utf8").splitlines())
    note = f"docs/versions/{TAG}.md"
    for name in [
        "README.md",
        "README.ru.md",
        note,
        "START-HERE.md",
        "START-HERE.en.md",
    ]:
        assert name in included
        doc = ROOT / name
        text = doc.read_text("utf8")
        if name.startswith("README"):
            assert note in text
        for target in re.findall(r"\]\(([^)]+)\)", text):
            if target.startswith(("https://", "#")):
                continue
            rel = (
                (doc.parent / target.split("#")[0])
                .resolve()
                .relative_to(ROOT)
                .as_posix()
            )
            assert rel in included


def test_install_check_matches_package():
    check = (ROOT / "CHECK-INSTALL.ps1").read_text("utf8")
    assert f"$expectedVersion = '{VERSION}'" in check
