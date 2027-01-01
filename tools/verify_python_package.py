"""Verify the license metadata of both Python distributions without installing them."""

import sys
import tarfile
import tomllib
import zipfile
from email.parser import BytesParser
from pathlib import Path


def check_metadata(raw, files):
    meta = BytesParser().parsebytes(raw, headersonly=True)
    if meta["License-Expression"] != "Apache-2.0":
        raise ValueError("Invalid License-Expression")
    if set(meta.get_all("License-File", [])) != set(files):
        raise ValueError("Missing or unexpected License-File")
    for name, content in files.items():
        if not content or content != Path(name).read_bytes():
            raise ValueError(f"Incorrect copy of {name}")


def verify(folder):
    version = tomllib.loads(Path("pyproject.toml").read_text("utf8"))["project"][
        "version"
    ]
    base = f"ai_black_box-{version}"
    names = ["LICENSE", "NOTICE.md"]
    with zipfile.ZipFile(folder / f"{base}-py3-none-any.whl") as wheel:
        if any(
            not n.startswith(("ai_black_box/", base + ".dist-info/"))
            or "/tools/" in n
            or "/tests/" in n
            for n in wheel.namelist()
        ):
            raise ValueError("Unexpected runtime package")
        info = base + ".dist-info/"
        check_metadata(
            wheel.read(info + "METADATA"),
            {n: wheel.read(info + "licenses/" + n) for n in names},
        )
    with tarfile.open(folder / f"{base}.tar.gz") as sdist:
        check_metadata(
            sdist.extractfile(base + "/PKG-INFO").read(),
            {n: sdist.extractfile(base + "/" + n).read() for n in names},
        )
    print("Verified Apache-2.0 metadata and license files in wheel and sdist")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
