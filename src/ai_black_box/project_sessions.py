"""Select session trees by root working directory before parsing usage."""

from collections import Counter, defaultdict
from functools import lru_cache

import zstandard as zstd

from .analytics import obj, text
from .projects import directory
from .scanner import discover, linked, read_events


def select_sessions(paths, project):
    coverage = Counter()
    files = discover(paths, coverage)
    if coverage["unreadable"]:
        raise ValueError("Cannot enumerate sessions")
    owners = {}
    groups = defaultdict(list)
    children = defaultdict(set)
    resolve = lru_cache(maxsize=None)(directory)
    unknown = 0
    for path, size in files:
        if linked(path):
            raise ValueError("Unexpected session link")
        with path.open("rb") as stream:
            try:
                event = next(
                    read_events(stream, size, path.suffix.lower() == ".zst", Counter()),
                    None,
                )
            except zstd.ZstdError:
                event = None
        if not event or event.get("type") != "session_meta":
            unknown += 1
            continue
        data = obj(event.get("payload"))
        node = text(data.get("id"))
        if not node:
            unknown += 1
            continue
        spawn = obj(obj(obj(data.get("source")).get("subagent")).get("thread_spawn"))
        direct = text(data.get("parent_thread_id"))
        nested = text(spawn.get("parent_thread_id"))
        if direct and nested and direct != nested:
            raise ValueError("Ambiguous parent")
        parent = direct or nested
        cwd = text(data.get("cwd"))
        if node in owners and owners[node] != (parent, cwd):
            raise ValueError("Ambiguous session")
        owners[node] = (parent, cwd)
        groups[node].append(path)
        if parent:
            children[parent].add(node)
    seeds = {
        node
        for node, (parent, cwd) in owners.items()
        if not parent and resolve(cwd) == project
    }

    def descendants(nodes):
        found = set(nodes)
        pending = list(found)
        while pending:
            for child in children[pending.pop()]:
                if child not in found:
                    found.add(child)
                    pending.append(child)
        return found

    connected = descendants(node for node, (parent, _) in owners.items() if not parent)
    selected = descendants(seeds)
    result = sorted(path for node in selected for path in groups[node])
    return result, dict(
        root_sessions=len(seeds),
        descendant_sessions=len(selected) - len(seeds),
        excluded_files=len(files) - len(result),
        unknown_headers=unknown,
        unlinked_sessions=len(owners) - len(connected),
    )


def scoped_ledger(factory, paths, project, start, end, enabled):
    if not enabled:
        return factory(paths, start, end, "UTC")
    selected, coverage = select_sessions(paths, project)
    book = factory(selected, start, end, "UTC")
    book.c.update(coverage)
    if (
        coverage["unknown_headers"]
        or coverage["unlinked_sessions"]
        or book.c["files_seen"] != len(selected)
    ):
        book.code = book.code or 3
    return book
