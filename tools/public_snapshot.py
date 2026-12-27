"""Create an isolated, one-commit local Git repository. Never configure a remote."""

import argparse
import os
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path


def git(folder, *args, env=None):
    return (
        subprocess.check_output(["git", "-C", str(folder), *args], env=env)
        .decode()
        .strip()
    )


def snapshot(source, output, email):
    if not re.fullmatch(
        r"[1-9][0-9]*\+[A-Za-z0-9-]+@users\.noreply\.github\.com", email
    ):
        raise ValueError("Expected a GitHub ID+username noreply address")
    if output.resolve().is_relative_to(source.resolve()) or output.exists():
        raise ValueError("Choose a new directory outside the source repository")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    commit = git(source, "rev-parse", "HEAD", env=env)
    tree = git(source, "rev-parse", commit + "^{tree}", env=env)
    # Archive a tree, so no original commit ID or history is exported.
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "tree.zip"
        git(source, "archive", "--format=zip", f"--output={archive}", tree, env=env)
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                path = Path(name)
                if (
                    path.anchor
                    or ".." in path.parts
                    or ".git" in path.parts
                    or path.name == "direct_url.json"
                ):
                    raise ValueError("Unexpected source entry")
            output.mkdir(parents=True)
            z.extractall(output)

    def run(*args):
        return git(output, *args, env=env)

    run("init", "--quiet", "--initial-branch=main", "--template=")
    run("config", "user.name", "AI Black Box")
    run("config", "user.email", email)
    run("add", "--force", "--all")
    if run("write-tree") != tree:
        raise ValueError("Staged files differ from the source tree")
    run("commit", "-q", "-m", "AI Black Box · initial public snapshot")
    if run("rev-list", "--all", "--count") != "1" or run("remote") or run("tag"):
        raise ValueError("Unexpected Git history or remote")
    if run("log", "-1", "--format=%ae %ce") != f"{email} {email}":
        raise ValueError("Unexpected author or committer")
    run("fsck", "--strict", "--no-reflogs")
    return run("rev-parse", "HEAD")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("destination", type=Path)
    parser.add_argument("--email", required=True)
    options = parser.parse_args()
    print(snapshot(Path.cwd(), options.destination, options.email))
