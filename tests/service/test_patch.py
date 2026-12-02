"""Slice 2d: the patch that every write returns (architecture 9.3, AD-10). Written by the tester; the builder never edits tests/.

The contract, the names and the tester's choices are in the docstring of `support_record_and_patch.py`. The patch is the exact difference
between the day read before the write and the day read after it, so each test here computes that difference itself, from
two `read_day` calls with the same fixed `now`, and compares the patch with it. None of the three operations of 2d can
change a cell or a header field, so `cells` and `header` are pinned empty (a patch that carries the whole header fails).
"""

import pytest
from support_record_and_patch import (
    CLOCK_MON,
    CLOCK_TUE,
    MON,
    NOW_MON,
    NOW_TUE,
    ORIGIN,
    TUE,
    bad,
    counts,
    day_body,
    deliver,
    good,
    nodes_of,
    open_loaded,
    record,
    reverse,
)


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


@pytest.fixture
def tue(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_TUE)


def changed_ids(before, after):
    """The ids of the nodes whose state differs between two day reads: the difference the patch must equal."""
    b, a = nodes_of(before), nodes_of(after)
    assert set(b) == set(a), "the same squares are shown before and after"
    return sorted(i for i in a if a[i] != b[i])


def assert_exact_patch(patch, before, after, first_today=None):
    """`patch.nodes` is exactly the changed nodes, in their full new state, and applying it to `before` gives `after`.

    `first_today` (a node id) is for a write that moves the suggested square: the morning strip's `first_today` (the suggested square with its minimum) really changes then, so the patch header holds exactly `morning_strip`,
    its `first_today` naming that node and being the only part of the strip that differs, and nothing else in the header changes. Any other write changes no header (`{}`)."""
    expected = changed_ids(before, after)
    assert expected, "the write changed no square, so this check could not have failed"
    got = {n["node_id"]: n for n in patch["nodes"]}
    assert len(got) == len(patch["nodes"]), "a node appears once in the patch"
    assert sorted(got) == expected
    after_nodes = nodes_of(after)
    assert all(got[i] == after_nodes[i] for i in expected)
    assert len(expected) < len(after_nodes)  # the patch is a difference, not the whole day
    assert {**nodes_of(before), **got} == after_nodes
    moved = {k: v for k, v in after["header"].items() if before["header"].get(k) != v}
    wm = {
        "what_mattered_done"
    }  # the one other header field a Done may move (step 7e): when the day's first Done that matters is recorded
    assert patch["cells"] == []
    assert after["cells"] == before["cells"]
    if first_today is None:
        assert set(moved) <= wm, moved
        assert patch["header"] == moved  # so the patch is the exact difference
        return
    assert set(moved) <= {"morning_strip"} | wm, moved
    assert (
        patch["header"] == moved and patch["header"]["morning_strip"] == after["header"]["morning_strip"]
    )  # the strip, and at most 7e's field
    assert after["header"]["morning_strip"]["first_today"]["node_id"] == first_today
    assert before["header"]["morning_strip"]["first_today"]["node_id"] != first_today
    others = lambda h: {k: v for k, v in h.items() if k not in ({"morning_strip"} | wm)}  # noqa: E731
    assert others(after["header"]) == others(before["header"])
    strip = lambda h: {k: v for k, v in h["morning_strip"].items() if k != "first_today"}  # noqa: E731
    assert strip(after["header"]) == strip(before["header"])  # the rest of the strip is as it was


# ---------------------------------------------------------------- base_seq
def test_base_seq_is_the_seq_before_the_write_and_moves_with_each_write(mon, store):
    s0 = counts(store)[1]
    assert s0 > 0  # guard: the loaded grid already used some seq, so a base_seq of 0 would be wrong
    first = good(record(mon, "done", "h-daily"))
    assert first["patch"]["base_seq"] == s0 and first["seq"] == s0 + 1 == counts(store)[1]
    second = good(record(mon, "done", "h-weekdays"))
    assert second["patch"]["base_seq"] == first["seq"] and second["seq"] == s0 + 2
    undo = good(reverse(mon, second["events"][0]["id"]))
    assert undo["patch"]["base_seq"] == second["seq"] and undo["seq"] == s0 + 3 == counts(store)[1]


# ---------------------------------------------------------------- nodes: exactly what differs, for each kind of write
CASES = {
    "done_on_a_habit": ("mon", lambda c: record(c, "done", "h-daily")),
    "done_in_a_time_slot": ("mon", lambda c: record(c, "done", "h-slots", time_slot="Morning")),
    "skipped_in_a_time_slot": ("mon", lambda c: record(c, "skipped", "h-slots", time_slot="Evening")),
    "done_on_a_step": ("mon", lambda c: record(c, "done", "s-placed")),
    "skipped_step": ("mon", lambda c: record(c, "skipped", "s-placed")),
    "done_on_the_quest": ("mon", lambda c: record(c, "done", "q-trip")),
    "skip_on_the_quest": ("mon", lambda c: record(c, "skipped", "q-trip")),
    "delivered": ("mon", lambda c: deliver(c, "q-trip")),
    "planned_today": ("tue", lambda c: record(c, "planned_today", "h-monthly")),
    "extra": ("tue", lambda c: record(c, "extra", "h-monthly")),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_patch_nodes_are_exactly_the_nodes_whose_state_differs(request, store, case):
    which, make = CASES[case]
    c = request.getfixturevalue(which)
    day, now = (MON, NOW_MON) if which == "mon" else (TUE, NOW_TUE)
    before = day_body(store, day, now)
    n0 = counts(store)
    body = good(make(c))
    assert counts(store) == (n0[0] + 1, n0[1] + 1)
    after = day_body(store, day, now)
    assert body["patch"]["base_seq"] == before["seq"] == n0[1] and after["seq"] == body["seq"]
    assert_exact_patch(body["patch"], before, after)


def test_a_write_to_one_square_leaves_every_other_square_out_of_the_patch(mon, store):
    before = day_body(store)
    body = good(record(mon, "done", "h-weekdays"))
    assert [n["node_id"] for n in body["patch"]["nodes"]] == [
        "h-weekdays"
    ]  # not h-slots: it stays the suggested square
    assert nodes_of(day_body(store))["h-slots"] == nodes_of(before)["h-slots"]


# ---------------------------------------------------------------- the suggested square moves in the same patch
def test_finishing_the_suggested_square_puts_it_and_the_new_suggested_square_in_the_patch(mon, store):
    start = day_body(store)
    assert [i for i, n in nodes_of(start).items() if n["suggested_next"]] == [
        "h-slots"
    ]  # guard: important and urgent, 2 slots

    half = good(
        record(mon, "done", "h-slots", time_slot="Morning")
    )  # twin: not finished, so the next square does not move
    assert [n["node_id"] for n in half["patch"]["nodes"]] == ["h-slots"]
    assert half["patch"]["nodes"][0]["suggested_next"] is True
    middle = day_body(store)
    assert_exact_patch(half["patch"], start, middle)

    finish = good(record(mon, "done", "h-slots", time_slot="Evening"))
    after = day_body(store)
    ids = sorted(n["node_id"] for n in finish["patch"]["nodes"])
    assert ids == ["h-count2", "h-slots"]
    by_id = {n["node_id"]: n for n in finish["patch"]["nodes"]}
    assert by_id["h-slots"]["suggested_next"] is False and by_id["h-slots"]["done_today"] == 2
    assert by_id["h-count2"]["suggested_next"] is True
    assert [i for i, n in nodes_of(after).items() if n["suggested_next"]] == ["h-count2"]
    assert_exact_patch(finish["patch"], middle, after, first_today="h-count2")
    assert finish["patch"]["base_seq"] == half["seq"]


def test_undoing_the_finishing_done_hands_the_suggested_square_back_in_the_patch(mon, store):
    good(record(mon, "done", "h-slots", time_slot="Morning"))
    finish = good(record(mon, "done", "h-slots", time_slot="Evening"))
    before = day_body(store)
    assert [i for i, n in nodes_of(before).items() if n["suggested_next"]] == ["h-count2"]
    undo = good(reverse(mon, finish["events"][0]["id"]))
    after = day_body(store)
    assert sorted(n["node_id"] for n in undo["patch"]["nodes"]) == ["h-count2", "h-slots"]
    assert [i for i, n in nodes_of(after).items() if n["suggested_next"]] == ["h-slots"]
    assert undo["patch"]["base_seq"] == finish["seq"]
    assert_exact_patch(undo["patch"], before, after, first_today="h-slots")


# ---------------------------------------------------------------- what is not a write has no patch
def test_a_refused_write_returns_no_patch_and_the_next_patch_starts_from_the_same_seq(mon, store):
    first = good(record(mon, "done", "s-placed"))
    before = counts(store)
    bad(record(mon, "done", "s-placed"), 409, "a_step_is_done_once")  # the refusal body has no `patch`: bad() checks it
    assert counts(store) == before
    nxt = good(record(mon, "done", "h-daily"))
    assert nxt["patch"]["base_seq"] == first["seq"]  # the refused write took no seq
