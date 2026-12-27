from hypothesis import given
from hypothesis import strategies as st
from test_metrics import example

from ai_black_box.detectors import classify


def test_expected():
    rows = example().report()["calls"]
    assert [
        (len(v), sum(x["uncached"] for x in v))
        for k in "ABCD"
        for v in [[x for x in rows if x["class"] == k]]
    ] == [(1, 90001), (1, 50000), (2, 171000), (3, 5000)]
    assert [(r["call_index"], r["flags"]) for r in rows if r["flags"]] == [
        (3, ["quick_zero"]),
        (5, ["large_tool"]),
    ]


@given(
    st.sampled_from([0, 50000, 99999, 100000, 2**34]),
    st.integers(0, 100),
    st.sampled_from([1799999, 1800000]),
)
def test_thresholds(i, p, g):
    k = i * p // 100
    x = dict(
        input=i, cached=k, uncached=i - k, gap_ms=g, new_turn=True, compacted=False
    )
    classify(x)
    assert (x["class"] == "A") == (i >= 100000 and 4 * k < i and g >= 1800000)
    if x["class"] != "A":
        assert (x["class"] == "C") == (i - k >= 50000)
