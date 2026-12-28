from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import orjson

from .analytics import Ledger

UI = Path(__file__).parent / "ui"


def render(report, demo=False, names=None, experiments=None, *, lang="ru"):
    from .actions import RULES, recommend

    if lang not in ("ru", "en"):
        raise ValueError("Unsupported report language")
    payload = report.copy()
    payload.update(
        project_names=names or {},
        experiments=experiments,
        snapshot_id=uuid4().hex,
        generated_ms=int(datetime.now(UTC).timestamp() * 1000),
    )
    payload.update(rules=RULES, recommendations=[recommend(x) for x in report["calls"]])
    columns = list(report["calls"][0]) if report["calls"] else []
    payload.update(
        columns=columns, calls=[list(r.values()) for r in report["calls"]], demo=demo
    )
    data = orjson.dumps(payload).decode().replace("<", "\\u003c")
    return (
        (UI / "index.html")
        .read_text("utf8")
        .replace('lang="ru"', f'lang="{lang}"', 1)
        .replace("/*CSS*/", (UI / "style.css").read_text("utf8"))
        .replace("/*JS*/", (UI / "app.js").read_text("utf8"))
        .replace("/*EN*/", (UI / "en.json").read_text("utf8").replace("<", "\\u003c"))
        .replace("/*DATA*/", data)
    )


def sample():
    start = 1767225600000
    with TemporaryDirectory() as tmp:
        for j in range(6):
            project = Path(tmp) / ("research", "analytics", "mobile")[j % 5 % 3]
            project.mkdir(exist_ok=True)
            (project / "src").mkdir(exist_ok=True)
            with (Path(tmp) / f"{j}.jsonl").open("wb") as f:

                def put(t, kind, **data):
                    f.write(
                        orjson.dumps(
                            dict(
                                type=kind,
                                timestamp=datetime.fromtimestamp(
                                    t / 1000, UTC
                                ).isoformat(),
                                payload=data,
                            )
                        )
                        + b"\n"
                    )

                put(
                    start,
                    "session_meta",
                    id=str(j),
                    cwd=str(project),
                    parent_thread_id="0" if j == 5 else None,
                )
                put(start, "turn_context", model=str(j % 2))
                for d in range(30):
                    for k in range(1 + (d * 7 + j * 3) % 5):
                        task = f"{d}-{k}-{j % 5}"
                        t = start + d * 86400000 + (8 + k * 2) * 3600000 + j * 64000
                        put(
                            t,
                            "event_msg",
                            turn_id=task,
                            root_turn_id=task,
                            type="task_started",
                        )
                        for i in range(3):
                            t += 18000
                            u = 900 + (d * 823 + j * 985 + k * 733 + i * 814) % 8000
                            if i == 0 and (d + k + j) % 3 == 0:
                                u += 105000
                            if i == 1 and (k + j + d) % 7 == 0:
                                put(t, "compacted")
                                u += 55000
                            if i == 2 and (d + k) % 6 == 0:
                                put(
                                    t,
                                    "response_item",
                                    type="function_call_output",
                                    output="x" * 9000,
                                )
                            if i == 2 and j == 2 and k == 2:
                                u = 138000
                            put(
                                t,
                                "token_usage_record",
                                thread_id=str(j),
                                response_id=f"{j}-{task}-{i}",
                                turn_id=task,
                                root_turn_id=task,
                                usage=dict(
                                    input_tokens=138000,
                                    cached_input_tokens=138000 - u,
                                    output_tokens=100 + u % 1700,
                                ),
                            )
                        put(t, "event_msg", type="task_complete", turn_id=task)
        return Ledger([Path(tmp)], start, start + 30 * 86400000, "UTC").report()
