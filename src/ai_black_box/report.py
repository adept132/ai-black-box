import base64
import zlib
from datetime import UTC, datetime
from operator import itemgetter
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import orjson

from .analytics import Ledger

UI = Path(__file__).parent / "ui"


PACK_AT = 50_000


def _packed_html(template, payload, header, chunks):
    """Keep an immediately readable summary ahead of the compressed snapshot."""
    coverage = payload["coverage"]
    summary = (
        orjson.dumps(
            dict(
                totals=payload["totals"],
                period=payload["period"],
                timezone=payload["timezone"],
                read=coverage["files_read"],
                seen=coverage["files_seen"],
                archive=payload.get("archive_only", False),
                partial=bool(payload["warnings"]) and not payload.get("archive_only"),
            )
        )
        .decode()
        .replace("<", "\\u003c")
    )
    compressor = zlib.compressobj(level=1, wbits=31)
    compressed = bytearray(compressor.compress(header))
    for i, chunk in enumerate(chunks):
        if i:
            compressed.extend(compressor.compress(b","))
        compressed.extend(compressor.compress(chunk))
    compressed.extend(compressor.compress(b"]}"))
    compressed.extend(compressor.flush())
    chunks.clear()
    # The encoded data is inert. Only the bundled scripts execute, under the
    # same offline CSP as the ordinary report. No eval or network fallback.
    top, rest = template.split('<a class="skip"', 1)
    top = top.replace("<html lang=", '<html class="opening" lang=', 1)
    body, app = rest.split("<script>const D=/*DATA*/;", 1)
    app = app.removesuffix("\n").removesuffix("</script></html>")
    intro = (UI / "overview.html").read_text("utf8")
    boot = (UI / "large.js").read_text("utf8")
    front = (
        top
        + intro
        + "<script>"
        + boot
        + "\nshowOverview("
        + summary
        + ");</script>"
        + '<a class="skip"'
        + body
        + '<script id="packed" type="application/octet-stream">'
    )
    tail = (
        """</script><script>
function startReport(D) {
"""
        + app
        + """
  // Keep the same inspection hooks as the uncompressed viewer.
  Object.assign(window, {D, $, draw, sum});
  Object.defineProperties(window, {
    view: {get: () => view},
    selectionMs: {get: () => selectionMs}
  });
}
unpackReport();
</script></html>"""
    )
    return b"".join((front.encode(), base64.b64encode(compressed), tail.encode()))


def render(
    report,
    demo=False,
    names=None,
    experiments=None,
    *,
    lang="ru",
    episodes=False,
    episode_keys=None,
    release_calls=False,
    as_bytes=False,
):
    from .actions import RULES, recommend
    from .advice import CARDS, context_evidence

    if lang not in ("ru", "en"):
        raise ValueError("Unsupported report language")
    packed = len(report["calls"]) >= PACK_AT and not demo
    payload = report.copy()
    if episodes:
        from .episodes import analyze

        payload["episode_review"] = analyze(report, keys=episode_keys or {})
    payload.update(
        project_names=names or {},
        experiments=experiments,
        snapshot_id=uuid4().hex,
        generated_ms=int(datetime.now(UTC).timestamp() * 1000),
    )
    calls = report["calls"]
    # Per-call growth metadata belongs to the JSON export only.
    payload.pop("growth_version", None)
    columns = [k for k in calls[0] if k not in ("growth", "pair")] if calls else []
    # One character per call. Preserve the CSV columns and keep the full trace private.
    if report.get("context_growth", {}).get("usage"):
        from .growth import EXCLUSIONS

        payload["pair_keys"] = ["eligible", *EXCLUSIONS]
        codes_by_reason = {k: str(i) for i, k in enumerate(payload["pair_keys"])}
        payload["pair_codes"] = "".join(
            codes_by_reason[
                (c["growth"]["reason"] if "growth" in c else c["pair"]) or "eligible"
            ]
            for c in calls
        )
    # Only the HTML uses dictionary codes. JSON and CSV retain their public fields.
    fields = {
        "project_alias",
        "project_source",
        "log_alias",
        "group_alias",
        "model",
        "new_turn",
        "compacted",
        "has_image",
        "child",
        "low",
        "class",
        "pause_bin",
    }
    codes = [{} if key in fields else None for key in columns]
    actions = {}
    rows = []
    chunks = []
    values = itemgetter(*columns) if len(columns) > 1 else None
    encoded = [(pos, lookup) for pos, lookup in enumerate(codes) if lookup is not None]
    for index, call in enumerate(calls):
        row = list(values(call)) if values else [call[k] for k in columns]
        for pos, lookup in encoded:
            row[pos] = lookup.setdefault(row[pos], len(lookup))
        action = recommend(call)
        row.append(actions.setdefault(action, len(actions)))
        rows.append(row)
        if release_calls:
            calls[index] = None
        if len(rows) == 4096:
            chunks.append(orjson.dumps(rows)[1:-1])
            rows.clear()
    if rows:
        chunks.append(orjson.dumps(rows)[1:-1])
        rows.clear()
    if release_calls:
        calls.clear()
    payload.update(
        demo=demo,
        rules=RULES,
        advice=CARDS,
        context_study=context_evidence(),
        columns=columns,
        actions=list(actions),
        dictionaries=[list(code) if code is not None else None for code in codes],
    )
    # Encode calls in bounded batches. Only JSON generated above is spliced
    # into the array, and every part is escaped before insertion in the script.
    del payload["calls"]
    header = orjson.dumps(payload)[:-1] + b',"calls":['
    template = (
        (UI / "index.html")
        .read_text("utf8")
        .replace('lang="ru"', f'lang="{lang}"', 1)
        .replace("/*CSS*/", (UI / "style.css").read_text("utf8"))
        .replace("/*JS*/", (UI / "app.js").read_text("utf8"))
        .replace("/*EN*/", (UI / "en.json").read_text("utf8").replace("<", "\\u003c"))
    )
    if packed:
        html = _packed_html(template, payload, header, chunks)
        return html if as_bytes else html.decode()
    prefix, suffix = template.encode().split(b"/*DATA*/")
    parts = [prefix, header.replace(b"<", b"\\u003c")]
    for i, chunk in enumerate(chunks):
        if i:
            parts.append(b",")
        parts.append(chunk.replace(b"<", b"\\u003c"))
    parts.extend((b"]}", suffix))
    html = b"".join(parts)
    return html if as_bytes else html.decode()


def sample(*, similarity=False, episodes=False, episode_keys=None):
    start = 1767225600000
    with TemporaryDirectory() as tmp:
        for j in range(8 if episodes or similarity else 6):
            project = (
                Path(tmp)
                / ("research", "analytics", "mobile")[0 if j >= 6 else j % 5 % 3]
            )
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
                    parent_thread_id="0" if j >= 5 else None,
                )
                put(start, "turn_context", model=str(j % 2))
                if j >= 6:
                    # Sibling streams with partially overlapping tool sequences.
                    task = "0-0-0"
                    t = start + 8 * 3600000 + j * 1000
                    put(
                        t,
                        "event_msg",
                        type="task_started",
                        turn_id=str(j),
                        root_turn_id=task,
                    )
                    for i, size in enumerate((0, 8100, 8200, 8300)):
                        t += 18000
                        if size:
                            if similarity:
                                put(
                                    t,
                                    "response_item",
                                    type="function_call",
                                    call_id=str(i),
                                    name="read_demo",
                                    arguments=str(i),
                                )
                            put(
                                t,
                                "response_item",
                                type="function_call_output",
                                call_id=str(i),
                                output="s" * size,
                            )
                        put(
                            t,
                            "token_usage_record",
                            thread_id=str(j),
                            response_id=f"sibling-{j}-{i}",
                            turn_id=str(j),
                            root_turn_id=task,
                            usage=dict(
                                input_tokens=15000,
                                cached_input_tokens=2000,
                                output_tokens=150,
                            ),
                        )
                    put(
                        t,
                        "event_msg",
                        type="task_complete",
                        turn_id=str(j),
                        root_turn_id=task,
                    )
                    continue
                for d in range(30):
                    for k in range(1 + (d * 7 + j * 3) % 5):
                        task = f"{d}-{k}-{j % 5}"
                        t = start + d * 86400000 + (8 + k * 2) * 3600000 + j * 64000
                        # One parent/child interval in the standard offline demo.
                        if j == 5 and d == 1 and k == 0:
                            t -= 310000
                        put(
                            t,
                            "event_msg",
                            turn_id=task,
                            root_turn_id=task,
                            type="task_started",
                        )
                        extended = episodes and j == d == k == 0
                        for i in range(11 if extended else 3):
                            t += 190000 if extended else 18000
                            if extended and 4 <= i <= 6:
                                put(
                                    t,
                                    "response_item",
                                    type="function_call_output",
                                    output="x" * 9000,
                                )
                            u = 900 + (d * 823 + j * 985 + k * 733 + i * 814) % 8000
                            if i == 0 and (d + k + j) % 3 == 0:
                                u += 105000
                            if not extended and i == 1 and (k + j + d) % 7 == 0:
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
                            # Keep demo U and total input unchanged. These synthetic
                            # producer annotations identify spans of the next input.
                            example = j == 1 and d == 1 and k == 0
                            size = 138000 + (i - 1) * 300 if example else 138000
                            extra = {}
                            if example and i == 1:
                                put(
                                    t,
                                    "response_item",
                                    type="function_call_output",
                                    output="demo " * 140,
                                )
                                extra["abb_context"] = dict(
                                    previous_response_id=f"{j}-{task}-0",
                                    mode="append",
                                    unit="input_tokens",
                                    spans=[
                                        ["assistant", 137700, 137760],
                                        ["tool", 137760, 137900],
                                        ["user", 137900, 137950],
                                        ["instructions", 137950, 137970],
                                    ],
                                )
                            put(
                                t,
                                "token_usage_record",
                                **extra,
                                thread_id=str(j),
                                response_id=f"{j}-{task}-{i}",
                                turn_id=task,
                                root_turn_id=task,
                                usage=dict(
                                    input_tokens=size,
                                    cached_input_tokens=size - u,
                                    output_tokens=100 + u % 1700,
                                ),
                            )
                        put(t, "event_msg", type="task_complete", turn_id=task)
        book = Ledger(
            [Path(tmp)],
            start,
            start + 30 * 86400000,
            "UTC",
            similarity=similarity,
            episodes=episodes,
        )
        report = book.report()
        if episode_keys is not None:
            episode_keys.update(book.episode_keys())
        return report


def demo_calendar():
    """Synthetic events only. Never read project storage for demo."""
    from .actions import WEEK
    from .projects import _calendar_entry, calendar_history
    from .window_metrics import DAY, summarize

    now = int(datetime.now(UTC).timestamp() * 1000)

    def sample_metrics(u, interim=False):
        # Generate internally consistent task and call distributions.
        counts = [1] * 4 + [3] * 6 + [9] * 4 + [21] * 2
        if interim:
            counts = [1, 3, 3, 9, 9]
        tasks = []
        for i, count in enumerate(counts):
            amount = u * 1000 + (2 * i - len(counts) + 1) * 250
            day = i % 2 if interim else i % 7
            if u == 8 and day == 4:
                day = 5
            tasks.append(
                [
                    dict(
                        timestamp_ms=day * DAY + j * 1000,
                        uncached=amount // count + int(j < amount % count),
                        cached=5000 + 500 * day,
                        child=(j % 4 == 3),
                    )
                    for j in range(count)
                ]
            )
        distribution = summarize(tasks, 0, 2 * DAY if interim else WEEK)
        days = [d for d in distribution["days"] if d]
        return dict(
            tasks=len(tasks),
            eligible=13 if interim else 40,
            large=u,
            median_u=distribution["task_u"][0],
            median_output=u * 120,
            child_share=sum(d["child_u"] for d in days) / sum(d["u"] for d in days),
            excluded_tasks=1,
            coverage=1,
            partial=False,
            distribution=distribution,
        )

    rows = []
    for project, action, state, start in [
        ("P01", "trim-output", "active", now - WEEK // 3),
        ("P02", "checkpoints", "cancelled", now - WEEK),
        ("P01", "handoff", "finished", now - 2 * WEEK),
        ("P02", "trim-output", "finished", now - 3 * WEEK),
        ("P03", "handoff", "finished", now - 2 * WEEK),
    ]:
        item = dict(
            action=action,
            status=state,
            start=start,
            cancelled=start + WEEK // 2,
            quality="same",
            outcome="decreased",
            checked=now - 3600000 if state == "active" else start + WEEK,
            baseline_profile=dict(
                version=1, models={"a": 75, "b": 25}, sizes=[4, 6, 4, 2]
            ),
            observed_profile=dict(
                version=1, models={"a": 70, "b": 30}, sizes=[4, 6, 4, 2]
            ),
            before=sample_metrics(12),
            after=sample_metrics(8, interim=state == "active"),
        )
        if project == "P02" and state == "finished":
            item["quality"] = "unknown"
        if project == "P03":
            item["observed_profile"]["models"] = {"b": 100}
            item["outcome"] = "incomparable"
        rows.append(_calendar_entry(item, project, now))
    return calendar_history(rows)
