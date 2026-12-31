"""Name and hash the Windows artifact and the matching committed source."""

import hashlib
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path


def tag_for(version):
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:\.\d+)?(?:rc\d+)?", version):
        raise ValueError("Unexpected version")
    return "v" + version.replace("rc", "-rc.")


def prepare(dist, output):
    version = tomllib.loads(Path("pyproject.toml").read_text("utf8"))["project"][
        "version"
    ]
    tag = tag_for(version)
    output.mkdir(parents=True, exist_ok=False)
    prefix = f"AI-Black-Box-{tag}"
    win = output / (prefix + "-Windows-x64.zip")
    src = output / (prefix + "-Source.zip")
    shutil.copyfile(dist / "AI-Black-Box-Windows-x64.zip", win)
    subprocess.run(
        [
            "git",
            "archive",
            "--format=zip",
            "--prefix=AI-Black-Box/",
            f"--output={src}",
            "HEAD",
        ],
        check=True,
    )
    with (output / (prefix + "-SHA256SUMS.txt")).open(
        "w", encoding="ascii", newline="\n"
    ) as sums:
        for item in [src, win]:
            with item.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            sums.write(f"{digest}  {item.name}\n")
    return tag


if __name__ == "__main__":
    print(prepare(Path(sys.argv[1]), Path(sys.argv[2])))
