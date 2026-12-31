"""Verify a local historical task set without exporting sources or identifiers."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path, PurePosixPath


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


def require(flag):
    if not flag:
        raise ValueError("Invalid historical task set")


def safe(path):
    p = PurePosixPath(path)
    return (
        bool(p.parts)
        and not p.is_absolute()
        and str(p) == path
        and not set(path) & set("\\:\0")
        and not {x.lower() for x in p.parts}
        & {"..", ".git", ".env", "credentials.json"}
    )


def verify(folder, grader, expected):
    raw = (folder / "suite.json").read_bytes()
    require(digest(raw) == expected)
    suite = json.loads(raw)
    require(
        suite["protocol"] == 1
        and suite["network"] is False
        and suite["minutes"] > 0
        and suite["runtime"]
        and suite["runtime_manifest"]
    )
    jobs = suite["jobs"]
    require(50 <= len(jobs) <= 100)
    ids = set()
    changes = set()
    signatures = set()
    answers = set()
    prompts = set()
    profiles = set()
    split = Counter()
    checked = set()
    hidden = set()
    training = set()
    for job in jobs:
        tid = job["task"]
        require(re.fullmatch(r"T[0-9]{3}", tid) and tid not in ids)
        ids.add(tid)
        group = job["group"]
        require(group in ("development", "holdout"))
        split[group] += 1
        prompt = " ".join(job["prompt"].casefold().split())
        require(prompt and prompt not in prompts)
        prompts.add(prompt)
        data = (grader / (tid + ".json")).read_bytes()
        require(digest(data) == job["grader_hash"])
        answer = json.loads(data)
        require(answer["task"] == tid and answer["answer"] not in answers)
        answers.add(answer["answer"])
        require(
            all(
                re.fullmatch("[a-f0-9]{40}", x) and x[:8] not in prompt
                for x in (answer["answer"], job["base"])
            )
        )
        patch = answer["changes"]
        require(answer["tests"] and set(answer["tests"]) < set(patch))
        paths = {(job["component"], p.casefold()) for p in patch}
        require(len(paths) == len(patch) and not paths & changes)
        changes.update(paths)
        signature = tuple(sorted(patch.values()))
        require(signature not in signatures)
        signatures.add(signature)
        files = job["files"]
        require(
            len(files) == len({p.casefold() for p in files})
            and all(safe(p) for p in files)
        )
        require(set(patch) - set(answer["tests"]) <= files.keys())
        require(not set(signature) & set(files.values()))
        if group == "holdout":
            hidden.update(signature)
        else:
            training.update(files.values())
        deps = job["deps"]
        require(
            deps
            and deps.items() <= files.items()
            and job["profile"] == digest(encode(deps))
        )
        profiles.add(job["profile"])
        for key in set(files.values()) - checked:
            require(re.fullmatch("[a-f0-9]{64}", key))
            path = folder / "objects" / key
            require(
                path.resolve().parent == (folder / "objects").resolve()
                and digest(path.read_bytes()) == key
            )
            checked.add(key)
    require(not hidden & training and not answers & {job["base"] for job in jobs})
    require(split["development"] and split["holdout"])
    require(
        max(j["month"] for j in jobs if j["group"] == "development")
        < min(j["month"] for j in jobs if j["group"] == "holdout")
    )
    return dict(
        tasks=len(ids),
        development=split["development"],
        holdout=split["holdout"],
        profiles=len(profiles),
        objects=len(checked),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("grader", type=Path)
    parser.add_argument("expected")
    args = parser.parse_args()
    try:
        print(json.dumps(verify(args.folder, args.grader, args.expected)))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        parser.error("Invalid local task set")
