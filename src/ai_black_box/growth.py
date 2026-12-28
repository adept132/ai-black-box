"""Context growth on adjacent inputs. All source offsets are input-token offsets."""

from collections import Counter
from statistics import median

SOURCES = ("user", "tool", "assistant", "instructions")


EVENT_BITS = {key: 1 << pos for pos, key in enumerate(SOURCES)}
EVENTS = tuple(
    tuple(k for k, b in EVENT_BITS.items() if mask & b) for mask in range(16)
)
EXCLUSIONS = ("first", "gap", "order", "model", "turn", "compaction", "image")


def signal(item):
    """Classify event metadata, never its text. Multiple roles share one bucket."""
    kind = item.get("type")
    if kind in ("function_call_output", "custom_tool_call_output"):
        return "tool"
    if kind != "message":
        return None
    role = item.get("role")
    if role in ("developer", "system"):
        return "instructions"
    if role in ("assistant", "user"):
        return role
    return None


def evidence(raw, previous, size):
    """Validate an optional producer extension. Keep no text or source IDs."""
    if not isinstance(raw, dict) or not previous:
        return None
    if (
        raw.get("previous_response_id") != previous["id"]
        or raw.get("mode") != "append"
        or raw.get("unit") != "input_tokens"
    ):
        return None
    spans = raw.get("spans")
    if not isinstance(spans, list) or not 1 <= len(spans) <= 256:
        return None
    end = previous["usage"][0]
    totals = dict.fromkeys(SOURCES, 0)
    for item in spans:
        if not isinstance(item, list) or len(item) != 3:
            return None
        source, start, stop = item
        if (
            source not in SOURCES
            or type(start) is not int
            or type(stop) is not int
            or not end <= start < stop <= size
        ):
            return None
        totals[source] += stop - start
        end = stop
    return tuple(totals.values())


def exclusion(prev, row, linked):
    if prev is None:
        return "first"
    if not linked or row.get("disconnected"):
        return "gap"
    if (
        row["time"] <= prev["time"]
        or row.get("ambiguous_time")
        or prev.get("ambiguous_time")
    ):
        return "order"
    if not row["model"] or row["model"] != prev["model"]:
        return "model"
    if not row["turn"] or row["turn"] != prev["turn"] or row["task"] != prev["task"]:
        return "turn"
    if row["compact"]:
        return "compaction"
    if (
        row["image"]
        or prev["image"]
        or row.get("input_image")
        or prev.get("input_image")
    ):
        return "image"
    return None


TOOL_GROUPS = ("no_tool", "no_text", "1_511", "512_1999", "2000_7999", "8000_plus")


def tool_group(events, chars):
    if "tool" not in events:
        return "no_tool"
    if not chars:
        return "no_text"
    if chars < 512:
        return "1_511"
    if chars < 2000:
        return "512_1999"
    return "2000_7999" if chars < 8000 else "8000_plus"


class ToolGroup:
    def __init__(self):
        self.gains = []
        self.counts = dict(positive=0, mixed=0, uncached=0, up=0, flat=0, down=0)

    def add(self, events, uncached, di, du):
        self.gains.append(max(0, di))
        self.counts["positive"] += di > 0
        self.counts["mixed"] += len(events) > 1
        self.counts["uncached"] += uncached
        self.counts["up" if du > 0 else "down" if du < 0 else "flat"] += 1

    def result(self):
        gains = sorted(self.gains)
        count = len(gains)
        return dict(
            **self.counts,
            pairs=count,
            growth=sum(gains),
            median=median(gains) if count else None,
            p95=gains[(95 * count - 1) // 100] if count else None,
        )


class Growth:
    def __init__(self):
        self.excluded = Counter()
        self.usage = {
            key: dict(calls=0, uncached=0) for key in ("eligible", *EXCLUSIONS)
        }
        self.sources = dict.fromkeys(SOURCES, 0)
        self.observed = dict(
            pairs=0,
            positive=0,
            delta_input=0,
            delta_cached=0,
            delta_uncached=0,
            growth=0,
            with_tool=0,
        )
        self.reasons = Counter()
        self.signals = Counter()
        self.peaks = []
        self.groups = {key: ToolGroup() for key in TOOL_GROUPS}
        self.tools = dict(event_pairs=0, text_pairs=0, event_growth=0)

    def add(self, prev, row, linked, call, include_growth=False):
        reason = exclusion(prev, row, linked)
        events = EVENTS[row["signal"]]
        split = (
            row.get("allocation")
            if prev and row.get("source_parent") == prev["id"]
            else None
        )
        annotation = (
            "valid" if split else "invalid" if "allocation" in row else "missing"
        )
        if not include_growth:
            # HTML needs only the classification to open peaks in their stream.
            call["pair"] = reason or "eligible"
        if include_growth:
            call["growth"] = dict(
                status="excluded" if reason else "eligible",
                reason=reason,
                input_image=bool(row.get("input_image")),
                result_image=row["image"],
                events=events,
                annotation=annotation,
                estimates=dict(zip(SOURCES, split, strict=True)) if split else None,
            )
        self.accumulate(
            call, prev["usage"][:2] if prev else None, reason, events, annotation, split
        )

    def accumulate(self, call, previous, reason, events, annotation, split):
        # Charge the current call once, even when no delta is meaningful.
        group = self.usage[reason or "eligible"]
        group["calls"] += 1
        group["uncached"] += call["uncached"]
        if reason:
            self.excluded[reason] += 1
            return
        old, cached = previous
        di = call["input"] - old
        dc = call["cached"] - cached
        self.groups[tool_group(events, call["tool_chars"])].add(
            events, call["uncached"], di, di - dc
        )
        if "tool" in events:
            self.tools["event_pairs"] += 1
            self.tools["event_growth"] += max(0, di)
        if call["tool_chars"]:
            self.tools["text_pairs"] += 1
        obs = self.observed
        obs["pairs"] += 1
        obs["delta_input"] += di
        obs["delta_cached"] += dc
        obs["delta_uncached"] += di - dc
        if di <= 0:
            return
        obs["positive"] += 1
        obs["growth"] += di
        self.signals[
            "mixed" if len(events) > 1 else events[0] if events else "none"
        ] += di
        if call["tool_chars"]:
            obs["with_tool"] += di
        if split:
            for key, amount in zip(SOURCES, split, strict=True):
                self.sources[key] += amount
        unknown = di - (sum(split) if split else 0)
        if unknown:
            self.reasons["partial" if split else annotation] += unknown
        if len(self.peaks) < 5 or di > self.peaks[-1]["growth"]:
            self.peaks.append(
                dict(
                    stream=call["log_alias"],
                    index=call["call_index"],
                    growth=di,
                    delta_cached=dc,
                    delta_uncached=di - dc,
                    unknown=unknown,
                    estimates=dict(zip(SOURCES, split or (0,) * 4, strict=True)),
                )
            )
            self.peaks.sort(key=lambda item: -item["growth"])
            del self.peaks[5:]

    def result(self):
        return dict(
            observed=self.observed,
            usage=self.usage,
            tool_coverage=self.tools,
            tool_groups={key: group.result() for key, group in self.groups.items()},
            signals=dict(self.signals),
            excluded=dict(self.excluded),
            estimates=self.sources,
            unknown=sum(self.reasons.values()),
            unknown_reasons=dict(self.reasons),
            peaks=self.peaks,
        )
