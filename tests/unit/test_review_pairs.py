import hashlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def review(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import review_pairs

    return review_pairs


def test_read_after_compaction(review):
    raw = b"one\ntwo\nthree\n"
    version = {"p": hashlib.sha256(raw).hexdigest()}
    req = review.windows(
        {"p": ["one", "two", "three"], "z": ["none"]}, ["two"], radius=0
    )
    assert req == [("p", 1, 2)]
    old, counts = review.checkpoint(req, version, lambda _: raw)
    assert counts["reads"] == 1
    reused, counts = review.checkpoint(req, version, lambda _: pytest.fail(), old)
    assert old == reused and counts["reads"] == 0
    new = b"one\nchanged\nthree\n"
    two = {"p": hashlib.sha256(new).hexdigest()}
    fresh, counts = review.checkpoint(req, two, lambda _: new, old)
    assert counts["invalidated"] == 1 and fresh[req[0]][1] == "changed\n"
    with pytest.raises(ValueError):
        review.checkpoint(req, two, lambda _: raw, old)
    with pytest.raises(ValueError):
        review.checkpoint(req, {}, lambda _: raw, old)


def test_pairs(review):
    def arm(found, n):
        return dict(findings=found, complete=True, rereads=n, stale=0)

    bug = dict(
        id="bug", truth=["a", "b"], search=arm(["a", "b"], 2), reuse=arm(["b"], 0)
    )
    clean = dict(id="clean", truth=[], search=arm([], 2), reuse=arm(["extra"], 0))
    result = review.score(dict(version=1, pairs=[bug, clean]))
    assert result["worse_pairs"] == 2 and result["search"]["matched"] == 2
    assert result["reuse"]["missed"] == result["reuse"]["false_positives"] == 1
    assert "extra" not in json.dumps(result)
    for invalid in [
        [],
        [bug, bug],
        [bug | dict(truth=["a", "a"])],
        [bug | dict(search=bug["search"] | dict(complete=False))],
        [bug | dict(reuse=bug["reuse"] | dict(stale=True))],
    ]:
        with pytest.raises(ValueError):
            review.score(dict(version=1, pairs=invalid))


def test_controls(review):
    from review_controls import calibrate

    result = calibrate()
    assert result["worse_pairs"] == 0 and result["pairs"] == 4
    assert result["search"]["rereads"] == 4 and result["reuse"]["rereads"] == 2
    assert result["reuse"]["matched"] == 2 and result["reuse"]["false_positives"] == 0
    assert result["reuse"]["stale"] == 0
