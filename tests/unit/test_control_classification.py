from collections import Counter

import pytest

from ai_black_box.analytics import Ledger


def usage(n):
    return dict(input_tokens=n, cached_input_tokens=0, output_tokens=0)


def control(last, total):
    return dict(
        type="event_msg",
        payload=dict(
            type="token_count",
            info=dict(last_token_usage=usage(last), total_token_usage=usage(total)),
        ),
    )


compact = dict(type="compacted")
started = dict(type="event_msg", payload=dict(type="task_started"))


def process(*events):
    book = Ledger.__new__(Ledger)
    book._similarity_key = None
    state = {"last": (5, 0, 0, 0)}
    counts = Counter()
    for n, event in enumerate(events):
        book.consume(state, event, n, counts)
    assert state["last"] == (5, 0, 0, 0)
    assert (
        counts["control_difference"]
        == counts["control_unexplained"] + counts["control_compaction_zero"]
    )
    return counts


def test_flat_control_survives_turn_boundary():
    c = process(control(5, 20), compact, started, control(0, 20), control(0, 20))
    assert c["control_difference"] == c["control_compaction_zero"] == 2


@pytest.mark.parametrize(
    "events",
    [
        [control(5, 20), control(0, 20)],
        [control(5, 20), compact, control(0, 21)],
        [control(5, 20), compact, control(1, 20)],
        [control(5, 20), compact, None, control(0, 20)],
        [control(5, 20), compact, control(0, None)],
        [control(5, 20), compact, control(None, 20), control(0, 20)],
        [compact, control(0, 20)],
    ],
)
def test_unexplained_controls(events):
    assert process(*events)["control_unexplained"] == 1
