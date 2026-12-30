"""Rebuild context growth using only numeric snapshot rows and public enums."""

import json
import re
from pathlib import Path

from .growth import EVENTS, EXCLUSIONS, SOURCES, Growth


def number(value):
    if type(value) is not int or not 0 <= value < 2**53:
        raise ValueError
    return value


def validated_rows(calls):
    previous = None
    streams = set()
    for call in calls:
        stream = call["log_alias"]
        if not re.fullmatch(r"L[0-9]{3,16}", stream):
            raise ValueError
        if previous is None or stream != previous["log_alias"]:
            if stream in streams:
                raise ValueError
            streams.add(stream)
            previous = None
        index = number(call["call_index"])
        if index != (previous["call_index"] + 1 if previous else 1):
            raise ValueError
        size = number(call["input"])
        if size - number(call["cached"]) != number(call["uncached"]):
            raise ValueError
        detail = call["growth"]
        reason = detail["reason"]
        if reason is not None and reason not in EXCLUSIONS:
            raise ValueError
        if (reason == "first") != (previous is None) or detail["status"] != (
            "excluded" if reason else "eligible"
        ):
            raise ValueError
        events = tuple(detail["events"])
        if events not in EVENTS or (
            number(call["tool_chars"]) and "tool" not in events
        ):
            raise ValueError
        if (
            type(detail["input_image"]) is not bool
            or type(detail["result_image"]) is not bool
            or detail["result_image"] is not call["has_image"]
        ):
            raise ValueError
        annotation = detail["annotation"]
        estimates = detail["estimates"]
        split = None
        if annotation == "valid":
            if (
                not isinstance(estimates, dict)
                or estimates.keys() != set(SOURCES)
                or not previous
            ):
                raise ValueError
            split = tuple(number(estimates[k]) for k in SOURCES)
            if not 0 < sum(split) <= size - previous["input"]:
                raise ValueError
        elif annotation not in ("missing", "invalid") or estimates is not None:
            raise ValueError
        if previous:
            image = any(
                item["growth"]["input_image"] or item["has_image"]
                for item in (previous, call)
            )
            if (reason == "image" and not image) or (
                not reason
                and (
                    image
                    or call["gap_ms"] is None
                    or call["new_turn"] is not False
                    or call["compacted"]
                    or call["task_alias"] != previous["task_alias"]
                    or call["model"] == "unknown"
                    or call["model"] != previous["model"]
                    or call["project_alias"] != previous["project_alias"]
                    or number(call["timestamp_ms"]) <= number(previous["timestamp_ms"])
                )
            ):
                raise ValueError
        yield (
            call,
            (previous["input"], previous["cached"]) if previous else None,
            reason,
            events,
            annotation,
            split,
        )
        previous = call


def replay(calls):
    result = Growth()
    for row in validated_rows(calls):
        result.accumulate(*row)
    return result.result()


def run(path, lang):
    try:
        data = json.loads(Path(path).read_bytes())
        calls = data["calls"]
        if not isinstance(calls, list):
            raise ValueError
        if "growth_version" not in data:
            if "schema_version" not in data or any("growth" in row for row in calls):
                raise ValueError
            observed = data.get("context_growth", {}).get("observed", {})
            safe = {
                k: number(observed[k])
                for k in ("pairs", "growth", "positive", "with_tool")
                if k in observed
            }
            print(
                json.dumps(
                    dict(
                        status="legacy",
                        calls=len(calls),
                        stored=safe,
                        warning="No per-call growth fields. Stored totals only."
                        if lang == "en"
                        else "Нет полей роста по вызовам. Доступны только сохранённые итоги.",
                    ),
                    ensure_ascii=False,
                )
            )
            return 3
        if number(data["growth_version"]) != 1:
            raise ValueError
        result = replay(calls)
        stored = data.get("context_growth")
        if isinstance(stored, dict) and "usage" not in stored:
            # 0.6.1 includes a complete trace but no coverage by reason.
            stored = {**stored, "usage": result["usage"]}
        if isinstance(stored, dict) and "tool_groups" not in stored:
            # Snapshots through 0.6.2 lack the distribution but retain numeric inputs.
            stored = {**stored, "tool_groups": result["tool_groups"]}
        matches = result == stored if "context_growth" in data else None
        totals = data.get("totals")
        if totals is not None and (
            number(totals["calls"]) != len(calls)
            or number(totals["uncached"])
            != sum(group["uncached"] for group in result["usage"].values())
        ):
            matches = False
        status = (
            "mismatch" if matches is False else "verified" if matches else "recomputed"
        )
        print(json.dumps(dict(status=status, context_growth=result)))
        return 3 if matches is False else 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        print(
            json.dumps(
                dict(
                    status="invalid",
                    warning="Cannot read this numeric snapshot."
                    if lang == "en"
                    else "Не удалось прочитать числовой снимок.",
                ),
                ensure_ascii=False,
            )
        )
        return 2
