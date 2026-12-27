"""Collect runtime notices from the same environment as PyInstaller."""

import hashlib
import json
import platform
import pyexpat
import shutil
import sqlite3
import ssl
import sys
import tomllib
from importlib.metadata import distribution
from pathlib import Path

import zstandard


def native_inventory(root, expected):
    actual = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in {".dll", ".pyd"}:
            actual[p.relative_to(root).as_posix()] = hashlib.sha256(
                p.read_bytes()
            ).hexdigest()
    changes = [
        name
        for name in sorted(actual.keys() | expected.keys())
        if expected.get(name) != actual.get(name)
    ]
    if changes:
        raise ValueError("Native inventory mismatch: " + ", ".join(changes))
    return ["- " + name for name in actual]


def stage_runtime(source, root):
    # Never redistribute VC runtime files found by PyInstaller.
    def exclude(directory, names):
        return [
            name
            for name in names
            if name.lower().startswith(("vcruntime", "msvcp", "concrt"))
            and name.lower().endswith(".dll")
        ]

    shutil.copytree(source, root, ignore=exclude)


def collect(root):
    directory = root / "licenses"
    directory.mkdir(exist_ok=True)
    parts = [
        "# Third-party components",
        "",
        "AI Black Box uses Apache-2.0. Each component below retains its own terms.",
        "",
    ]
    (directory / "Python.txt").write_bytes(
        (Path(sys.base_prefix) / "LICENSE.txt").read_bytes()
    )
    parts.append(
        f"- Python {platform.python_version()} — [Python.txt](licenses/Python.txt)"
    )
    dependencies = tomllib.loads(Path("pyproject.toml").read_text("utf8"))["project"][
        "dependencies"
    ]
    locked = tomllib.loads(Path("uv.lock").read_text("utf8"))["package"]
    sources = {(p["name"], p["version"]): p["sdist"] for p in locked if "sdist" in p}
    for package in [*dependencies, "pyinstaller"]:
        dist = distribution(package.split(">=")[0])
        texts = []
        for file in dist.files or []:
            if not file.name.upper().startswith(("LICENSE", "NOTICE", "COPYING")):
                continue
            source = Path(dist.locate_file(file))
            if not source.is_file():
                continue
            name = (
                dist.name
                + "-"
                + str(len(texts) + 1)
                + "-"
                + file.name.removesuffix(".txt")
                + ".txt"
            )
            data = source.read_bytes()
            if not data:
                raise ValueError("Empty notice")
            (directory / name).write_bytes(data)
            texts.append(f"[{file.name}](licenses/{name})")
        if not texts:
            raise ValueError(f"No license text found for {dist.name}")
        license_id = dist.metadata.get("License-Expression") or {
            "tzdata": "Apache-2.0",
            "pyinstaller": "GPL with bootloader exception (see COPYING.txt)",
        }.get(dist.name.lower())
        if not license_id:
            raise ValueError(f"Review license metadata for {dist.name}")
        label = f"- {dist.name} {dist.version} — {license_id} — "
        parts.append(label + ", ".join(texts))
        if dist.name.lower() == "orjson":
            source_dist = sources[("orjson", dist.version)]
            parts.append(
                f"  - [Unmodified upstream source]({source_dist['url']}) "
                f"({source_dist['hash']})"
            )

            cargo = f"orjson-{dist.version}-cargo.txt"
            text = (Path("third_party") / cargo).read_text("utf8")
            if text.splitlines()[1] != source_dist["hash"] or "## itoap " not in text:
                raise ValueError("Review orjson notices")
            (directory / cargo).write_text(text, "utf8", newline="\n")
            parts.append(f"  - [Vendored Rust and yyjson notices](licenses/{cargo})")

    parts.extend(["", "## Bundled libraries", ""])
    versions = {
        "expat": ".".join(map(str, pyexpat.version_info)),
        "openssl": ssl.OPENSSL_VERSION.split()[1],
        "zstd": ".".join(map(str, zstandard.ZSTD_VERSION)),
    }
    for name, version in versions.items():
        filename = f"{name}-{version}.txt"
        notice = Path("third_party") / filename
        if not notice.is_file() or not notice.stat().st_size:
            parts.append(f"- {name} {version} — REVIEW REQUIRED before publication")
            continue
        (directory / filename).write_bytes(notice.read_bytes())
        parts.append(f"- {name} {version} — [license](licenses/{filename})")
    parts.extend(
        [
            "",
            "## Native runtime inventory",
            "",
            ssl.OPENSSL_VERSION,
            "SQLite " + sqlite3.sqlite_version,
            "",
        ]
    )
    expected = json.loads(Path("third_party/windows-x64.json").read_text("utf8"))
    parts.extend(native_inventory(root, expected))
    parts.extend(
        [
            "",
            "External prerequisite: Microsoft Visual C++ Redistributable v14 x64 (14.44.35211.0 or later).",
            "Provided by the system. Run CHECK-RUNTIME.ps1 before starting the EXE.",
        ]
    )
    (root / "THIRD-PARTY.md").write_text("\n".join(parts) + "\n", "utf8")


if __name__ == "__main__":
    destination = Path(sys.argv[2])
    stage_runtime(Path(sys.argv[1]), destination)
    collect(destination)
