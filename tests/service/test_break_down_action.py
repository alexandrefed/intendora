"""`break_down`: the day answer's actions for a live Goal include it (13b2's `Break this goal down` key; the panel's keys are exactly the server's action list, `test_panel_keys_and_words.py`). Written by the tester; the builder never edits tests/.

Pinned: a Goal whose state is `goal` and that is not the centre lists `break_down` right after the keys that open it (`open_block`, then `open_goal_grid` when it has one), before `confirm_achieved`; no other node carries it (the centre Goal, a parked Goal, a Milestone, a Quest, a Step, a Habit);
the rest of a Goal's list is as it was (`test_open_goal_grid.py` and the action vocabulary of `test_read_day.py` are widened by that one word and nothing else). The panel keeps `Break this goal down` where `test_panel_sheet.py` expects it.
"""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_record_and_patch import open_loaded

from conftest import DEMO, mod

TZ = ZoneInfo("Europe/Lisbon")
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    mod("loader").load_grid(s, json.loads(DEMO.read_text()), now=LOADED_AT)
    yield s
    s.close()


def states(store):
    day = mod("ops.day").read_day(store, actor="person", via="web", day=None, now=NOW)
    return {n["node_id"]: n for n in day["nodes"]}


def test_a_live_goal_lists_break_down_right_after_the_keys_that_open_it(store):
    nodes = states(store)
    # GR32: g-meals and g-pantry are pillars, which are never reached: they offer no Confirm achieved and no What comes next
    assert nodes["g-meals"]["actions"] == [
        "open_block", "open_goal_grid", "break_down", "details", "why", "history",
    ]  # fmt: skip
    assert nodes["g-pantry"]["actions"] == [  # a goal set aside for later is still reached, so it keeps both
        "open_block",
        "break_down",
        "confirm_achieved",
        "add_successor",
        "details",
        "why",
        "history",
    ]
    for node_id, node in nodes.items():
        if node["type"] == "goal" and node["state"] == "goal" and node_id != "g-kitchen":
            actions = node["actions"]
            opens = [i for i, a in enumerate(actions) if a in ("open_block", "open_goal_grid")]
            assert "break_down" in actions and actions.index("break_down") == max(opens) + 1, (node_id, actions)


def test_no_other_node_carries_it_not_the_centre_not_a_milestone_a_quest_a_step_or_a_habit(store):
    nodes = states(store)
    assert nodes["g-kitchen"]["state"] == "centre" and "break_down" not in nodes["g-kitchen"]["actions"]  # the centre
    carrying = sorted(i for i, n in nodes.items() if "break_down" in n["actions"])
    assert carrying == ["g-health", "g-meals", "g-pantry"], carrying  # the twin: the live Goals do
    assert nodes["g-guests"]["state"] == "parked"  # a parked Goal does not
    kinds = {n["type"] for i, n in nodes.items() if i not in carrying}
    assert {"milestone", "quest", "step", "habit"} <= kinds


def test_a_parked_goal_does_not_carry_it(tmp_path):
    s = open_loaded(tmp_path / "day")
    try:
        nodes = states(s)
        parked = [i for i, n in nodes.items() if n["type"] == "goal" and n["state"] == "parked"]
        live = [i for i, n in nodes.items() if n["type"] == "goal" and n["state"] == "goal" and i != "g-centre"]
        assert parked and live, (parked, live)  # the grid has both
        assert all("break_down" not in nodes[i]["actions"] for i in parked)
        assert all("break_down" in nodes[i]["actions"] for i in live)
        assert "break_down" not in nodes["g-centre"]["actions"]
    finally:
        s.close()
