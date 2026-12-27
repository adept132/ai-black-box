"""Regenerate the bundled Rust notices from the orjson source pinned by uv.lock."""

import hashlib
import sys
import tarfile
import tomllib
from pathlib import Path


def collect(source):
    packages = tomllib.loads(Path("uv.lock").read_text("utf8"))["package"]
    package = next(p for p in packages if p["name"] == "orjson")
    version = package["version"]
    pin = package["sdist"]["hash"]
    if "sha256:" + hashlib.sha256(source.read_bytes()).hexdigest() != pin:
        raise ValueError("Unexpected orjson archive")
    lines = [
        f"orjson {version} · vendored Rust sources",
        pin,
        "Includes build-only and optional crates. This list is not a binary linkage claim.",
    ]
    prefix = f"orjson-{version}/include/cargo/"
    with tarfile.open(source, "r:gz") as archive:
        files = {m.name: m for m in archive if m.isfile() and m.name.startswith(prefix)}
        for name in sorted(files):
            if not name.endswith("/Cargo.toml") or name.count("/") != 4:
                continue
            meta = tomllib.loads(archive.extractfile(files[name]).read().decode())[
                "package"
            ]
            folder = name.rpartition("/")[0]
            texts = [
                n
                for n in sorted(files)
                if n.rpartition("/")[0] == folder
                and Path(n)
                .name.upper()
                .startswith(("LICENSE", "UNLICENSE", "COPYING", "NOTICE"))
            ]
            if not texts:
                raise ValueError(f"Missing notices in {folder}")
            lines.extend(
                ["", f"## {meta['name']} {meta['version']} · {meta['license']}"]
            )
            for path in texts:
                content = archive.extractfile(files[path]).read().decode()
                lines.extend(["", path, "", content.strip()])
        yyjson = f"orjson-{version}/include/yyjson/yyjson.c"
        header = archive.extractfile(yyjson).read().decode().split("*/", 1)[0]
        if "Permission is hereby granted" not in header:
            raise ValueError("Review yyjson notice")
        lines.extend(["", yyjson, "", header + "*/"])
    if not any(line.startswith("## ") for line in lines):
        raise ValueError("No vendored crates found")
    text = "\n".join(line.rstrip() for line in "\n".join(lines).splitlines()) + "\n"
    Path(f"third_party/orjson-{version}-cargo.txt").write_text(
        text, encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
