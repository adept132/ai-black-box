"""Offline lexical retrieval with optional one-hop caller/callee expansion."""

import re
from collections import defaultdict, deque
from dataclasses import dataclass

DEF = re.compile(
    r"\b(?:(?:def|function)\s+|(?:const|let|var)\s+)([A-Za-z_$][\w$]*)\s*(?:\(|=\s*(?:async\s*)?(?:function\b|\())"
)
CALL = re.compile(r"\b([A-Za-z_$][\w$]*)\s*\(")


@dataclass(frozen=True)
class Selection:
    ranges: tuple
    characters: int
    linked_ranges: int


class Search:
    """Use splitlines(keepends=True) to charge for original line endings."""

    def __init__(self, documents, terms):
        self.docs = documents
        words = tuple(dict.fromkeys(t.casefold() for t in terms))
        if not words or not all(words):
            raise ValueError("Empty search")
        ranked = []
        definitions = defaultdict(list)
        uses = defaultdict(list)
        for path, lines in documents.items():
            hits = []
            for i, line in enumerate(lines):
                folded = line.casefold()
                score = sum(w in folded for w in words)
                if score:
                    hits.append((score, i))
                decl = DEF.search(line)
                if decl:
                    definitions[decl[1]].append((path, i))
                for m in CALL.finditer(line):
                    if not decl or m.start(1) != decl.start(1):
                        uses[m[1]].append((path, i))
            if hits:
                peak = max(s for s, _ in hits)
                ranked.append((-peak, -sum(s for s, _ in hits), path, hits))
        self.simple = []
        self.lexical = []
        self.edges = defaultdict(set)
        for rank, (_, _, path, hits) in enumerate(sorted(ranked)):
            peak = max(s for s, _ in hits)
            self.simple.append((path, next(i for s, i in hits if s == peak)))
            if rank >= 40:
                continue
            occupied = set()
            scores = dict((i, s) for s, i in hits)

            def priority(item, scores=scores):
                s, i = item
                return (-s, -sum(scores.get(j, 0) for j in range(i - 4, i + 5)), i)

            count = 0
            for s, i in sorted(hits, key=priority):
                if i in occupied:
                    continue
                self.lexical.append((rank + count * 4, -s, rank, path, i))
                occupied.update(range(i - 8, i + 9))
                count += 1
                if count >= 8:
                    break
        self.lexical.sort()
        for name, locations in definitions.items():
            refs = uses.get(name, ())
            if len(locations) != 1 or len(refs) > 24:
                continue
            target = locations[0]
            for ref in refs:
                self.edges[ref].add(target)
                self.edges[target].add(ref)

    def select(self, budget, mode="multi", *, headers=False):
        if (
            type(budget) is not int
            or budget < 0
            or mode not in ("single", "multi", "adaptive")
        ):
            raise ValueError("Invalid query settings")
        taken = defaultdict(set)
        ranges = []
        remaining = budget
        linked = 0

        def add(path, center, radius):
            nonlocal remaining
            lines = self.docs[path]
            seen = taken[path]
            # Fixed-width 1-based ranges make the heading cost independent of growth.
            overhead = len(f"{path}:0000000000-0000000000\n") + 1 if headers else 0
            if center in seen or len(lines[center]) + overhead > remaining:
                return False
            left, right = center, center + 1
            remaining -= len(lines[center]) + overhead
            for distance in range(1, radius + 1):
                if (
                    left == center - distance + 1
                    and left > 0
                    and left - 1 not in seen
                    and len(lines[left - 1]) <= remaining
                ):
                    left -= 1
                    remaining -= len(lines[left])
                if (
                    right == center + distance
                    and right < len(lines)
                    and right not in seen
                    and len(lines[right]) <= remaining
                ):
                    remaining -= len(lines[right])
                    right += 1
            seen.update(range(left, right))
            ranges.append((path, left, right))
            return True

        if mode == "single":
            for path, i in self.simple:
                if not remaining:
                    break
                add(path, i, 10)
        else:
            queue = deque()
            queued = set()
            next_link = 3
            for _, _, _, path, i in self.lexical:
                if not remaining:
                    break
                if mode == "adaptive" and len(ranges) >= next_link:
                    while queue:
                        p, k = queue.popleft()
                        if add(p, k, 4):
                            linked += 1
                            next_link = len(ranges) + 3
                            break
                if not add(path, i, 4) or mode == "multi":
                    continue
                _, lo, hi = ranges[-1]
                for j in sorted(range(lo, hi), key=lambda j: abs(i - j)):
                    for ref in sorted(self.edges.get((path, j), ())):
                        if ref not in queued:
                            queued.add(ref)
                            queue.append(ref)
            if mode == "adaptive":
                for p, k in queue:
                    if not remaining:
                        break
                    linked += int(add(p, k, 4))
        return Selection(tuple(ranges), budget - remaining, linked)
