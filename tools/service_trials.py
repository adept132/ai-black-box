"""Isolated opt-in CLI runs. Only --live starts paid sessions."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

import practical_tasks
import service_fixture as fixture
import service_grader as grader

PILOT = ("T01", "T02", "T03", "T09")
MAIN = tuple(f"T{i:02}" for i in range(1, 13))


FOLLOWUP = ("T07", "T12", "T06", "T08")


def schedule(phase):
    if phase == "calibration":
        return [("C01", 0, "A"), ("C02", 0, "A")]
    tasks = {"pilot": PILOT, "main": MAIN, "followup": FOLLOWUP}[phase]
    return [
        (task, rep, arm)
        for rep in range(1, 3 if phase == "pilot" else 4)
        for j, task in enumerate(tasks)
        for arm in ("AB" if (rep + j) % 2 else "BA")
    ]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_bytes(json.dumps(data, indent=2).encode())
    temp.replace(path)


def configured():
    config = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "config.toml"
    return tomllib.loads(config.read_text("utf8"))["model"]


def read_events(path):
    commands = chars = errors = 0
    for line in path.open("rb"):
        e = json.loads(line)
        if e["type"] == "error":
            errors += 1
        if e["type"] == "item.completed" and e["item"]["type"] == "command_execution":
            commands += 1
            chars += len(e["item"].get("aggregated_output") or "")
    return dict(
        commands=commands, chars=chars, errors=errors, usage=practical_tasks.usage(path)
    )


def instruction(phase, task, arm, advice, protocol=2):
    prompt = fixture.trial_prompt(task, protocol)
    if phase == "followup" and task == "T12":
        prompt += " State your verdict on the patch and explain the relevant boundary."
    return prompt + ("\n" + advice[task] if arm == "B" else "")


def one(folder, slot, plan, cli, settings, advice):
    task, repeat, arm = plan[slot]
    run = folder / f"{slot + 1:02}"
    run.mkdir()
    seed = repeat + {"main": 20, "followup": 40}.get(folder.name, 0)
    with TemporaryDirectory(prefix="parcel-") as tmp:
        root = Path(tmp) / "service"
        fixture.trial_files(root, task, seed)
        original = grader.manifest(root)
        prompt = instruction(folder.name, task, arm, advice)
        meta = dict(
            task=task,
            repeat=repeat,
            arm=arm,
            seed=seed,
            settings=settings,
            inputs=sha(json.dumps(original, sort_keys=True).encode()),
            instruction=sha(prompt.encode()),
        )
        if configured() != settings["model"]:
            raise ValueError("Model changed")
        save(run / "started.json", meta)
        start = time.monotonic()
        with (run / "events.jsonl").open("wb") as out, (run / "err").open("wb") as err:
            try:
                code = subprocess.run(
                    [
                        cli,
                        "exec",
                        "--ephemeral",
                        "--skip-git-repo-check",
                        "--no-subagents",
                        "--sandbox",
                        "workspace-write",
                        "-c",
                        'model_reasoning_effort="medium"',
                        "--json",
                        "-o",
                        run / "answer",
                        prompt,
                    ],
                    cwd=root,
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=err,
                    timeout=420,
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        meta.update(ms=round(1000 * (time.monotonic() - start)), exit=code, usage=None)
        try:
            meta.update(read_events(run / "events.jsonl"))
        except (ValueError, KeyError, TypeError, AttributeError):
            meta["invalid_events"] = True
        meta["infrastructure"] = bool(
            code or meta["usage"] is None or not (run / "answer").is_file()
        )
        if not meta["infrastructure"]:
            meta.update(
                grader.grade(root, task, original, (run / "answer").read_text("utf8"))
            )
        if meta.get("grader_error"):
            meta["infrastructure"] = True
        meta.setdefault("passed", False)
        save(run / "result.json", meta)
        print(
            folder.name,
            slot + 1,
            task,
            arm,
            code,
            meta["passed"],
            meta["ms"],
            flush=True,
        )
        return meta


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("phase", choices=("calibration", "pilot", "main", "followup"))
    p.add_argument("--cli", type=Path)
    p.add_argument("--live", action="store_true")
    args = p.parse_args()
    plan = schedule(args.phase)
    if not args.live:
        print(json.dumps(plan))
        return
    if not args.cli:
        p.error("A CLI executable is required")
    cli = args.cli.resolve(strict=True)
    settings = dict(
        cli=sha(cli.read_bytes()), model=configured(), effort="medium", protocol=2
    )
    folder = args.root.absolute() / args.phase
    advice = {}
    if args.phase != "calibration":
        from service_analysis import ADVICE, authorize

        if args.phase != "followup":
            authorize(folder.parent, args.phase, settings)
        advice = ADVICE
    folder.mkdir(parents=True, exist_ok=False)
    save(folder / "plan.json", dict(plan=plan, settings=settings, advice=advice))
    if args.phase == "calibration":
        for i in range(2):
            one(folder, i, plan, cli, settings, advice)
        return

    # Do not overlap two attempts of the same pair.
    def pair(i):
        return [one(folder, j, plan, cli, settings, advice) for j in (i, i + 1)]

    width = {"pilot": 2, "main": 3, "followup": 4}[args.phase]
    with ThreadPoolExecutor(width) as pool:
        for start in range(0, len(plan), 2 * width):
            results = list(
                pool.map(pair, range(start, min(len(plan), start + 2 * width), 2))
            )
            if all(r["infrastructure"] for rows in results for r in rows):
                sys.exit("Infrastructure unavailable. Preserving attempts.")


if __name__ == "__main__":
    main()
