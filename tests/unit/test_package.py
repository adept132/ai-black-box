import hashlib
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools"
package = runpy.run_path(str(TOOLS / "package.py"))


def test_package_includes_only_listed_documents():
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / "source"
        root = Path(tmp) / "dist"
        (source / "docs").mkdir(parents=True)
        (source / "docs" / "guide.md").write_bytes(b"public")
        (source / "docs" / "notes.md").write_bytes(b"PRIVATE_FILE")
        package["stage"](source, root, ["docs/guide.md"])
        assert not (root / "docs" / "notes.md").exists()
        package["manifest"](root)
        index = root / "FILES.sha256"
        first = index.read_bytes()
        assert first.decode().splitlines() == [
            hashlib.sha256(b"public").hexdigest() + "  docs/guide.md"
        ]
        package["manifest"](root)
        assert first == index.read_bytes()
        (root / "docs" / "guide.md").write_bytes(b"changed")
        package["manifest"](root)
        assert first != index.read_bytes()


@pytest.mark.parametrize("entry", ["../file", "docs/../../file", "absent", ""])
def test_package_rejects_invalid_entries(entry):
    with TemporaryDirectory() as tmp, pytest.raises(ValueError):
        package["stage"](Path(tmp), Path(tmp) / "dist", [entry])


def test_distribution_list():
    files = (TOOLS / "package-files.txt").read_text("utf8").splitlines()
    assert len(files) == len(set(files))
    assert all((TOOLS.parent / item).is_file() for item in files)
    assert "skills/ai-black-box/SKILL.md" in files
    assert "docs/SELF-TEST.md" in files


def test_native_review():
    with TemporaryDirectory() as folder:
        verify_native_review(Path(folder))


def verify_native_review(tmp_path):

    inventory = runpy.run_path(str(TOOLS / "notices.py"))["native_inventory"]
    f = tmp_path / "sample.dll"
    f.write_bytes(b"approved")
    approved = {f.name: hashlib.sha256(f.read_bytes()).hexdigest()}
    assert inventory(tmp_path, approved) == ["- sample.dll"]
    for name in ("extra.PYD", "sample.dll"):
        path = tmp_path / name
        path.write_bytes(b"changed")
        with pytest.raises(ValueError, match="inventory mismatch"):
            inventory(tmp_path, approved)
        path.unlink()
    with pytest.raises(ValueError, match="inventory mismatch"):
        inventory(tmp_path, approved)


def test_cargo_notices():
    import tomllib

    root = TOOLS.parent
    package = next(
        p
        for p in tomllib.loads((root / "uv.lock").read_text("utf8"))["package"]
        if p["name"] == "orjson"
    )
    text = (root / "third_party" / f"orjson-{package['version']}-cargo.txt").read_text(
        "utf8"
    )
    assert text.splitlines()[1] == package["sdist"]["hash"]
    assert text.count("\n## ") == 22
    assert (
        "itoap-1.0.1/LICENSE" in text and "zmij" in text and "yyjson/yyjson.c" in text
    )


def test_external_runtime():
    stage = runpy.run_path(str(TOOLS / "notices.py"))["stage_runtime"]
    with TemporaryDirectory() as folder:
        base = Path(folder)
        source = base / "source"
        internal = source / "_internal"
        internal.mkdir(parents=True)
        for name in ("vcruntime140.DLL", "VCRUNTIME140_1.dll", "python313.dll"):
            (internal / name).write_bytes(b"example")
        stage(source, base / "result")
        assert [p.name for p in (base / "result/_internal").iterdir()] == [
            "python313.dll"
        ]
        assert len(list(internal.iterdir())) == 3
        with pytest.raises(FileExistsError):
            stage(source, base / "result")
