"""Paired read-only experiments. Only --live starts model sessions."""

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import practical_tasks as tasks

TIPS = {
    "T09": "Filter locally for the requested events before reading any large output. Aggregate locally and show only relevant rows. Expand only to verify.",
    "T03": "Locate relevant symbols with a targeted search first. Read only the matching definitions and call sites, expanding as needed to verify.",
    "T11": "Keep the handoff short. Give one compact sentence with only the essential symbol evidence, without code excerpts or reasoning history.",
}
PLAN = [
    (task, repeat, arm)
    for repeat in (1, 2)
    for task in TIPS
    for arm in ("AB" if repeat == 1 else "BA")
]


def setup(folder, task, arm):
    if task not in TIPS or arm not in ("A", "B"):
        raise ValueError("Unknown task or arm")
    prompt = tasks.prepare(folder, task)
    if task == "T11":
        prompt = prompt.replace(
            "Return only a JSON array, no markdown. ",
            "You are a separate research worker reporting to a coordinator. ",
        ) + (
            ' Return only a JSON object with "answer" holding that array and "handoff" holding a text summary that names the four relevant symbols and their relationships. No markdown.'
        )
        (folder / "TASK.txt").write_bytes(prompt.encode())
    return prompt if arm == "A" else prompt + " " + TIPS[task]


def answer_grade(task, raw):
    if task != "T11":
        return tasks.grade(task, raw), None
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError):
        return False, None
    if not isinstance(value, dict) or not isinstance(value.get("handoff"), str):
        return False, None
    handoff = value["handoff"].strip()
    correct = tasks.grade(task, json.dumps(value.get("answer")))
    return bool(correct and handoff), len(handoff)


def diagnostics(path):
    chars = commands = errors = 0
    with path.open("rb") as events:
        for line in events:
            event = json.loads(line)
            if event["type"] == "error":
                errors += 1
            if event["type"] != "item.completed":
                continue
            item = event["item"]
            if item["type"] == "command_execution":
                commands += 1
                chars += len(item.get("aggregated_output") or "")
    return dict(command_chars=chars, commands=commands, retries_or_errors=errors)


def inspect_run(root, order, *, plan=PLAN, prepare=setup):
    task, repeat, arm = plan[order - 1]
    run = root / f"{order:02}"
    result = dict(
        order=order, task=task, repeat=repeat, arm=arm, passed=False, usage=None
    )
    if not (run / "meta.json").is_file():
        return dict(result, reason="missing"), None
    try:
        meta = json.loads((run / "meta.json").read_bytes())
        if any(meta[k] != result[k] for k in ("order", "task", "repeat", "arm")):
            return dict(result, reason="order"), None
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "case"
            prompt = prepare(folder, task, arm)
            sha = tasks.fingerprint(folder)
        if (
            meta["inputs"] != sha
            or tasks.fingerprint(run / "case") != sha
            or meta["prompt"] != hashlib.sha256(prompt.encode()).hexdigest()
        ):
            return dict(result, reason="changed_inputs"), None
        if type(meta["ms"]) is not int or meta["ms"] < 0:
            raise ValueError
        settings = tuple(meta[k] for k in ("model", "effort", "cli"))
        if not all(isinstance(v, str) and v for v in settings):
            raise ValueError
        result.update(ms=meta["ms"], inputs=sha)
        if meta["exit"] != 0:
            return dict(
                result, reason="timeout" if meta["exit"] == 124 else "cli_failed"
            ), settings
        events = run / "events.jsonl"
        result.update(diagnostics(events), usage=tasks.usage(events))
        if result["usage"] is None:
            return dict(result, reason="incomplete"), settings
        raw = (run / "answer").read_bytes()
        correct, size = answer_grade(task, raw)
        result.update(
            passed=correct,
            handoff_chars=size,
            answer_chars=len(raw.decode("utf8").strip()),
        )
        return dict(result, reason=None if correct else "wrong_answer"), settings
    except (OSError, ValueError, KeyError, TypeError, RecursionError, AttributeError):
        return dict(result, reason="invalid"), None


def report(root):
    checked = [inspect_run(root, i) for i in range(1, len(PLAN) + 1)]
    results = [row for row, _ in checked]
    pairs = []
    for i in range(0, len(checked), 2):
        (a, sa), (b, sb) = sorted(checked[i : i + 2], key=lambda x: x[0]["arm"])
        reason = None
        if not a["passed"] or not b["passed"]:
            reason = "failed_attempt"
        elif sa != sb:
            reason = "settings"
        pair = dict(task=a["task"], repeat=a["repeat"], reason=reason)
        if reason is None:
            pair["delta_b_minus_a"] = {
                k: b["usage"][k] - a["usage"][k] for k in a["usage"]
            }
            for k in (
                "ms",
                "commands",
                "command_chars",
                "answer_chars",
                "handoff_chars",
            ):
                if a[k] is not None:
                    pair["delta_b_minus_a"][k] = b[k] - a[k]
        pairs.append(pair)
    uniform = len({settings for _, settings in checked if settings}) == 1
    return dict(
        attempts=results,
        pairs=pairs,
        uniform_settings=uniform,
        comparable=sum(p["reason"] is None for p in pairs),
        savings=None,
    )


def run_live(root, cli, model, *, plan=PLAN, prepare=setup):
    """Run only once into a new folder. Keep all transcripts local."""
    cli = cli.resolve(strict=True)
    binary = hashlib.sha256(cli.read_bytes()).hexdigest()
    root.mkdir(parents=True, exist_ok=False)
    for i, (task, repeat, arm) in enumerate(plan, 1):
        run = root / f"{i:02}"
        run.mkdir()
        folder = run / "case"
        prompt = prepare(folder, task, arm)
        meta = dict(
            order=i,
            task=task,
            repeat=repeat,
            arm=arm,
            model=model,
            effort="medium",
            cli=binary,
            inputs=tasks.fingerprint(folder),
            prompt=hashlib.sha256(prompt.encode()).hexdigest(),
        )
        start = time.perf_counter()
        with (run / "events.jsonl").open("wb") as out, (run / "err").open("wb") as err:
            try:
                code = subprocess.run(
                    [
                        cli,
                        "exec",
                        "--ephemeral",
                        "--skip-git-repo-check",
                        "--sandbox",
                        "read-only",
                        "-m",
                        model,
                        "-c",
                        'model_reasoning_effort="medium"',
                        "--json",
                        "-o",
                        run / "answer",
                        prompt,
                    ],
                    cwd=folder,
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=err,
                    timeout=240,
                ).returncode
            except subprocess.TimeoutExpired:
                code = 124
        meta.update(exit=code, ms=round((time.perf_counter() - start) * 1000))
        (run / "meta.json").write_text(json.dumps(meta), encoding="utf8")
        if code and i == 1:
            break


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument(
        "--live", action="store_true", help="Starts up to 12 billable Codex sessions"
    )
    parser.add_argument("--cli", type=Path, help="Absolute path to Codex executable")
    parser.add_argument("--model")
    args = parser.parse_args()
    root = args.root.absolute()
    if args.live:
        if not args.cli or not args.model:
            parser.error("Live runs require --cli and --model")
        try:
            run_live(root, args.cli, args.model)
        except OSError:
            parser.error("Check executable and use a fresh writable directory")
    result = report(root)
    print(json.dumps(result, indent=2))
    return (
        0
        if result["uniform_settings"] and result["comparable"] == len(PLAN) // 2
        else 3
    )


if __name__ == "__main__":
    raise SystemExit(main())
