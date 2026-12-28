"""Opt-in similarity on synthetic tool results only."""

import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from test_metrics import START
from test_regression import journal

from ai_black_box.analytics import Ledger
from ai_black_box.cli import main
from ai_black_box.report import render, sample


@pytest.fixture
def sandbox():
    with TemporaryDirectory() as tmp:
        yield Path(tmp)


def write_logs(root, a, b):
    (root / "src").mkdir()
    for owner, sequence in (("SECRET_main", a), ("SECRET_child", b)):
        path = journal(root, owner, None if owner == "SECRET_main" else "SECRET_main")
        events = [json.loads(line) for line in path.read_text("utf8").splitlines()][:3]
        events[2]["payload"]["root_turn_id"] = "SECRET_task"
        for i, (arg, out, name) in enumerate(sequence, 1):
            cid = f"SECRET_{owner}_{i}"
            ts = datetime.fromtimestamp((START + 1000 * i) / 1000, UTC).isoformat()
            for payload in [
                dict(type="function_call", name=name, arguments=arg, call_id=cid),
                dict(type="function_call_output", output=out, call_id=cid),
            ]:
                events.append(dict(type="response_item", timestamp=ts, payload=payload))
            events.append(
                dict(
                    type="token_usage_record",
                    timestamp=ts,
                    payload={**events[2]["payload"], "response_id": cid},
                )
            )
        path.write_text("".join(json.dumps(x) + "\n" for x in events), "utf8")


def tool(arg, out, name="SECRET_read"):
    return (json.dumps({"SECRET_arg": arg}), ("SECRET_output" + out) * 60, name)


@pytest.mark.parametrize(
    "other,req,result",
    [
        (tool("a", "b"), True, False),
        (tool("b", "a"), False, True),
        (tool("a", "a"), True, True),
        (tool("b", "b"), False, False),
        (tool("a", "a", "wait_agent"), None, None),
        (tool("a", "a", "write_stdin"), None, None),
        (("invalid", "short", "read"), None, None),
    ],
)
def test_local_comparison(sandbox, other, req, result):
    write_logs(sandbox, [tool("a", "a")], [other])

    def scan(**kw):
        return Ledger([sandbox], START, START + 10000, "UTC", **kw).report()[
            "delegation"
        ]

    assert scan() == scan(episodes=True)
    assert "similarity" not in scan()["episodes"][0]
    data = scan(similarity=True)
    e = data["episodes"][0]
    assert e["runs"][0]["similarity"] == [dict(requests=req, outputs=result)]
    assert e["similarity"]["requests"]["common"] == (None if req is None else int(req))
    assert e["similarity"]["waits"] == int(other[2] in ("wait_agent", "write_stdin"))
    assert "SECRET_" not in json.dumps(data)


def test_task_matches_are_not_a_series(sandbox):
    a, b = tool("a", "a"), tool("b", "b")
    write_logs(sandbox, [a, b], [b, a])
    book = Ledger([sandbox], START, START + 10000, "UTC", similarity=True)
    report = book.report()
    e = report["delegation"]["episodes"][0]
    for key in ("requests", "outputs"):
        assert e["similarity"][key] == dict(
            available=True, common=2, comparable=2, matched=0, longest=0
        )
    assert "SECRET_" not in render(report, False) + json.dumps(report)
    assert (
        report
        == Ledger([sandbox], START, START + 10000, "UTC", similarity=True).report()
    )


@pytest.mark.parametrize("lang,width", [("en", 360), ("ru", 1280)])
def test_similarity_demo(page, lang, width):
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / "test.html"
        assert main(["demo", "--similarity", "--out", str(target), "--lang", lang]) == 0
        page.set_viewport_size(dict(width=width, height=830))
        page.goto(target.as_uri())
        page.click("#delegation > summary")
        page.wait_for_selector("#pairSimilarity")
        assert "3 / 5 / 5" in page.inner_text("#pairSimilarity")
        assert (
            "Match" in page.inner_text(".fragmentSimilarity")
            if lang == "en"
            else "Совпадение" in page.inner_text(".fragmentSimilarity")
        )
        page.select_option("#delegationFragment", value="1")
        assert ("No match" if lang == "en" else "Нет совпадения") in page.inner_text(
            ".fragmentSimilarity"
        )
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.goto("about:blank")


def test_series():
    e = sample(similarity=True)["delegation"]["episodes"][0]
    assert e["similarity"]["requests"]["longest"] == 3
    assert e["similarity"]["outputs"]["longest"] == 3


def test_repeated_long_interval_cannot_create_series(sandbox):
    same = tool("a", "a")
    write_logs(sandbox, [same], [same, same])
    path = sandbox / "SECRET_main.jsonl"
    lines = path.read_text("utf8").splitlines()
    last = json.loads(lines[-1])
    last["timestamp"] = datetime.fromtimestamp((START + 2000) / 1000, UTC).isoformat()
    lines[-1] = json.dumps(last)
    path.write_text("\n".join(lines) + "\n", "utf8")
    report = Ledger([sandbox], START, START + 10000, "UTC", similarity=True).report()
    e = report["delegation"]["episodes"][0]
    assert e["similarity"]["requests"]["matched"] == 2
    assert e["similarity"]["requests"]["longest"] == 1


def test_separate_flags_and_no_private_fields(sandbox):
    item = tool("a", "a")
    write_logs(sandbox, [item], [item])

    def run(**kwargs):
        ledger = Ledger([sandbox], START, START + 10000, "UTC", **kwargs)
        report = ledger.report()
        return ledger, report

    plain, base = run()
    both, report = run(similarity=True, episodes=True)
    episodes, old = run(episodes=True)
    assert not plain._facts and not episodes._facts
    assert base == old and len(both.episode_keys()) == len(episodes.episode_keys()) == 2
    text = json.dumps(report) + render(
        report, False, episodes=True, episode_keys=both.episode_keys()
    )
    for secret in [
        both._similarity_key,
        *(v for entries in both._facts.values() for a, b, _ in entries for v in (a, b)),
    ]:
        assert secret.hex() not in text
    assert "SECRET_" not in text and "_indices" not in text
