"""`not_broken_down`: the day answer says which live Goal is not broken down yet (EXPERIENCE.md line 192 "Live Goal not yet broken down ... `Not broken down yet`, shown while the block has no Milestone and no
Step"). Written by the tester; the builder never edits tests/.

Pinned (the page's day read, `GET /api/day`, the one the header and the cells come from):
    * each live Goal node (state `goal`) carries `not_broken_down`, true or false: true while no Milestone and no Step is under it; Habits placed in its block do not count;
    * a Goal that is not live (parked, achieved) and every node that is not a Goal carry no such key;
    * adding a Milestone or a Step under a Goal makes it false in the next day read; taking that node away (`archive_node`) makes it true again;
    * the centre Goal (state `centre`) carries NO such key, in the day answer and in the projection around another centre: its block holds the related Goals, never Milestones or Steps, so the rule would always say true;
    * the key widens the node key set of `test_read_day.py` by exactly that one key, on those nodes only;
    * the connector's other reads (`read_node`, `read_grid`, `goal_chain`) do not carry it.
The grid is `day_grid()`: g-a holds Habits, a Quest and a Step (broken down), g-b Habits and a Step, g-c to g-g nothing, g-park is parked; the Goals are given children with the real `create_node`.
"""

import json

import pytest
from support_connector_serve import call_json, connect, live_app
from support_record_and_patch import CLOCK_MON, ORIGIN, good, new_key, open_loaded, post

KEY = "not_broken_down"
MILESTONE_FIELDS = {"test_of_done": "All of it is done.", "target_date": "2027-03-31"}


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def nodes(page):
    r = page.get("/api/day")
    assert r.status_code == 200, r.text
    return {n["node_id"]: n for n in r.json()["nodes"]}


def add(page, typ, parent, title, waiting=False, **fields):
    """`waiting`: the new node waits for a position (the centre's eight positions are full: a ninth must wait or swap)."""
    out = good(
        post(
            page,
            "create_node",
            {
                "type": typ,
                "title": title,
                "parent_id": parent,
                "fields": fields,
                "reason": f"{title} helps {parent}",
                "idempotency_key": new_key(),
                **({"waiting": True} if waiting else {}),
            },
        )
    )
    return out["result"]["node_id"]


def habit(page, parent, title="A habit"):
    return add(page, "Habit", parent, title, minimum="One minute.")


def milestone(page, parent, title="A milestone", waiting=False):
    return add(page, "Milestone", parent, title, waiting=waiting, **MILESTONE_FIELDS)


def archive(page, node_id):
    good(post(page, "archive_node", {"node_id": node_id, "idempotency_key": new_key()}))


# ---------------------------------------------------------------- who carries the key
def test_a_live_goal_with_nothing_under_it_is_not_broken_down(page):
    assert nodes(page)["g-d"][KEY] is True


def test_habits_placed_in_the_block_do_not_count(page):
    habit(page, "g-c", "First habit")
    habit(page, "g-c", "Second habit")
    assert nodes(page)["g-c"][KEY] is True


def test_a_goal_that_already_has_a_step_or_a_milestone_is_broken_down(page):
    states = nodes(page)
    assert states["g-a"][KEY] is False  # a Step (and a Quest with Steps) under it
    assert states["g-b"][KEY] is False  # a Step under it


def test_a_parked_goal_and_every_node_that_is_not_a_goal_carry_no_key(page):
    states = nodes(page)
    assert states["g-park"]["state"] == "parked" and KEY not in states["g-park"]
    others = [s for s in states.values() if s["type"] != "goal"]
    assert others and all(KEY not in s for s in others), [s["node_id"] for s in others if KEY in s]
    live_goals = [s for s in states.values() if s["type"] == "goal" and s["state"] == "goal"]
    assert live_goals and all(isinstance(s.get(KEY), bool) for s in live_goals), [
        s["node_id"] for s in live_goals if KEY not in s
    ]


# ---------------------------------------------------------------- adding and taking away
def test_adding_a_milestone_makes_it_false_in_the_next_read_and_taking_it_away_makes_it_true_again(page):
    habit(page, "g-c")
    assert nodes(page)["g-c"][KEY] is True
    made = milestone(page, "g-c")
    assert nodes(page)["g-c"][KEY] is False
    archive(page, made)
    assert nodes(page)["g-c"][KEY] is True


def test_adding_a_step_makes_it_false_in_the_next_read_and_taking_it_away_makes_it_true_again(page):
    habit(page, "g-e")
    assert nodes(page)["g-e"][KEY] is True
    made = add(page, "Step", "g-e", "A step")
    assert nodes(page)["g-e"][KEY] is False
    archive(page, made)
    assert nodes(page)["g-e"][KEY] is True


def test_another_goal_is_not_touched_by_a_write_under_its_neighbour(page):
    milestone(page, "g-c")
    assert nodes(page)["g-d"][KEY] is True and nodes(page)["g-c"][KEY] is False


def test_the_write_under_a_goal_that_is_undone_by_its_own_handle_also_restores_the_key(page):
    """Where the creation carries an undo handle, reversing it counts as taking the node away."""
    made = post(
        page,
        "create_node",
        {
            "type": "Step",
            "title": "Undoable",
            "parent_id": "g-f",
            "fields": {},
            "reason": "It helps g-f.",
            "idempotency_key": new_key(),
        },
    )
    body = good(made)
    assert nodes(page)["g-f"][KEY] is False
    if body.get("undo"):
        good(post(page, "reverse_event", {"event_id": body["undo"]["event_id"], "idempotency_key": new_key()}))
    else:
        archive(page, body["result"]["node_id"])
    assert nodes(page)["g-f"][KEY] is True


# ---------------------------------------------------------------- the centre
def test_the_centre_goal_carries_no_key_whatever_is_under_it_and_a_goal_beside_it_still_does(page):
    states = nodes(page)
    assert states["g-centre"]["state"] == "centre" and KEY not in states["g-centre"]
    assert isinstance(states["g-c"][KEY], bool), "the twin: a live related Goal carries it"
    made = milestone(
        page, "g-centre", "A milestone of the centre", waiting=True
    )  # the centre's eight positions are full
    assert KEY not in nodes(page)["g-centre"], "a Milestone under the centre made it appear"
    archive(page, made)
    assert KEY not in nodes(page)["g-centre"]


def test_in_the_projection_around_the_centre_goal_the_centre_carries_no_key_and_the_goals_around_it_do(page):
    r = page.get("/api/day", params={"centre": "g-centre"})
    assert r.status_code == 200, r.text
    states = {n["node_id"]: n for n in r.json()["nodes"]}
    centres = [s for s in states.values() if s["state"] == "centre"]
    assert [s["node_id"] for s in centres] == ["g-centre"], "the projection around the centre must hold the centre node"
    assert KEY not in centres[0], centres[0]
    goals = [s for s in states.values() if s["type"] == "goal" and s["state"] == "goal"]
    assert goals and all(isinstance(s.get(KEY), bool) for s in goals), "the live Goals around it still carry the key"


# ---------------------------------------------------------------- the connector's other reads are unchanged
def test_the_connectors_node_grid_and_chain_reads_do_not_carry_the_key(tmp_path):
    from support_connector_serve import make_store

    s = make_store(tmp_path / "c")
    token, _ = connect(s)
    live = live_app(s)
    try:
        for name, args in (
            ("read_node", {"node_id": "g-c"}),
            ("read_grid", {"node_id": "g-a"}),
            ("goal_chain", {"node_id": "g-a"}),
        ):
            assert KEY not in json.dumps(call_json(live, token, name, args)), name
    finally:
        live.stop()
        s.close()
