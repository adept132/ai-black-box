"""Local source retrieval controls. Coordinates are zero-based."""

import re
import sqlite3
from collections import Counter, defaultdict


def tokens(text):
    return re.findall("[a-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text).lower())


def scan(docs, terms, ranked=False):
    hits = []
    for path in sorted(docs):
        lines = docs[path]
        scores = [sum(term in s.lower() for term in terms) for s in lines]
        if not any(scores):
            continue
        peak = max(scores)
        i = scores.index(peak) if ranked else next(i for i, v in enumerate(scores) if v)
        hits.append(((-peak, -sum(scores)) if ranked else (), path, i))
    return [(p, i) for _, p, i in sorted(hits)[:15]]


class FullText:
    def __init__(self, docs):
        self.db = sqlite3.connect(":memory:")
        self.db.execute(
            "create virtual table blocks using fts5(path UNINDEXED, pos UNINDEXED, body)"
        )
        for p, lines in docs.items():
            self.replace(p, lines, new=True)

    def replace(self, path, lines, new=False):
        if not new:
            self.db.execute("delete from blocks where path=?", (path,))
        self.db.executemany(
            "insert into blocks values(?,?,?)",
            (
                (path, i, " ".join(tokens("\n".join(lines[i : i + 16]))))
                for i in range(0, len(lines), 16)
            ),
        )
        self.db.commit()

    def search(self, terms):
        query = " OR ".join('"' + t + '"' for t in tokens(" ".join(terms)))
        if not query:
            return []
        hits = {}
        for p, i in self.db.execute(
            "select path,pos from blocks where blocks match ? order by rank,path,pos limit 200",
            (query,),
        ):
            hits.setdefault(p, int(i) + 7)
        return list(hits.items())[:15]


class Symbols:
    def __init__(self, docs):
        self.index = defaultdict(dict)
        self.names = {}
        for p, lines in docs.items():
            self.replace(p, lines)

    def replace(self, path, lines):
        for key in self.names.get(path, ()):
            self.index[key].pop(path, None)
        names = set()
        for i, line in enumerate(lines):
            for word in set(tokens(line)):
                names.add(word)
                self.index[word].setdefault(path, []).append(i)
        self.names[path] = names

    def search(self, terms):
        scores = defaultdict(Counter)
        for term in set(terms):
            for p, rows in self.index.get(term, {}).items():
                scores[p].update(rows)
        return [
            (p, i)
            for _, _, p, i in sorted(
                (
                    -max(c.values()),
                    -sum(c.values()),
                    p,
                    min(i for i, v in c.items() if v == max(c.values())),
                )
                for p, c in scores.items()
            )[:15]
        ]


def merge(primary, secondary):
    weights = Counter()
    centers = {}
    for seq in (primary, secondary):
        for i, (p, pos) in enumerate(seq):
            centers.setdefault(p, pos)
            weights[p] += 1 / (10 + i)
    return [
        (p, centers[p]) for p in sorted(weights, key=lambda p: (-weights[p], p))[:15]
    ]


def excerpts(docs, hits, budget=8000):
    out = []
    for p, pos in hits[:5]:
        lines = docs[p]
        if not lines:
            continue
        pos = min(max(pos, 0), len(lines) - 1)
        lo = max(0, pos - 10)
        hi = min(len(lines), pos + 11)
        while hi > lo:
            text = f"\n{p} L{lo + 1}\n" + "\n".join(lines[lo:hi]) + "\n"
            if len(text) <= budget:
                out.append((p, lo, hi, text))
                budget -= len(text)
                break
            if pos - lo >= hi - 1 - pos:
                lo += 1
            else:
                hi -= 1
    return out
