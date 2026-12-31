"""Check two local trial receipts. No paths, identifiers or logs in the output."""

import argparse
import json
from pathlib import Path

FLAGS = {
    "git_verified",
    "lfs_verified",
    "no_network",
    "no_shares",
    "no_history",
    "unprivileged",
    "empty_database",
    "local_database",
    "fresh_workspace",
    "contract",
    "clean_exit",
}
COUNTS = {"server_passed", "client_passed"}


def validate(receipt):
    if not isinstance(receipt, dict) or set(receipt) != {
        "version",
        "same_input",
        "runs",
    }:
        raise ValueError("Unexpected receipt")
    runs = receipt["runs"]
    if (
        type(receipt["version"]) is not int
        or receipt["version"] != 1
        or receipt["same_input"] is not True
        or not isinstance(runs, list)
        or len(runs) != 2
    ):
        raise ValueError("Two runs of the same input required")
    for run in runs:
        if not isinstance(run, dict) or set(run) != FLAGS | COUNTS:
            raise ValueError("Incomplete run")
        if not all(run[f] is True for f in FLAGS):
            raise ValueError("A required check did not pass")
        if not all(type(run[k]) is int and run[k] > 0 for k in COUNTS):
            raise ValueError("Missing test counts")
    if runs[0] != runs[1]:
        raise ValueError("Inconsistent results")
    return {k: runs[0][k] for k in sorted(COUNTS)}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate keys")
    return obj


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        counts = validate(
            json.loads(args.receipt.read_bytes(), object_pairs_hook=unique)
        )
    except (ValueError, OSError, RecursionError):
        parser.error("Invalid receipt or incomplete isolation checks")
    print(json.dumps(counts))
