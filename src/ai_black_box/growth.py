"""Context growth on adjacent inputs. All source offsets are input-token offsets."""

from collections import Counter

SOURCES = ("user", "tool", "assistant", "instructions")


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


class Growth:
    def __init__(self):
        self.excluded = Counter()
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

    def add(self, prev, row, linked, call):
        reason = exclusion(prev, row, linked)
        if reason:
            self.excluded[reason] += 1
            return
        old, cached = prev["usage"][:2]
        di = call["input"] - old
        dc = call["cached"] - cached
        obs = self.observed
        obs["pairs"] += 1
        obs["delta_input"] += di
        obs["delta_cached"] += dc
        obs["delta_uncached"] += di - dc
        if di <= 0:
            return
        obs["positive"] += 1
        obs["growth"] += di
        self.signals[row.get("signal") or "none"] += di
        if call["tool_chars"]:
            obs["with_tool"] += di
        split = (
            row.get("allocation") if row.get("source_parent") == prev["id"] else None
        )
        if split:
            for key, amount in zip(SOURCES, split, strict=True):
                self.sources[key] += amount
        unknown = di - (sum(split) if split else 0)
        if unknown:
            self.reasons[
                "partial" if split else "invalid" if "allocation" in row else "missing"
            ] += unknown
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
            signals=dict(self.signals),
            excluded=dict(self.excluded),
            estimates=self.sources,
            unknown=sum(self.reasons.values()),
            unknown_reasons=dict(self.reasons),
            peaks=self.peaks,
        )
