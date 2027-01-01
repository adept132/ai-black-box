"""Private directory resolution and public, per-report project metrics."""

import json
import math
import os
import re
import time
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

from .scanner import linked

SCOPE_VERSION = 2
PROFILES = ("development", "research", "analytics", "unknown")


def directory(raw):
    """Do not expand environment variables, network shares or redirected paths."""
    if (
        not raw
        or not isinstance(raw, str)
        or "\0" in raw
        or raw.startswith(("\\\\", "//"))
    ):
        return None
    try:
        p = Path(raw)
        if (
            not p.is_absolute()
            or p.parent == p
            or ".." in p.parts
            or p.drive.startswith(("\\\\", "//"))
        ):
            return None
        if os.name == "nt":
            import ctypes

            if ctypes.windll.kernel32.GetDriveTypeW(str(p.anchor)) not in (3, 6):
                return None
        for part in reversed([p, *p.parents]):
            if linked(part):
                return None
        if not p.is_dir():
            return None
        for part in [p, *p.parents]:
            git = part / ".git"
            if not linked(git) and git.exists():
                # Match actions.location even when Windows gives TEMP an 8.3 alias.
                return part.resolve(strict=True)
        return p.resolve(strict=True)
    except (OSError, ValueError, RuntimeError):
        return None


def assign(book):
    cache = {}

    def resolve(raw):
        if raw not in cache:
            cache[raw] = directory(raw)
        return cache[raw]

    by_task = defaultdict(set)
    by_node = defaultdict(set)
    for node, rows in book.rows.items():
        for r in rows:
            raw = r["cwd"]
            key = resolve(raw) if node not in book.ambiguous else None
            r["project"] = key
            if key:
                by_node[node].add(key)
                if r["task"]:
                    by_task[node, r["task"]].add(key)
    for node, rows in book.rows.items():
        for r in rows:
            if r["cwd"] is not None or node in book.ambiguous:
                continue
            parent = book.parents[node]
            while parent and parent not in book.ambiguous:
                choices = by_task.get((parent, r["task"])) or by_node.get(parent)
                if choices:
                    if len(choices) == 1:
                        r["project"] = next(iter(choices))
                        r["origin"] = "parent"
                    break
                if book.cwd.get(parent):
                    r["project"] = resolve(book.cwd[parent])
                    r["origin"] = "parent"
                    break
                parent = book.parents[parent]
    book.c["mixed_threads"] = sum(
        len({r["project"] for r in items if r["project"]}) > 1
        for items in book.rows.values()
    )
    book.c["project_unknown"] = sum(
        r["project"] is None for v in book.rows.values() for r in v
    )
    book.c["cwd_overrides"] = sum(
        r["origin"] == "turn" and r["cwd"] != book.cwd.get(node)
        for node, v in book.rows.items()
        for r in v
    )


def aliases(rows):
    totals = Counter()
    for records in rows.values():
        for r in records:
            i, k, *_ = r["usage"]
            totals[r["project"]] += i - k
    keys = sorted(
        (key for key in totals if key),
        key=lambda key: (-totals[key], os.path.normcase(key)),
    )
    return {**{key: f"P{i:02}" for i, key in enumerate(keys, 1)}, None: "P00"}


def profile(root):
    if root is None:
        return "unknown"
    name = root.name.casefold()
    if re.search("научн|исследован|research|рукопис|диссертац", name):
        return "research"
    if re.search("аналитик|analytics|dataset|статистик", name):
        return "analytics"
    if any(
        not linked(root / m) and (root / m).exists()
        for m in (
            ".git",
            "package.json",
            "pyproject.toml",
            "Cargo.toml",
            "src",
            "mobile",
            "go.mod",
            "CMakeLists.txt",
        )
    ):
        return "development"
    return "unknown"


def local_config(filename):
    if not filename:
        return {}
    data = json.loads(Path(filename).read_text("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError
    result = {}
    for raw, spec in data.items():
        if not isinstance(spec, dict) or set(spec) - {"name", "profile"}:
            raise ValueError
        root = directory(raw)
        name = spec.get("name")
        if (
            root is None
            or root in result
            or spec.get("profile", "unknown") not in PROFILES
        ):
            raise ValueError
        if name is not None and (
            not isinstance(name, str)
            or not 1 <= len(name.strip()) <= 80
            or any(c in name for c in "/\\")
            or not name.isprintable()
        ):
            raise ValueError
        result[root] = spec
    return result


def describe(rows, root, config):
    totals = Counter()
    for x in rows:
        totals[x["class"]] += x["uncached"]
    total = sum(totals.values())
    child = sum(x["uncached"] for x in rows if x["child"])
    eligible = sum(
        x["new_turn"] is False and not x["compacted"] and not x["has_image"]
        for x in rows
    )
    large = sum("large_tool" in x["flags"] for x in rows)
    counts = Counter(x["class"] for x in rows)
    action = None
    if root and total:
        if counts["A"] >= 2 and totals["A"] >= total * 0.20:
            action = "handoff"
        elif child >= total * 0.35:
            action = "split-work"
        elif large >= 3 and large >= eligible * 0.05:
            action = "trim-output"
        elif counts["B"] >= 2:
            action = "checkpoints"
        elif counts["C"]:
            action = "issue-draft"
    return dict(
        profile=config.get(root, {}).get("profile") or profile(root),
        action=action,
        calls=len(rows),
        uncached=total,
        child=child,
        large=large,
        eligible=eligible,
        groups=sorted({x["group_alias"] for x in rows}),
        counts=dict(counts),
        volumes=dict(totals),
        sources=dict(Counter(x["project_source"] for x in rows)),
    )


def summarize(book, calls, bounds, config):
    grouped = defaultdict(list)
    tasks = defaultdict(list)
    for x in calls:
        grouped[x["project_alias"]].append(x)
        if x["task_alias"]:
            tasks[x["task_alias"]].append(x)
    weeks = defaultdict(lambda: [[], []])
    for key, alias in book.tasks.items():
        rows = tasks[alias]
        end = book.done.get(key)
        if end is None or len({x["project_alias"] for x in rows}) != 1:
            continue
        start = book.started.get(key, min(x["timestamp_ms"] for x in rows))
        for i in (0, 1):
            lo, hi = bounds[i : i + 2]
            if book.start <= lo <= start <= end < hi and all(
                lo <= x["timestamp_ms"] < hi for x in rows
            ):
                weeks[rows[0]["project_alias"]][i].append(
                    sum(x["uncached"] for x in rows)
                )
    result = []
    for root, key in book.project_aliases.items():
        if key not in grouped:
            continue
        stats = describe(grouped[key], root, config)
        stats.update(
            alias=key,
            weeks=[dict(n=len(v), median=median(v) if v else None) for v in weeks[key]],
        )
        result.append(stats)
    return result


def local_names(book, config):
    return {
        key: config.get(root, {}).get("name") or root.name
        for root, key in book.project_aliases.items()
        if root
    }


def _sample_size(metrics):
    if not isinstance(metrics, dict):
        raise ValueError

    def count(k):
        v = metrics.get(k)
        return v if type(v) is int and 0 <= v <= 2**53 - 1 else None

    coverage = metrics.get("coverage")
    usage = metrics.get("median_u")
    return dict(
        coverage=coverage
        if type(coverage) in (int, float) and 0 <= coverage <= 1
        else None,
        median_u=usage
        if type(usage) in (int, float) and 0 <= usage <= 2**53 - 1
        else None,
        tasks=count("tasks"),
        eligible=count("eligible"),
        partial=metrics.get("partial") is True,
    )


def _calendar_entry(item, alias, now):
    """Derive display values from whitelisted fields, never from stored deltas."""
    from .actions import WEEK
    from .experiments import compare
    from .window_metrics import public_summary

    action, start, state = item["action"], item["start"], item["status"]
    due = start + WEEK
    row = dict(project=alias, action=action, start=start, due=due, state=state)
    if state == "cancelled":
        stop = item.get("cancelled")
        if type(stop) is int and start <= stop <= now:
            row["cancelled"] = stop
        return row
    series = [public_summary(item.get("before")), None]
    if state == "active":
        row["samples"] = [_sample_size(item.get("before", {})), _sample_size({})]
        checked = item.get("checked")
        if type(checked) is int and start <= checked < due and checked <= now:
            row["checked"] = checked
            row["progress"] = _sample_size(item.get("after", {}))
            row["samples"][1] = row["progress"]
            series[1] = public_summary(item.get("after"))
        if any(series):
            row["series"] = series
        return row

    quality = item.get("quality")
    if quality not in ("better", "worse", "same", "unknown"):
        quality = "unknown"
    row.update(
        quality=quality, status="insufficient", delta=None, reasons=["missing_metric"]
    )
    samples = [item.get(k, {}) for k in ("before", "after")]
    row["samples"] = [_sample_size(x) for x in samples]
    checked = item.get("checked", due)
    if now < due or type(checked) is not int or not due <= checked <= now:
        row["status"] = "observing"
        return row
    series[1] = public_summary(item.get("after"))
    if any(series):
        row["series"] = series
    if any(v["tasks"] is None for v in row["samples"]):
        row["reasons"] = ["few_tasks"]
        return row
    if any(v["partial"] for v in row["samples"]):
        row["reasons"] = ["partial"]
        return row
    required = {
        "trim-output": ("eligible", "large"),
        "checkpoints": ("compactions",),
    }.get(action, ("median_u",))
    for sample in samples:
        coverage = sample.get("coverage")
        if (
            sample.get("partial") is not False
            or type(coverage) not in (int, float)
            or not 0 <= coverage <= 1
        ):
            return row
        for key in required:
            v = sample.get(key)
            if type(v) is not int and not (key == "median_u" and type(v) is float):
                return row
            if not 0 <= v <= 2**53 - 1:
                return row
        if action == "trim-output" and sample["large"] > sample["eligible"]:
            return row
    profiles = (item.get("baseline_profile"), item.get("observed_profile"))
    legacy = all(p is None for p in profiles)
    result = compare(
        action, *samples, now - start, quality, profiles=None if legacy else profiles
    )
    row["legacy"] = legacy
    row["personal"] = result["personal"]
    row["reasons"] = result["reasons"]
    for k in ("models_pp", "sizes_pp"):
        if k in result:
            row[k] = result[k]
    for sample, size in zip(samples, row["samples"], strict=True):
        for field in ("median_u", "median_output", "child_share", "excluded_tasks"):
            number = sample.get(field)
            maximum = 1 if field == "child_share" else 2**53 - 1
            if type(number) in (int, float) and 0 <= number <= maximum:
                size[field] = number
    if result["status"] in ("insufficient", "incomparable"):
        row["status"] = result["status"]
        return row
    if item.get("outcome") not in (
        "increased",
        "decreased",
        "unchanged",
        "quality_warning",
    ):
        return row
    row["baseline"], row["observed"] = result["baseline"], result["observed"]
    row["status"] = result["status"]
    if row["status"] != "quality_warning":
        row["delta"] = result["delta"]
        row["relative_pct"] = result["relative_pct"]
    return row


def calendar_history(rows, incompatible=()):
    history = dict(finished={}, active={}, incompatible=sorted(incompatible))
    rows.sort(key=lambda r: (-r["start"], r["project"], r["action"]))
    if rows:
        history["timeline"] = rows
    for row in rows:
        if row["state"] != "cancelled":
            history[row["state"]].setdefault(row["project"], row)
    return history


def results(book, paths, *, include_status=False):
    """Expose only safe aggregates from the current report's project roots."""
    from .actions import RULES, WEEK, read, source_key, storage

    source = source_key(paths)
    found, timeline, incompatible = {}, [], set()
    now = int(time.time() * 1000)
    for root, key in book.project_aliases.items():
        if not root:
            continue
        folder = storage(root)
        if any(linked(p) for p in [folder, *folder.parents]):
            continue
        for path in folder.glob("E*.json"):
            try:
                item = read(folder, path.stem, "E")
                if not item or item.get("status") not in (
                    "active",
                    "finished",
                    "cancelled",
                ):
                    continue
                # A different source must reveal neither counts nor existence.
                if item.get("source") != source:
                    continue
                if item.get("scope_version") != SCOPE_VERSION or item.get("rules") != 1:
                    incompatible.add(key)
                    continue
                action, when = item["action"], item["start"]
                if (
                    action not in RULES
                    or action == "issue-draft"
                    or type(when) is not int
                    or not 0 < when < 253402300800000 - WEEK
                ):
                    continue
                if include_status:
                    timeline.append(_calendar_entry(item, key, now))
                    continue
                if item["status"] != "finished":
                    continue
                quality, status, delta = item["quality"], item["outcome"], item["delta"]
                if quality not in (
                    "unknown",
                    "better",
                    "same",
                    "worse",
                ) or status not in (
                    "increased",
                    "decreased",
                    "unchanged",
                    "quality_warning",
                    "insufficient",
                ):
                    continue
                if delta is not None and type(delta) not in (int, float):
                    continue
                if when <= found.get(key, {}).get("start", 0):
                    continue
                if delta is not None and (
                    not math.isfinite(delta) or abs(delta) > 2**53 - 1
                ):
                    continue
                samples = [_sample_size(item.get(k, {})) for k in ("before", "after")]
                found[key] = dict(
                    action=action,
                    status=status,
                    quality=quality,
                    delta=delta,
                    start=when,
                    samples=samples,
                )
            except (ValueError, KeyError, OSError, TypeError, OverflowError):
                continue
    if include_status:
        return calendar_history(timeline, incompatible)
    return found
