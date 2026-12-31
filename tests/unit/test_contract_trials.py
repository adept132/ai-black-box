import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def score(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import contract_trials

    return contract_trials


def grade(*failed):
    return dict(
        status="fail" if failed else "pass",
        code=int(bool(failed)),
        skipped=0,
        errors=0,
        passed=3 - len(failed),
        failed=[k * 24 for k in failed],
        cases="c" * 24,
        diagnostic=[],
    )


def example(name="private", origin="reference"):
    common = dict(snapshot="s", brief="b", model="m", settings="x", search="fixed")
    rows = [
        dict(
            **common,
            mode=m,
            contract="k" if m == "B" else None,
            session=name + str(i),
            status="graded",
            ms=30,
            usage=dict(input=30, cached=10, output=5),
            result=g,
        )
        for i, (m, g) in enumerate(
            zip("ABBA", [grade("a"), grade(), grade("c"), grade()], strict=True)
        )
    ]
    return dict(
        **common,
        task=name,
        contract="k",
        origin=origin,
        base=grade("a", "b"),
        reference=grade(),
        runs=rows,
    )


def test_pairs(score):
    result = score.summarize([example(), example("another", "owner")])
    assert set(result) == {"reference", "owner"}
    g = result["reference"]
    assert g["by_order"]["AB"]["gained"] == g["by_order"]["BA"]["lost"] == 1
    assert g["A"]["partial"] == g["B"]["regressed"] == 1
    assert g["B"]["partial"] == 0 and g["A"]["uncached"] == 40
    assert "private" not in json.dumps(result)


def test_invalid_and_infra(score):
    t = example()
    t["runs"][0].update(status="invalid_edit", result=None)
    t["runs"][2].update(status="infra", result=None, usage=None)
    g = score.summarize([t])["reference"]
    assert g["pairs"]["excluded"] == g["pairs"]["gained"] == 1
    assert g["A"]["invalid"] == g["B"]["missing_usage"] == 1
    assert g["A"]["input"] == 60


@pytest.mark.parametrize(
    "bad",
    [
        dict(search="drift"),
        dict(mode="A"),
        dict(contract=None),
        dict(settings="drift"),
        dict(session="private0"),
        dict(result=grade() | dict(skipped=1)),
        dict(result=grade() | dict(cases="d" * 24)),
        dict(usage=dict(input=1, cached=2, output=1)),
    ],
)
def test_reject(score, bad):
    t = example()
    t["runs"][1].update(bad)
    with pytest.raises(ValueError):
        score.summarize([t])


def test_cli(score, tmp_path):
    path = tmp_path / "sample.json"
    path.write_text(json.dumps([example()]), "utf8")
    result = subprocess.run(
        [sys.executable, score.__file__, path], capture_output=True, check=True
    )
    assert not result.stderr and b"private" not in result.stdout
    assert json.loads(result.stdout)["reference"]["tasks"] == 1
