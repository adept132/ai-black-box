import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def bench(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[2] / "tools"))
    import budget_comparison

    return budget_comparison


def case():
    return dict(
        task="private",
        documents={
            "secret.py": ["def amount():"]
            + ["    # detail" + str(i) for i in range(500)]
        },
        terms=["amount"],
        targets=[dict(path="secret.py", change=[45, 46])],
    )


def test_matrix(bench):
    result = bench.experiment([case()])
    assert len(result["rows"]) == 20 and result["tasks"] == 1
    for r in result["rows"]:
        assert r["max_chars"] <= r["cap"] and not r["repeats"]
        assert sum(x["chars"] for x in r["steps"]) == r["chars"]
        assert sum(x["first_hits"] for x in r["steps"]) == r["hits"]
        assert sum(x["new_regions"] for x in r["steps"]) == r["regions"]
    assert "private" not in json.dumps(result)
    assert result["choice"] is None


def test_redistribution(bench):
    x = case()
    traces = bench.sweep(x["documents"], x["terms"])
    two, three, four = traces[2:5]
    assert (
        two["steps"][0]["chars"]
        > three["steps"][0]["chars"]
        > four["steps"][0]["chars"]
    )
    assert two["steps"][-1]["end"] > four["steps"][1]["end"]
    assert [len(r["steps"]) for r in (two, three, four)] == [2, 3, 4]


def test_choice(bench):
    rows = {
        (c, m): dict(hits=2, chars=1400, mode=m)
        for c in bench.CAPS
        for m in bench.MODES
    }
    assert bench.choose(rows) is None
    rows[4000, "adaptive4"]["hits"] = 3
    rows[6000, "adaptive2"]["hits"] = 3
    assert bench.choose(rows) == dict(cap=4000, mode="adaptive4", control="single")
    rows[4000, "five"]["hits"] = 3
    assert bench.choose(rows)["cap"] == 6000
    rows[6000, "adaptive3"].update(hits=3, chars=1300)
    assert bench.choose(rows)["mode"] == "adaptive3"
    rows[6000, "adaptive2"]["chars"] = 1300
    assert bench.choose(rows)["mode"] == "adaptive2"


def test_pairs(bench):
    x = case()
    x["targets"].append(dict(path="secret.py", change=[0, 0]))
    results = bench.experiment([x])
    five = results["rows"][1]
    assert five["versus"]["single"]["regions"] == dict(gained=0, lost=1)
    assert five["versus"]["single"]["tasks"] == dict(gained=0, lost=0)
    assert bench.changes({"old", "same"}, {"new", "same"}) == dict(gained=1, lost=1)


@pytest.mark.parametrize(
    "error",
    [
        "missing",
        "duplicate",
        "overlap",
        "overrun",
        "repeated",
        "nan",
        "negative",
        "task",
    ],
)
def test_invalid(bench, error):
    x = case()
    t = x["traces"] = bench.sweep(x["documents"], x["terms"])
    if error == "missing":
        t.pop()
    if error == "duplicate":
        t.append(t[0])
    if error == "overlap":
        t[2]["steps"][1]["start"] = 0
    if error == "overrun":
        t[0]["chars"] = 2001
    if error == "repeated":
        t[0]["repeats"] = 1
    if error == "nan":
        t[0]["ms"] = float("nan")
    if error == "negative":
        x["targets"][0]["change"] = [-1, 0]
    with pytest.raises(ValueError):
        bench.compare([x, x] if error == "task" else [x])


def test_empty(bench):
    result = bench.experiment([case() | dict(terms=["missing"])])
    assert result["choice"] is None and all(not x["steps"] for x in result["rows"])


def test_cli(bench, tmp_path):
    p = tmp_path / "input.json"

    def run(text):
        p.write_text(text, "utf8")
        return subprocess.run([sys.executable, bench.__file__, p], capture_output=True)

    a = run(json.dumps([case()]))
    assert (
        not a.returncode
        and not a.stderr
        and b"secret" not in a.stdout
        and b"private" not in a.stdout
    )
    b = run('{"private":1,"private":2}')
    assert b.returncode and not b.stdout and b"private" not in b.stderr


@pytest.mark.parametrize("value", [1, 5, True, 2.0])
def test_depth_bounds(bench, value):
    from context_reader import Context

    with pytest.raises(ValueError):
        Context(case()["documents"], ["amount"], depth=value)


def test_depth_cli(bench, tmp_path):
    src = case()
    p = tmp_path / "snapshot.json"
    p.write_text(
        json.dumps(
            dict(documents=src["documents"], terms=src["terms"], budget=4000, depth=2)
        ),
        "utf8",
    )
    exe = Path(bench.__file__).with_name("context_reader.py")
    result = json.loads(subprocess.check_output([sys.executable, exe, p]))
    assert result["attempts"] == 2 and result["characters"] <= 4000
