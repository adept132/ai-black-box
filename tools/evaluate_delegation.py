"""Compare two manual queue orders at equal review depth on synthetic tasks."""

import json
import secrets

from ai_black_box.delegation import RELATIONS, summarize
from ai_black_box.similarity import observe

# Intent is assigned independently of the signals. Each task has one fragment.
# Columns: task, intended role, seconds (direct/siblings/branches), tool behavior.
CASES = [
    ("redo_export", "repeat", (83, 20, 55), "both"),
    ("verify_digest", "independent", (42, 60, 81), "both"),
    ("load_schema", "setup", (10, 13, 20), "both"),
    ("redo_query", "repeat", (60, 42, 14), "request"),
    ("verify_summary", "independent", (55, 90, 83), "output"),
    ("redo_with_alias", "repeat", (12, 84, 85), "output"),
    ("poll_worker", "waiting", (95, 101, 99), "wait"),
    ("redo_rewritten", "repeat", (90, 18, 88), "different"),
    ("prepare_fixtures", "setup", (35, 25, 30), "different"),
    ("independent_run", "independent", (70, 80, 90), "different"),
    ("read_config", "setup", (18, 15, 16), "request"),
    ("verify_offline", "independent", (25, 50, 48), "missing"),
]


def trial(relation, seconds, behavior):
    parents = {"root": None, "one": "root", "two": "root", "leaf": "two"}
    streams = {
        "direct": ("root", "one"),
        "siblings": ("one", "two"),
        "branches": ("one", "leaf"),
    }
    tree = [
        dict(log_alias=s, parent=p, group_alias="G", orphan=False)
        for s, p in parents.items()
    ]
    calls, facts = [], {}
    secret = secrets.token_bytes(32)
    for i, stream in enumerate(streams[relation]):
        for j in range(2):
            calls.append(
                dict(
                    log_alias=stream,
                    group_alias="G",
                    project_alias="P01",
                    task_alias="T1",
                    uncached=10,
                    call_index=j + 1,
                    timestamp_ms=j * seconds * 1000,
                    gap_ms=seconds * 1000 if j else None,
                    new_turn=False,
                    compacted=False,
                )
            )
        state = {}
        if behavior != "missing":
            arg = 0 if behavior in ("both", "request") else i
            out = 0 if behavior in ("both", "output") else i
            observe(
                state,
                dict(
                    type="function_call",
                    call_id="tool",
                    name="wait_agent" if behavior == "wait" else "read",
                    arguments=json.dumps({"item": arg}),
                ),
                secret,
            )
            observe(
                state,
                dict(
                    type="function_call_output", call_id="tool", output=str(out) * 600
                ),
                secret,
            )
        facts[stream, 2] = state.get("tool_facts", [])
    (e,) = summarize(tree, calls, facts=facts)["episodes"]
    assert e["relation"] == relation
    (fragment,) = e["runs"][0]["similarity"]
    values = [v for v in fragment.values() if v is not None]
    return e["total_ms"], sum(values) if values else -1


def evaluate(depth=4):
    if not 1 <= depth <= len(CASES):
        raise ValueError("Invalid review depth")
    result = {}
    for index, relation in enumerate(RELATIONS):
        rows = [
            (name, role, *trial(relation, times[index], behavior))
            for name, role, times, behavior in CASES
        ]
        truth = {r[0] for r in rows if r[1] == "repeat"}
        stats = dict(
            total=len(rows),
            comparable=sum(r[3] >= 0 for r in rows),
            positives=len(truth),
        )
        # CASES order represents increasing start time, also used for ties in the UI.
        for mode, column in (("duration", 2), ("matches", 3)):
            top = sorted(rows, key=lambda r: -r[column])[:depth]
            chosen = {r[0] for r in top}
            stats[mode] = dict(
                reviewed=depth,
                tp=len(chosen & truth),
                fp=len(chosen - truth),
                fn=len(truth - chosen),
                recall=len(chosen & truth) / len(truth),
                selected=[r[0] for r in top],
            )
        result[relation] = stats
    return result


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
