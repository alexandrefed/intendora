"""`Break this goal down` is offered only on a Goal around the centre, the only goals Session 5 takes (brief T3). Written by the tester; the builder never edits tests/.

The day projection lists `break_down` for a Goal in state `goal`; Session 5 (`block`) takes a related goal of the centre only (`setup_position._related`: the Goals that support the centre Goal), so a Goal nested one level lower is refused as the scope
of that part (`this_part_needs_another_first`) and must not be offered the key either. The demo grid plus a Goal `g-inside` (`Knife skills`, with a test of done) supporting `g-meals` at position 4: `g-meals` and `g-pantry` are around the centre `g-kitchen`,
`g-inside` is not. Pinned: in the main day read `g-meals` and `g-pantry` list `break_down` and `g-inside` does not; in the read centred on `g-meals` `g-inside` does not either; and the part itself is refused for `g-inside` and accepted for `g-pantry`
(the GUARD: the rule the key must follow, green today and to stay green).
"""

import copy
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_setup_position import kept

from conftest import DEMO, mod
from intendora.ops import OpError

TZ = ZoneInfo("Europe/Lisbon")
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)


def inside_grid():
    grid = copy.deepcopy(json.loads(DEMO.read_text()))
    grid["nodes"].append(
        {
            "id": "g-inside", "type": "Goal", "title": "Knife skills", "test_of_done": "I dice an onion without looking up.",
            "important": False, "urgent": False, "owner": "person",
        }
    )  # fmt: skip
    grid["links"].append(
        {
            "type": "SUPPORTS", "from": "g-inside", "to": "g-meals", "reason": "Knife skills make suppers quick.",
            "position": 4, "rank": 4,
        }
    )  # fmt: skip
    return grid


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    mod("loader").load_grid(s, inside_grid(), now=LOADED_AT)
    yield s
    s.close()


def states(store, centre=None):
    day = mod("ops.day").read_day(store, actor="person", via="web", day=None, now=NOW, centre=centre)
    return {n["node_id"]: n for n in day["nodes"]}


def test_a_goal_around_the_centre_lists_break_down_and_a_goal_nested_below_one_does_not(store):
    nodes = states(store)
    assert nodes["g-inside"]["state"] == "goal" and nodes["g-inside"]["type"] == "goal", nodes[
        "g-inside"
    ]  # it is a live Goal like the others
    for around in ("g-meals", "g-pantry"):
        assert "break_down" in nodes[around]["actions"], (around, nodes[around]["actions"])
    assert "break_down" not in nodes["g-inside"]["actions"], nodes["g-inside"]["actions"]


def test_in_the_read_centred_on_a_goal_its_nested_goal_does_not_offer_it_either(store):
    nodes = states(store, centre="g-meals")
    assert "g-inside" in nodes, "the read centred on g-meals shows its child"
    assert "break_down" not in nodes["g-inside"]["actions"], nodes["g-inside"]["actions"]
    assert (
        "break_down" in states(store)["g-pantry"]["actions"]
    )  # the twin: the main read still offers it where it applies


def test_GUARD_session_5_is_refused_for_the_nested_goal_and_accepted_for_one_around_the_centre(store):  # noqa: N802
    kept(store, "centre", "ring")  # `block` needs the ring kept
    setup = mod("ops.setup_write")

    def open_block(scope):
        return setup.open_session(store, {"session": "block", "scope": scope}, actor="person", via="web", now=NOW)

    with pytest.raises(OpError) as refused:
        open_block("g-inside")
    assert refused.value.rule == "this_part_needs_another_first", (refused.value.rule, refused.value.message)
    assert open_block("g-pantry")["ok"] is True  # the twin: a goal around the centre
