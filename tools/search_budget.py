"""Local search budget experiment. Generate traces before consulting references."""

from time import perf_counter

from context_reader import Context
from search_misses import replay, require

CAPS = (2000, 4000, 6000, 8000)
MODES = ("single", "five", "adaptive2", "adaptive3", "adaptive4")


def trace(documents, terms, cap, mode):
    """Record only validated coordinates, lengths and timings, never source text."""
    require(type(cap) is int and cap in CAPS and mode in MODES)
    start = perf_counter()
    adaptive = mode.startswith("adaptive")
    if adaptive:
        reader = Context(documents, terms, cap, depth=int(mode[-1]))
        reader.run()
        raw = reader.steps
        total = reader.used
        status = reader.status
    else:
        n = 1 if mode == "single" else 5
        times = []
        _, out = replay(documents, terms, budget=cap, counts=(n,), timings=times)
        item = out[str(n)]
        raw = item["excerpts"]
        total = item["characters"]
        status = "fixed"
    elapsed = (perf_counter() - start) * 1000
    steps = []
    seen = set()
    repeats = 0
    for i, s in enumerate(raw):
        p = s["path"]
        a = s["start"] - int(adaptive)
        b = s["end"]
        require(p in documents and 0 <= a < b <= len(documents[p]))
        body = "\n".join(documents[p][a:b])
        header = f"{p} L{a + 1}" + (f"-{b}" if adaptive else "") + "\n"
        text = header + body + "\n"
        require((s["text"] if adaptive else header + s["text"] + "\n") == text)
        if adaptive:
            require(s["characters"] == len(text))
        for j in range(a, b):
            repeats += int((p, j) in seen)
            seen.add((p, j))
        steps.append(
            dict(
                path=p,
                start=a,
                end=b,
                chars=len(text),
                ms=s["ms"] if adaptive else times[i],
                reason=s.get("reason", "fixed"),
            )
        )
    require(sum(s["chars"] for s in steps) == total <= cap)
    return dict(
        cap=cap,
        mode=mode,
        steps=steps,
        chars=total,
        ms=elapsed,
        repeats=repeats,
        status=status,
    )


def sweep(documents, terms, offset=0):
    order = [(c, m) for c in CAPS for m in MODES]
    i = offset % len(order)
    return [trace(documents, terms, c, m) for c, m in order[i:] + order[:i]]
