import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def scorer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import fresh_trials

    return fresh_trials


def grade(ok):
    return dict(
        status="pass" if ok else "fail",
        code=int(not ok),
        skipped=0,
        errors=0,
        passed=1 + int(ok),
        failed=[] if ok else ["a" * 24],
        cases="c" * 24,
        diagnostic=[],
    )


def example(n=20):
    plan = []
    trials = []
    for i in range(n):
        common = dict(
            task=f"private{i}",
            snapshot="s",
            model="m",
            settings="effort",
            brief="b",
            query="q",
            log="log",
        )
        sources = {"A": "five", "B": "adaptive"}
        plan.append(
            dict(common, sources=sources, status="eligible", chars=dict(A=40, B=40))
        )
        runs = []
        for j, m in enumerate("BAAB" if i % 2 else "ABBA"):
            runs.append(
                dict(
                    {k: v for k, v in common.items() if k != "task"},
                    session=f"private{i}-{j}",
                    mode=m,
                    status="graded",
                    result=grade(m == "B" or i < 5),
                    ms=10,
                    usage=dict(input=100 if m == "A" else 90, cached=50, output=8),
                    cap=4000,
                    source=sources[m],
                    chars=40,
                )
            )
        trials.append(
            dict(
                common,
                sources=sources,
                base=grade(False),
                reference=grade(True),
                runs=runs,
            )
        )
    return dict(prior=["old"], limit=80, plan=plan, trials=trials)


def test_exact_task_test(scorer):
    assert scorer.sign_flip([2, 2, 2, 2, 2]) == 1 / 16
    assert scorer.sign_flip([-1, 1]) == 1
    out = scorer.score(example())
    assert "private" not in json.dumps(out)
    assert out["criteria"] == {"quality": True, "savings": True}
    assert not out["quality_signal"] and not out["savings_signal"]
    assert out["provenance"]["stage"] == "unverified"
    assert out["matched_tasks"] == 5
    assert out["paired"]["A"]["accepted"] == 10
    assert out["paired"]["B"]["accepted"] == 40


def test_short_panel(scorer):
    out = scorer.score(example(19))
    assert not out["quality_signal"] and not out["savings_signal"]


def test_no_eligible(scorer):
    data = example(1)
    data["plan"][0]["status"] = "no_contrast"
    data["trials"] = []
    assert scorer.score(data)["attempts"] == 0


def test_infra_and_empty(scorer):
    data = example()
    rows = data["trials"][0]["runs"]
    rows[1].update(status="infra", result=None)
    rows[2].update(status="empty", result=None)
    out = scorer.score(data)
    assert not out["quality_signal"] and not out["savings_signal"]
    assert out["pairs"]["excluded"] == out["pairs"]["lost"] == 1
    assert out["all_runs"]["B"]["input"] == 3600
    assert out["paired"]["B"]["empty"] == 1


def test_more_output_and_regressions(scorer):
    data = example()
    data["trials"][7]["runs"][0]["usage"]["output"] += 1
    assert not scorer.score(data)["criteria"]["savings"]
    data["trials"][7]["runs"][0]["result"] = dict(grade(False), failed=["b" * 24])
    assert not scorer.score(data)["criteria"]["quality"]


@pytest.mark.parametrize(
    "change",
    [
        dict(mode="A"),
        dict(session="private0-0"),
        dict(log="other"),
        dict(query="other"),
        dict(snapshot="other"),
        dict(source="other"),
        dict(model="other"),
        dict(chars=4001),
        dict(cap=4001),
        dict(chars=False),
        dict(result=dict(grade(True), passed=3)),
    ],
)
def test_invalid(scorer, change):
    data = example(1)
    data["trials"][0]["runs"][1].update(change)
    with pytest.raises(ValueError):
        scorer.score(data)


def test_reuse_or_selection(scorer):
    data = example(2)
    data["trials"].reverse()
    with pytest.raises(ValueError):
        scorer.score(data)
    data["trials"].reverse()
    data["prior"].append("private1")
    with pytest.raises(ValueError):
        scorer.score(data)


def test_cli_rejects_duplicate_keys(scorer, tmp_path):
    path = tmp_path / "input"
    path.write_text('{"private":0,"private":1}')
    result = subprocess.run(
        [sys.executable, scorer.__file__, path], capture_output=True
    )
    assert (
        result.returncode == 2 and not result.stdout and b"private" not in result.stderr
    )


def frozen(tmp_path, stage="independent", n=20):
    data = example(n)
    inputs = tmp_path / "inputs"
    controls = []
    for i, (plan, t) in enumerate(zip(data["plan"], data["trials"], strict=True), 1):
        folder = inputs / f"{i:03d}"
        folder.mkdir(parents=True)
        controls.append(dict(base=t["base"], reference=t["reference"]))
        for field in ("snapshot", "brief", "log", "query", "A", "B"):
            content = (f"{field}{i}").ljust(40, "ж").encode()
            (folder / field).write_bytes(content)
            digest = hashlib.sha256(content).hexdigest()
            if field in ("A", "B"):
                plan["sources"][field] = digest
            else:
                plan[field] = t[field] = digest
            for r in t["runs"]:
                if field == r["mode"]:
                    r["source"] = digest
                elif field not in ("A", "B"):
                    r[field] = digest
    protocol = tmp_path / "private.json"
    spec = {k: v for k, v in data.items() if k != "trials"}
    protocol.write_text(
        json.dumps(dict(spec, controls=controls, stage=stage)), encoding="utf8"
    )
    return data, dict(
        protocol=protocol,
        inputs=inputs,
        pin=hashlib.sha256(protocol.read_bytes()).hexdigest(),
    )


def test_independent_import(scorer, tmp_path):
    data, opts = frozen(tmp_path)
    out = scorer.score(data, **opts)
    assert out["quality_signal"] and out["savings_signal"]
    assert "private" not in json.dumps(out) and opts["pin"] not in json.dumps(out)
    data["trials"][0]["runs"][1].update(status="infra", result=None)
    out = scorer.score(data, **opts)
    assert out["provenance"]["incomplete"] and not out["quality_signal"]


def test_calibration_and_negative(scorer, tmp_path):
    data, opts = frozen(tmp_path, "calibration")
    out = scorer.score(data, **opts)
    assert out["provenance"]["stage"] == "calibration" and all(out["criteria"].values())
    assert not out["quality_signal"] and not out["savings_signal"]
    for trial in data["trials"]:
        for run in trial["runs"]:
            run["result"] = grade(run["mode"] == "A")
            run["usage"]["output"] += int(run["mode"] == "B")
    out = scorer.score(data, **opts)
    assert out["provenance"]["negative"] == ["quality", "usage"]
    assert not any(out["criteria"].values())


def test_coordinated_replacement(scorer, tmp_path):
    data, opts = frozen(tmp_path)
    altered = "f" * 64
    data["plan"][0]["sources"]["A"] = altered
    t = data["trials"][0]
    t["sources"]["A"] = altered
    for r in t["runs"]:
        if r["mode"] == "A":
            r["source"] = altered
    data["pin"] = opts["pin"]
    out = scorer.score(data)
    assert out["criteria"]["quality"] and not out["quality_signal"]
    with pytest.raises(ValueError):
        scorer.score(data, **opts)


def test_protocol_cannot_be_replaced_with_receipt(scorer, tmp_path):
    data, opts = frozen(tmp_path, "calibration", n=1)
    changed = opts["protocol"].read_bytes().replace(b"calibration", b"independent")
    opts["protocol"].write_bytes(changed)
    data["stage"] = "independent"
    data["pin"] = hashlib.sha256(changed).hexdigest()
    with pytest.raises(ValueError):
        scorer.score(data, **opts)
    assert scorer.score(data)["provenance"]["stage"] == "unverified"


def test_full_negative_panel(scorer, tmp_path):
    data, opts = frozen(tmp_path)
    for trial in data["trials"]:
        for run in trial["runs"]:
            run["result"] = grade(run["mode"] == "A")
    result = scorer.score(data, **opts)
    assert result["provenance"] == dict(
        stage="independent", inputs_matched=True, incomplete=False, negative=["quality"]
    )
    assert not result["quality_signal"] and not result["savings_signal"]


@pytest.mark.parametrize("field", ["brief", "snapshot", "query", "log", "A", "B"])
def test_input_changes(scorer, tmp_path, field):
    data, opts = frozen(tmp_path, n=1)
    (opts["inputs"] / "001" / field).write_bytes(b"x" * 40)
    with pytest.raises(ValueError):
        scorer.score(data, **opts)


def test_cli_freeze_and_import(scorer, tmp_path):
    data, opts = frozen(tmp_path, n=1)
    receipt = tmp_path / "runs.json"
    receipt.write_text(json.dumps(data))
    cmd = [
        sys.executable,
        scorer.__file__,
        "--protocol",
        opts["protocol"],
        "--inputs",
        opts["inputs"],
    ]
    pin = subprocess.check_output([*cmd, "--freeze"]).decode().strip()
    assert pin == opts["pin"]
    result = json.loads(subprocess.check_output([*cmd, receipt, "--pin", pin]))
    assert result["provenance"]["inputs_matched"] and result["provenance"]["incomplete"]
    data["trials"][0]["base"]["diagnostic"] = ["private"]
    receipt.write_text(json.dumps(data))
    for args in [[], ["--pin", pin], ["--pin", "x"]]:
        proc = subprocess.run([*cmd, receipt, *args], capture_output=True)
        assert (
            proc.returncode == 2 and not proc.stdout and b"private" not in proc.stderr
        )
