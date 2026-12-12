"""Slice 2c: how a square is described: its label, its badge, its state, its cell (architecture 9.3, Appendix C B10).
Written by the tester; the builder never edits tests/. The brief fixed the names, not the arguments; these are the forms
the tests use, so the builder reads them here:

    intendora.view.label(state) -> str
        `state` is a dict with `title`, `type` (lowercase), `target`, `done_today` and `time_slots`
        (a list of {"name", "status"}, "pending", "done" or "skipped"). The words are
        "<title>, <Type>, <done_today> of <target> today" then ", <slot name> <status>" for each slot in order.
    intendora.view.node_state(node, *, target, done_today, state, **more) -> dict
        `node` is {"id", "type" ("Habit", "Step", ...), "title", "important", "urgent", and optionally "icon"}.
        Every key of `more` is optional with the default of architecture 9.3: time_slots [], next_step None,
        ready False, waiting_ack False, through_ai False, suggested_next False, goal_colour None, actions [], seq 0.
        The result has exactly the keys of the 9.3 example (node_id, type, state, title, icon, priority, target,
        done_today, level, badge, time_slots, next_step, ready, waiting_ack, through_ai, suggested_next, goal_colour,
        label, actions, seq): `type` lowercase, `priority` one of iu, i, u, n from important and urgent, `level` the
        min(done_today, target) / target (0 when target is 0), `badge` as in "Node state" of the slice plan, and `label`
        made by `label`.
    intendora.view.cell_of(block, inner) -> "<row>-<col>"
        `block` and `inner` are READING indexes (0 to 8): `block` is 4 for the centre block and READING_INDEX[p] for a
        related Goal at position p; `inner` is READING_INDEX[child position], or 4 for the block's own Goal (B10).
"""

import pytest

from conftest import mod

READ = {
    "title": "Read",
    "type": "habit",
    "target": 2,
    "done_today": 1,
    "time_slots": [{"name": "Morning", "status": "skipped"}, {"name": "Evening", "status": "done"}],
}


def node(**kw):
    return {"id": "h-read", "type": "Habit", "title": "Read", "important": True, "urgent": False, **kw}


def state_of(target, done_today, **kw):
    return mod("view").node_state(node(), target=target, done_today=done_today, state="active", **kw)


# ---------------------------------------------------------------- the label
def test_the_label_of_the_read_habit_is_the_one_in_the_architecture():
    assert mod("view").label(READ) == "Read, Habit, 1 of 2 today, Morning skipped, Evening done"


def test_the_label_follows_the_slots_and_the_count_it_is_given():
    v = mod("view")
    swapped = {**READ, "time_slots": [{"name": "Morning", "status": "done"}, {"name": "Evening", "status": "skipped"}]}
    assert v.label(swapped) == "Read, Habit, 1 of 2 today, Morning done, Evening skipped"
    both = {
        **READ,
        "done_today": 2,
        "time_slots": [{"name": "Morning", "status": "done"}, {"name": "Evening", "status": "done"}],
    }
    assert v.label(both) == "Read, Habit, 2 of 2 today, Morning done, Evening done"
    other = {**READ, "title": "Walk", "type": "step", "target": 1, "done_today": 0, "time_slots": []}
    assert v.label(other).startswith("Walk, Step, 0 of 1 today")


@pytest.mark.parametrize("typ", ["goal", "milestone"])
def test_a_goal_or_a_milestone_is_named_without_a_count(typ):
    assert (
        mod("view").label({"title": "Half in 1:55", "type": typ, "done_today": 0, "target": 0})
        == f"Half in 1:55, {typ.capitalize()}"
    )


def test_a_square_due_no_time_today_is_named_without_a_count():
    assert mod("view").label({"title": "Walk", "type": "step", "done_today": 0, "target": 0}) == "Walk, Step"


def test_node_state_carries_the_label_in_its_label_key():
    s = mod("view").node_state(node(), target=2, done_today=1, state="active", time_slots=READ["time_slots"])
    assert s["label"] == "Read, Habit, 1 of 2 today, Morning skipped, Evening done"


# ---------------------------------------------------------------- the badge and the level
@pytest.mark.parametrize(
    "target, done, badge, level",
    [
        (2, 1, "1/2", 0.5),
        (2, 0, "0/2", 0),
        (2, 2, "2/2", 1),
        (1, 1, "1/1", 1),
        (1, 2, "1+", 1),  # above the target: t+, the level stays at 1
        (2, 3, "2+", 1),
        (0, 0, "0 due", 0),
    ],
)
def test_badge_and_level_follow_the_target(target, done, badge, level):
    s = state_of(target, done)
    assert (s["badge"], s["level"]) == (badge, level)
    assert s["target"] == target and s["done_today"] == done


def test_the_two_forms_differ_so_a_constant_cannot_pass():
    assert state_of(1, 1)["badge"] != state_of(1, 2)["badge"]
    assert state_of(0, 0)["badge"] != state_of(1, 0)["badge"]


# ---------------------------------------------------------------- the other fields
NINE_THREE = {
    "node_id", "type", "state", "title", "icon", "image", "priority", "target", "done_today", "level", "badge", "time_slots",
    "next_step", "ready", "waiting_ack", "through_ai", "suggested_next", "goal_colour", "goal_kind", "label", "actions", "seq",
    "undo_event_id", "ack_event_id", "ai_name", "even_just", "owner",
}  # fmt: skip


def test_node_state_has_exactly_the_keys_of_9_3_and_the_defaults():
    s = state_of(1, 0)
    assert set(s) == NINE_THREE
    assert (s["node_id"], s["type"], s["title"], s["state"]) == ("h-read", "habit", "Read", "active")
    assert (s["next_step"], s["ready"], s["waiting_ack"], s["through_ai"], s["suggested_next"], s["goal_colour"]) == (
        None, False, False, False, False, None)  # fmt: skip
    assert (s["time_slots"], s["actions"], s["seq"]) == ([], [], 0)
    assert s["undo_event_id"] is None  # slice 2k: the one key 9.3 gains, null by default
    assert s["ack_event_id"] is None  # slice 2l: the next one, null by default
    assert s["ai_name"] is None and s["even_just"] is None  # the panel's own facts, null by default


def test_the_extras_it_is_given_are_kept():
    s = state_of(
        2, 1, seq=4182, waiting_ack=True, through_ai=True, suggested_next=True, ready=True, goal_colour="#336699",
        next_step={"node_id": "s-two", "title": "Two"}, actions=["done", "details"], undo_event_id="e-77",
        ack_event_id="e-78",
    )  # fmt: skip
    assert (s["seq"], s["waiting_ack"], s["through_ai"], s["suggested_next"], s["ready"]) == (
        4182,
        True,
        True,
        True,
        True,
    )
    assert (s["goal_colour"], s["next_step"], s["actions"]) == (
        "#336699",
        {"node_id": "s-two", "title": "Two"},
        ["done", "details"],
    )
    assert s["undo_event_id"] == "e-77"
    assert s["ack_event_id"] == "e-78"


@pytest.mark.parametrize(
    "important, urgent, code", [(True, True, "iu"), (True, False, "i"), (False, True, "u"), (False, False, "n")]
)
def test_priority_is_the_code_of_important_and_urgent(important, urgent, code):
    s = mod("view").node_state(node(important=important, urgent=urgent), target=1, done_today=0, state="active")
    assert s["priority"] == code


@pytest.mark.parametrize("typ", ["Goal", "Milestone", "Quest", "Step", "Habit"])
def test_the_type_is_lowercase(typ):
    s = mod("view").node_state(node(type=typ), target=0, done_today=0, state="resting")
    assert s["type"] == typ.lower() and s["state"] == "resting"


# ---------------------------------------------------------------- the cell (B10)
@pytest.mark.parametrize(
    "block, inner, cell",
    [
        (4, 4, "5-5"),  # the centre
        (4, 0, "4-4"),  # a related Goal at position 1, in the centre block
        (0, 4, "2-2"),  # and in its own block
        (0, 0, "1-1"),
        (8, 8, "9-9"),
        (2, 6, "3-7"),
        (6, 2, "7-3"),
        (1, 4, "2-5"),
        (4, 1, "4-5"),
    ],
)
def test_cell_of_follows_the_formula_of_b10(block, inner, cell):
    assert mod("view").cell_of(block, inner) == cell


def test_cell_of_gives_81_different_cells_one_for_each_row_and_column():
    cells = [mod("view").cell_of(b, i) for b in range(9) for i in range(9)]
    assert len(set(cells)) == 81
    assert {c for c in cells} == {f"{r}-{c}" for r in range(1, 10) for c in range(1, 10)}


def test_a_related_goal_at_each_position_lands_where_the_reading_index_table_puts_it():
    ri = mod("model").READING_INDEX
    expected = {1: ("4-4", "2-2"), 2: ("4-5", "2-5"), 3: ("4-6", "2-8"), 4: ("5-6", "5-8"),
                5: ("6-6", "8-8"), 6: ("6-5", "8-5"), 7: ("6-4", "8-2"), 8: ("5-4", "5-2")}  # fmt: skip
    assert len(expected) == 8
    for p, (in_centre, own) in expected.items():
        assert mod("view").cell_of(4, ri[p]) == in_centre, p
        assert mod("view").cell_of(ri[p], 4) == own, p


def test_node_state_names_the_goal_kind_for_the_page():
    """GR48 B: the page names a pillar lasting or finishing from the app's own rule; any other node has no pillar kind."""
    base = {"id": "g", "type": "Goal", "title": "Health"}
    assert (
        mod("view").node_state({**base, "role": "pillar"}, target=0, done_today=0, state="open")["goal_kind"]
        == "lasting"
    )
    assert (
        mod("view").node_state({**base, "role": "pillar", "lasting": False}, target=0, done_today=0, state="open")[
            "goal_kind"
        ]
        == "finishing"
    )
    assert mod("view").node_state(base, target=0, done_today=0, state="open")["goal_kind"] is None


def test_node_state_names_the_main_goal_for_the_page():
    """W10: the main goal is named as such wherever its panel opens, including from its own 3x3."""
    node = {"id": "c", "type": "Goal", "title": "Half-marathon", "role": "centre"}
    assert mod("view").node_state(node, target=0, done_today=0, state="open")["goal_kind"] == "main"


def test_a_count_never_passes_its_number_for_the_day_in_the_square_label():
    v = mod("view")
    past = {**READ, "target": 1, "done_today": 3, "time_slots": []}
    assert v.label(past) == "Read, Habit, 1 of 1 today"
