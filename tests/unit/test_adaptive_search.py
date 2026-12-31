from pathlib import Path

import pytest


@pytest.fixture
def search(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    from adaptive_search import Search

    return Search


def test_same_file_and_budget(search):
    lines = ["В·\r\n"] * 60
    lines[5] = lines[50] = "TARGET\n"
    q = search({"p": lines}, ["target"])
    assert len(q.select(200, "single").ranges) == 1
    assert len(q.select(200, "multi").ranges) == 2
    for n in range(210):
        for mode in ["single", "multi", "adaptive"]:
            result = q.select(n, mode)
            indices = [i for _, start, end in result.ranges for i in range(start, end)]
            assert len(indices) == len(set(indices))
            assert sum(len(lines[i]) for i in indices) == result.characters <= n


@pytest.mark.parametrize(
    "definition",
    ["def neighbor(x):", "export function neighbor(x) {", "const neighbor = (x) => x"],
)
def test_links(search, definition):
    docs = {"p": ["target(); neighbor(x)"], "f": [definition]}
    q = search(docs, ["target"])
    assert q.select(100, "multi").ranges == (("p", 0, 1),)
    a = q.select(100, "adaptive")
    assert a.linked_ranges == 1 and ("f", 0, 1) in a.ranges
    assert a == search(dict(reversed(list(docs.items()))), ["target"]).select(
        100, "adaptive"
    )
    docs["other"] = [definition]
    assert search(docs, ["target"]).select(100, "adaptive").linked_ranges == 0


def test_caller_and_no_recursive_expansion(search):
    q = search(
        {
            "caller": ["second(); first()"],
            "second": ["def second():"],
            "impl": ["def first():", "  return target"],
        },
        ["target"],
    )
    assert {p for p, _, _ in q.select(500, "adaptive").ranges} == {"caller", "impl"}
    assert not q.select(0).ranges
    with pytest.raises(ValueError):
        q.select(-1)
    with pytest.raises(ValueError):
        q.select(5, "unknown")
    with pytest.raises(ValueError):
        search({}, [])


def test_heading_budget(search):
    line = "target"
    size = len(f"p:0000000001-0000000001\n{line}\n")
    q = search({"p": [line]}, ["target"])
    assert q.select(size, headers=True).characters == size
    assert not q.select(size - 1, headers=True).ranges
