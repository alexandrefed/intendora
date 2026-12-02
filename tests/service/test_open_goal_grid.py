"""Slice 7d (service part): which Goals offer `Open goal grid`, and what the day read centred on a Goal gives the page.
Written by the tester; the builder never edits tests/.

Story 5.6: a Goal at least one of whose positioned children has positioned children of its own offers `Open goal grid`; a Goal
without one does not. The action is a new word of the day projection's `actions` vocabulary, `open_goal_grid`, listed after
`open_block` (which stays first: it is the first row of the panel). Derived: a node waiting for a position is not positioned, so
it does not make a grandchild; the main centre Goal and the Goal at the centre of the grid being read do not offer to open the
grid they are already at; a Milestone does not (its actions stay `details`, `why`, `history`, as slice 7a1 pins).

The demo grid: g-meals has the positioned child m-cook-three, which has the positioned child m-shop-list. g-pantry's only
child (s-clean-out) and g-health and g-guests have none. g-kitchen is the centre Goal.

Tests marked GUARD pass before the builder: the read centred on a Goal is slice 2l's, they stay here so a builder cannot break
what the page will be built on.
"""

import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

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


def states(store, centre=None):
    day = mod("ops.day").read_day(store, actor="person", via="web", day=None, now=NOW, centre=centre)
    return {n["node_id"]: n for n in day["nodes"]}, day


def test_a_goal_with_a_positioned_grandchild_offers_open_goal_grid_after_open_block(store):
    nodes, _ = states(store)
    actions = nodes["g-meals"]["actions"]
    assert "open_goal_grid" in actions, actions
    assert actions[0] == "open_block" and actions.index("open_goal_grid") == 1, actions


@pytest.mark.parametrize("node_id", ["g-pantry", "g-health", "g-guests", "g-kitchen", "m-cook-three", "m-dinner-party"])
def test_a_goal_without_a_grandchild_the_centre_goal_and_a_milestone_do_not_offer_it(store, node_id):
    nodes, _ = states(store)
    assert "open_goal_grid" not in nodes[node_id]["actions"], (node_id, nodes[node_id]["actions"])


def test_the_other_actions_of_a_goal_are_unchanged(store):
    nodes, _ = states(store)
    assert [a for a in nodes["g-meals"]["actions"] if a != "open_goal_grid"] == [
        "open_block", "break_down", "confirm_achieved", "add_successor", "details", "why", "history",
    ]  # fmt: skip
    assert nodes["g-pantry"]["actions"] == [
        "open_block",
        "break_down",
        "confirm_achieved",
        "add_successor",
        "details",
        "why",
        "history",
    ]  # twin: no row, nothing else moved


def test_a_grandchild_that_waits_for_a_position_does_not_count(store):
    nodes, _ = states(store)
    assert "open_goal_grid" in nodes["g-meals"]["actions"]  # twin: with the grandchild positioned it is offered
    rows = store.query(
        "MATCH (:Node {id:'m-shop-list'})-[r:SUPPORTS]->(:Node {id:'m-cook-three'}) SET r.waiting = true RETURN count(r) AS n"
    )
    assert rows[0]["n"] == 1
    nodes, _ = states(store)
    assert "open_goal_grid" not in nodes["g-meals"]["actions"], nodes["g-meals"]["actions"]


def test_the_goal_at_the_centre_of_the_grid_being_read_does_not_offer_to_open_it(store):
    nodes, day = states(store, centre="g-meals")
    assert "open_goal_grid" not in nodes["g-meals"]["actions"], nodes["g-meals"]["actions"]
    assert {c["cell"]: c["node_id"] for c in day["cells"]}["5-5"] == "g-meals"


def test_GUARD_the_day_read_centred_on_a_goal_has_that_goal_at_5_5_and_its_children_around_it(store):  # noqa: N802
    nodes, day = states(store, centre="g-meals")
    cells = {c["cell"]: c["node_id"] for c in day["cells"]}
    assert len(day["cells"]) == 81 and cells["5-5"] == "g-meals"
    ring = {cells[k] for k in ("4-4", "4-5", "4-6") if cells[k]}
    assert ring == {"m-cook-three", "h-cook-supper", "h-prep"}, (
        ring
    )  # its children are the related goals, in their order
    assert set(nodes) >= ring | {"g-meals", "m-shop-list"}
