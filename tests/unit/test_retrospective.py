import json
import sqlite3
from pathlib import Path

import pytest
import zstandard


def test_project_tree(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import retrospective as retro

    home = tmp_path
    folder = home / "sessions"
    folder.mkdir()
    project = home / "private"
    with sqlite3.connect(home / "state_5.sqlite") as db:
        db.execute(
            "create table threads(id,rollout_path,cwd,source,created_at,tokens_used)"
        )
        db.execute("create table thread_spawn_edges(parent_thread_id,child_thread_id)")
        db.execute("insert into thread_spawn_edges values ('p','c')")
        for i in ("p", "c", "other", "missing", "guardian"):
            path = folder / (i + ".jsonl")
            db.execute(
                "insert into threads values (?,?,?,?,?,?)",
                (
                    i,
                    str(path),
                    str(home if i in ("c", "other") else project),
                    "guardian" if i == "guardian" else "cli",
                    100,
                    14,
                ),
            )
            if i == "missing":
                continue

            def event(t, **kw):
                return {"type": "event_msg", "payload": {"type": t, **kw}}

            info = dict(
                total_token_usage=dict(
                    input_tokens=12, cached_input_tokens=8, output_tokens=2
                ),
                last_token_usage=dict(
                    input_tokens=12, cached_input_tokens=8, output_tokens=2
                ),
            )
            events = [
                dict(type="session_meta", payload=dict(id=i)),
                event("task_started", turn_id=i, root_turn_id="p" if i == "c" else i),
                event(
                    "custom_tool_call",
                    name="exec",
                    input="Get-Content private",
                    call_id="k",
                ),
                event(
                    "custom_tool_call_output",
                    call_id="k",
                    output=[dict(text="X" * 11000)],
                ),
                event("token_count", info=info),
                event("token_count", info=info),
                event("task_complete"),
            ]
            raw = b"".join(json.dumps(e).encode() + b"\n" for e in events)
            if i == "c":
                Path(str(path) + ".zst").write_bytes(
                    zstandard.ZstdCompressor().compress(raw)
                )
            else:
                path.write_bytes(raw)
    report = retro.run(home, project)
    assert report["coverage"]["parsed"] == 3
    assert report["coverage"]["selected"] == 4
    assert report["tasks"] == report["delegated"] == 1
    assert report["top"][0]["uncached"] == 8
    assert report["roles"]["guardian"]["uncached"] == 4
    assert report["roles"]["child"]["same_request_cross_chars"] == 11000
    assert report["roles"]["main"]["excluded_indexed"] == 14
    assert "private" not in json.dumps(report)
    with pytest.raises(ValueError):
        retro.delta(info, (15, 10, 2))


def test_owned_only(monkeypatch):
    from collections import Counter

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import retrospective as retro

    record = {
        "type": "token_usage_record",
        "payload": dict(
            thread_id="child",
            turn_id="c",
            root_turn_id="p",
            response_id="one",
            usage=dict(input_tokens=7, cached_input_tokens=3, output_tokens=1),
        ),
    }
    foreign = {"type": "token_usage_record", "payload": dict(thread_id="other")}
    _, turns, outputs, count = retro.owned(
        [foreign, record], "child", 8, Counter(), False
    )
    assert (
        count == 8
        and not outputs
        and turns[0][1] == "p"
        and turns[0][2]["uncached"] == 4
    )
    with pytest.raises(ValueError):
        retro.owned([record, record], "child", 16, Counter(), False)
    with pytest.raises(ValueError):
        retro.owned([record], "child", 9, Counter(), False)


@pytest.mark.parametrize("before", [True, False])
def test_inherited_baseline(monkeypatch, before):
    from collections import Counter

    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    import retrospective as retro

    def usage(n):
        return dict(input_tokens=n, cached_input_tokens=n // 2, output_tokens=n // 10)

    def token(n, k):
        return dict(
            type="event_msg",
            payload=dict(
                type="token_count",
                info=dict(total_token_usage=usage(n), last_token_usage=usage(k)),
            ),
        )

    events = [dict(type="session_meta", payload=dict(id="c"))]
    if before:
        events.append(token(1000, 0))
    events.extend(
        [
            dict(
                type="event_msg",
                payload=dict(type="task_started", turn_id="t", root_turn_id="r"),
            ),
            token(1020, 20),
            token(1030, 10),
        ]
    )
    loose, turns, _, _ = retro.observe(events, "c", "child", Counter())
    total = loose + turns[0][2]
    assert total["uncached"] == 15
    assert total["unattributed_input"] == 1000
    assert total["output"] == 3
