"""Stage only approved public files and index the entire Windows payload."""

import hashlib
import shutil
import sys
from pathlib import Path

INDEX = "FILES.sha256"


def stage(source, root, entries):
    for name in entries:
        relative = Path(name)
        if not name or relative.anchor or ".." in relative.parts:
            raise ValueError("Invalid package entry")
        item = source / relative
        if not item.resolve().is_relative_to(source.resolve()) or not item.is_file():
            raise ValueError("Missing or external package entry")
        target = root / relative
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(item, target)


def manifest(root):
    lines = []
    for item in sorted(root.rglob("*")):
        if item == root / INDEX or not item.is_file():
            continue
        name = item.relative_to(root).as_posix()
        with item.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        lines.append(f"{digest}  {name}\n")
    (root / INDEX).write_text("".join(lines), "utf8", newline="\n")


if __name__ == "__main__":
    files = Path(__file__).with_name("package-files.txt").read_text("utf8").splitlines()
    destination = Path(sys.argv[1])
    stage(Path.cwd(), destination, files)
    manifest(destination)
