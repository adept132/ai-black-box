from pathlib import Path

import pytest


def test_isolation_receipt(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import lab_acceptance as lab

    run = dict.fromkeys(lab.FLAGS, True) | dict(client_passed=2, server_passed=3)

    def pair(**changes):
        return dict(version=1, same_input=True, runs=[run, run | changes])

    assert lab.validate(pair()) == dict(client_passed=2, server_passed=3)
    for key in lab.FLAGS:
        for value in (False, None, 1, "yes"):
            with pytest.raises(ValueError):
                lab.validate(pair(**{key: value}))
    for r in (
        pair(client_passed=True),
        pair(server_passed=0),
        pair(server_passed=5),
        pair(path="private"),
        pair() | dict(same_input=False),
        pair() | dict(runs=[run]),
    ):
        with pytest.raises(ValueError):
            lab.validate(r)
    with pytest.raises(ValueError):
        lab.unique([("runs", []), ("runs", [])])
