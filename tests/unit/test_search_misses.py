import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import search_misses

    return search_misses


def sample():
    return dict(
        documents={"private.py": ["key"] + ["z" * 75] * 120},
        terms=["key"],
        targets=[dict(path="private.py", change=[55, 56], scope=[1, 90])],
    )


def test_budget_and_scope(audit):
    r = sample()
    out = audit.analyze(r)
    assert out["1"]["stage"] == "hit"
    assert out["5"]["stage"] == "line"
    assert out["5"]["requests"] == ["expand_symbol"]
    _, modes = audit.replay(r["documents"], r["terms"])
    for k, mode in modes.items():
        (item,) = mode["excerpts"]
        assert (
            mode["characters"]
            == len("private.py L1\n" + item["text"] + "\n")
            <= 8000 // int(k)
        )
    r["targets"][0]["scope"] = [50, 60]
    assert audit.analyze(r)["5"]["stage"] == "symbol"
    del r["targets"][0]["scope"]
    assert audit.analyze(r)["5"]["stage"] == "unknown"


def test_ranking(audit):
    r = sample()
    r["documents"].update({str(i): ["key", "key"] for i in range(5)})
    r["documents"]["quiet"] = ["other"]
    r["targets"] += [dict(path=p, change=[0, 1]) for p in ("quiet", "absent", "0")]
    r["observations"] = {"5": ["wrong_subsystem", "missing_dependency"]}
    x = audit.analyze(r)["5"]
    assert x["stage"] == "hit" and x["changes"][0]["rank"] == 6
    assert [v["cause"] for v in x["changes"]] == [
        "below_cutoff",
        "no_terms",
        "unavailable",
        "hit",
    ]
    assert "trace_entrypoint" in x["requests"] and "follow_dependency" in x["requests"]
    assert audit.summarize([r])["1"]["observations"] == {}


def test_insertion_boundary(audit):
    r = sample()
    r["documents"]["private.py"] = ["key"]
    r["targets"] = [dict(path="private.py", change=[1, 1])]
    assert audit.analyze(r)["1"]["stage"] == "unknown"
    r["targets"][0]["change"] = [0, 0]
    assert audit.analyze(r)["1"]["stage"] == "hit"
    r["documents"]["private.py"] = ["key" * 3000]
    assert audit.analyze(r)["1"]["changes"][0]["cause"] == "oversized"


@pytest.mark.parametrize(
    "bad",
    [
        dict(terms=[]),
        dict(targets=[]),
        dict(documents={"x": ["x\n"]}),
        dict(observations={"5": ["raw"]}),
        dict(targets=[dict(path="x", change=[True, 2])]),
        dict(targets=[dict(path="x", change=[2, 3], scope=[0, 2])]),
    ],
)
def test_reject(audit, bad):
    with pytest.raises(ValueError):
        audit.analyze(sample() | bad)


def test_cli(audit, tmp_path):
    path = tmp_path / "in.json"

    def invoke(data):
        path.write_text(data, "utf8")
        return subprocess.run(
            [sys.executable, audit.__file__, path], capture_output=True
        )

    x = invoke(json.dumps([sample()]))
    assert x.returncode == 0 and b"private" not in x.stdout and not x.stderr
    assert json.loads(x.stdout)["1"]["tasks"] == {"hit": 1}
    bad = invoke('{"private":1,"private":2}')
    assert bad.returncode and not bad.stdout and b"private" not in bad.stderr
