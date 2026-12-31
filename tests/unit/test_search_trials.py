import json
from pathlib import Path

import pytest


@pytest.fixture
def tools(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import retrieval_controls as r
    import search_trials as s

    return r, s


def rows(policy="fixed"):
    return [
        dict(
            task="private",
            session="secret" + m + policy,
            mode=m,
            source="synthetic",
            policy=policy,
            model="m",
            grader="g",
            settings="p",
            snapshot="x",
            repeat="1",
            status="graded",
            passed=1,
            tests=1,
            ms=10,
            input=30,
            cached=20,
            output=5,
            calls=0,
            chars=0,
            errors=0,
        )
        for m in "ABCDFG"
    ]


def test_controls(tools):
    r, _ = tools
    docs = {"a": ["file"], "b": ["file", "readFile"], "c": ["other"]}
    assert r.scan(docs, ["file", "read"])[0] == ("a", 0)
    ranked = r.scan(docs, ["file", "read"], True)
    assert ranked[0] == ("b", 1)
    for cls in (r.FullText, r.Symbols):
        idx = cls(docs)
        hits = idx.search(["read"])
        assert hits[0][0] == "b"
        assert r.merge(ranked, hits)[0] == ("b", 1)
        idx.replace("b", ["newValue"])
        assert not idx.search(["read"])
        assert idx.search(["value"])[0][0] == "b"
    assert not r.excerpts(docs, ranked, 1)
    assert sum(len(x[3]) for x in r.excerpts(docs, ranked, 15)) <= 15


def test_policy_and_privacy(tools):
    _, s = tools
    a, b = rows(), rows("optional")
    b[1].update(calls=1, passed=0)
    a[2].update(input=25)
    out = s.compare(a + b)
    assert "secret" not in json.dumps(out) and "private" not in json.dumps(out)
    assert out["synthetic_optional"]["paired"]["AB"]["lost"] == 1
    assert out["synthetic_fixed"]["paired"]["AC"]["input"] == -5
    assert out["synthetic_optional"]["totals"]["A"]["used"] == 0
    b[1]["errors"] = 1
    denied = s.compare(b)["synthetic_optional"]
    assert denied["infra"] == denied["excluded"] == 1 and not denied["totals"]


def test_coverage(tools):
    _, s = tools
    a = rows()
    assert s.compare(a[:-1])["synthetic_fixed"]["excluded"] == 1
    a[0].update(status="infra")
    assert not s.compare(a)["synthetic_fixed"]["totals"]
    a[0].update(status="invalid_edit")
    assert not s.compare(a)["synthetic_fixed"]["totals"]["A"]["accepted"]


@pytest.mark.parametrize(
    "bad",
    [
        dict(mode="B"),
        dict(snapshot="y"),
        dict(model="v"),
        dict(calls=1),
        dict(cached=31),
        dict(tests=2),
        dict(ms=False),
        dict(chars=8001),
        dict(session="secretBfixed"),
    ],
)
def test_bad(tools, bad):
    _, s = tools
    a = rows()
    a[0].update(bad)
    with pytest.raises(ValueError):
        s.compare(a)


def test_measure_updates(tools):
    import benchmark_retrieval as b

    sample = {"docs": {"private.py": "def cold_start(): pass"}, "terms": ["cold"]}
    result = b.benchmark(sample)
    assert set(result) == set("ABFIGJ")
    assert all(result[m]["fresh"] for m in "FIGJ")
    assert "private" not in json.dumps(result)
    for docs in ({}, {"x.txt": "x"}, {"x.py": "abbprobe"}):
        with pytest.raises(ValueError):
            b.benchmark(dict(sample, docs=docs))
