"""Opt-in exact tool comparisons. Only counts and tri-state flags leave memory."""

import hashlib
from collections import defaultdict

import orjson


def _request(p, secret):
    name = p.get("name")
    if not isinstance(name, str) or not name:
        return None, False
    if name in ("wait", "wait_agent", "wait_for_agent", "sleep"):
        return None, True
    custom = p["type"] == "custom_tool_call"
    value = p.get("input" if custom else "arguments")
    if not custom and isinstance(value, str):
        try:
            value = orjson.loads(value)
        except ValueError:
            return None, False
    wait = (
        name == "write_stdin"
        and isinstance(value, dict)
        and value.get("chars", "") == ""
    )
    if wait or not value:
        return None, wait
    try:
        body = orjson.dumps(
            [p["type"], p.get("namespace"), name, value], option=orjson.OPT_SORT_KEYS
        )
    except TypeError:
        return None, False
    return hashlib.blake2b(body, key=secret, digest_size=16).digest(), False


def observe(state, p, secret):
    cid = p.get("call_id")
    if not isinstance(cid, str) or not cid:
        return
    kind = p.get("type")
    pending = state.setdefault("pending_tools", {})
    if kind in ("function_call", "custom_tool_call"):
        pending[cid] = None if cid in pending else (kind, *_request(p, secret))
    elif kind in ("function_call_output", "custom_tool_call_output"):
        entry = pending.pop(cid, None)
        if not entry or entry[0] + "_output" != kind:
            return
        _, request, wait = entry
        result = None
        if not wait:
            from .analytics import _output_key, result_size

            out = p.get("output")
            size, image = result_size(out)
            if not image and size >= 512:
                result = _output_key(out, size, secret)
        state.setdefault("tool_facts", []).append((request, result, wait))


def _compare(left, right):
    return bool(left & right) if left and right else None


def annotate(episodes, items, facts):
    # A task-wide match can be anywhere in eligible intervals of the two streams.
    values = defaultdict(dict)
    for _, row in items:
        stream, index = row["log_alias"], row["call_index"]
        entries = facts.get((stream, index), ())
        values[stream][index] = (
            {a for a, _, _ in entries if a},
            {b for _, b, _ in entries if b},
            sum(w for _, _, w in entries),
        )
    totals = {
        s: (
            {x for v in rows.values() for x in v[0]},
            {x for v in rows.values() for x in v[1]},
            sum(v[2] for v in rows.values()),
        )
        for s, rows in values.items()
    }
    for e in episodes:
        a, b = (side["stream"] for side in e["evidence"])
        left, right = totals[a], totals[b]
        review = {"waits": left[2] + right[2]}
        e["similarity"] = review
        for channel, name in enumerate(("requests", "outputs")):
            common = left[channel] & right[channel]
            available = bool(left[channel] and right[channel])
            comparable = matched = longest = 0
            for run in e["runs"]:
                # Both sides must advance one call in the same continuous run.
                # A long interval can match repeatedly without forming a series.
                streak = {}
                for fragment in run["similarity"]:
                    i, j = fragment["_indices"]
                    same = _compare(values[a][i][channel], values[b][j][channel])
                    fragment[name] = same
                    if same is not None:
                        comparable += 1
                    if same:
                        matched += 1
                        streak[i, j] = 1 + streak.get((i - 1, j - 1), 0)
                        longest = max(longest, streak[i, j])
            review[name] = dict(
                available=available,
                common=len(common) if available else None,
                comparable=comparable,
                matched=matched,
                longest=longest,
            )
        for run in e["runs"]:
            for fragment in run["similarity"]:
                del fragment["_indices"]
