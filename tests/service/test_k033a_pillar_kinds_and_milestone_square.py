"""GR37: a pillar is lasting (kept up for good) or finishing (finished, then replaced), and a Milestone's square works as a Quest's.

A lasting pillar has no test of done, no successor, and is never ready or confirmed (0.3.2's rules, GR32, now for this kind only). A finishing
pillar has a test of done, can be confirmed reached, and the next pillar named takes its square. A pillar with no `lasting` is a lasting one.
Each refusal sits beside the allowed twin that shows it is not a blanket one.
"""

import copy

import pytest
from support_edit_node_link import version_of
from support_g_world import refusal_of
from support_record_and_patch import NOW_MON, NOW_TUE, TUE, day_body, new_key, nodes_of

from conftest import mod

SETTINGS = {
    "time_zone": "Europe/Paris",
    "day_start": "04:00",
    "daily_time": None,
    "worst_day": [],
    "review_weekday": "sunday",
    "grid_time_and_place": None,
    "morning_sentence": None,
}


def _step(node_id, title):
    return {"id": node_id, "type": "Step", "title": title}


def _up(node_id, parent, position, reason="It is part of it."):
    return {"type": "SUPPORTS", "from": node_id, "to": parent, "reason": reason, "position": position}


GRID = {
    "format": "intendora-grid/1",
    "settings": SETTINGS,
    "nodes": [
        {
            "id": "g-main",
            "type": "Goal",
            "title": "Run a mountain race",
            "centre": True,
            "test_of_done": "I finish the race.",
            "target_date": "2027-09-01",
        },
        {"id": "g-legs", "type": "Goal", "title": "Strong legs"},
        {
            "id": "g-gear",
            "type": "Goal",
            "title": "Choose the gear",
            "role": "pillar",
            "lasting": False,
            "test_of_done": "I own every item on the list.",
            "target_date": "2027-03-01",
        },
        {
            "id": "g-route",
            "type": "Goal",
            "title": "Study the route",
            "role": "pillar",
            "predecessor_id": "g-gear",
            "lasting": False,
            "test_of_done": "I know every climb.",
            "placement_reason": "Once the gear is chosen, the route is next.",
        },
        {
            "id": "m-gear",
            "type": "Milestone",
            "title": "Order the boots",
            "test_of_done": "The boots are here.",
            "target_date": "2027-02-01",
        },
        {
            "id": "m-hills",
            "type": "Milestone",
            "title": "Climb a hill",
            "test_of_done": "I climb it without stopping.",
            "target_date": "2027-03-01",
            "daily_target": 2,
        },
        _step("s-a", "Pick a hill"),
        {
            "id": "q-x",
            "type": "Quest",
            "title": "Train the climb",
            "result": "I climb twice a week.",
            "daily_target": 1,
        },
        _step("s-q1", "Climb with a light pack"),
        _step("s-q2", "Climb with the full pack"),
        _step("s-b", "Climb it for the test"),
        {
            "id": "h-stretch",
            "type": "Habit",
            "title": "Stretch",
            "minimum": "One stretch",
            "daily_target": 1,
            "mode": "count",
            "time_slots": [],
            "schedule": {"kind": "daily"},
        },
    ],
    "links": [
        _up("g-legs", "g-main", 1),
        _up("g-gear", "g-main", 2),
        _up("m-hills", "g-legs", 1),
        _up("m-gear", "g-gear", 1),
        _up("s-a", "m-hills", 1),
        _up("q-x", "m-hills", 2),
        _up("s-b", "m-hills", 3),
        _up("h-stretch", "g-legs", 2),
        {"type": "STEP_OF", "step": "s-q1", "quest": "q-x", "pos": 1},
        {"type": "STEP_OF", "step": "s-q2", "quest": "q-x", "pos": 2},
    ],
}


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(s, GRID)
    yield s
    s.close()


def person(fn, store, body, now=NOW_MON):
    return fn(store, {**body, "idempotency_key": new_key()}, actor="person", via="web", now=now)


def done(store, node_id, now=NOW_MON):
    return person(mod("ops.record").record_event, store, {"kind": "done", "node_id": node_id}, now)


def square(store, node_id="m-hills", **day):
    return nodes_of(day_body(store, **day))[node_id]


# ---------------------------------------------------------------- the two kinds of pillar (GR37 Q11)
def test_a_lasting_pillar_is_never_confirmed_and_a_finishing_one_is(store):
    refused = refusal_of(person, mod("ops.confirm").confirm_achieved, store, {"node_id": "g-legs", "outcome": "yes"})
    assert refused.rule == "a_pillar_is_never_confirmed"
    assert person(mod("ops.confirm").confirm_achieved, store, {"node_id": "g-gear", "outcome": "yes"})["ok"] is True
    assert store.query("MATCH (g:Goal {id: 'g-gear'}) RETURN g.status AS s") == [{"s": "achieved"}]


def test_a_pillar_with_no_lasting_is_a_lasting_one(store):
    assert store.query("MATCH (g:Goal {id: 'g-legs'}) RETURN g.lasting AS l") == [{"l": None}]
    assert mod("model").lasting_pillar({"role": "pillar"}) and not mod("model").finishing_pillar({"role": "pillar"})
    assert mod("model").finishing_pillar({"role": "pillar", "lasting": False})
    assert not mod("model").lasting_pillar({"role": "pillar", "lasting": False})
    assert not mod("model").lasting_pillar({"role": "centre"})


def test_what_comes_after_is_refused_for_a_lasting_pillar_and_allowed_for_a_finishing_one(store):
    body = {"title": "Plan the week", "reason": "It comes next."}
    refused = refusal_of(person, mod("ops.successors").add_successor, store, {**body, "node_id": "g-legs"})
    assert refused.rule == "a_pillar_is_never_replaced"
    states = nodes_of(day_body(store, now=NOW_MON))
    assert "add_successor" not in states["g-legs"]["actions"]
    assert (
        "add_successor" in states["g-gear"]["actions"]
    )  # the chain g-gear -> g-route already holds one: more is added at its end
    assert (
        person(mod("ops.successors").add_successor, store, {**body, "node_id": "g-gear", "type": "Goal"})["ok"] is True
    )


def test_the_day_offers_confirm_only_on_a_finishing_pillar(store):
    states = nodes_of(day_body(store, now=NOW_MON))
    assert "confirm_achieved" not in states["g-legs"]["actions"]
    assert "confirm_achieved" in states["g-gear"]["actions"]


def test_a_finishing_pillar_whose_milestones_are_done_is_ready_and_a_lasting_one_never_is(store):
    store.query(
        "MATCH (n:Milestone) WHERE n.id IN ['m-gear', 'm-hills'] SET n.status = 'achieved', n.achieved_at = datetime()"
    )
    assert mod("ops.readiness").readiness(store.query, None, ["g-legs", "g-gear"]) == {"g-legs": False, "g-gear": True}


def test_confirming_a_finishing_pillar_gives_its_square_to_the_next_pillar_named(store):
    assert person(mod("ops.confirm").confirm_achieved, store, {"node_id": "g-gear", "outcome": "yes"})["ok"] is True
    held = store.query(
        "MATCH (n:Goal {id: 'g-route'})-[r:SUPPORTS]->(p:Goal {id: 'g-main'}) WHERE r.ended_at IS NULL RETURN r.position AS position"
    )
    assert held == [{"position": 2}]


def test_edit_node_judges_the_kind_on_the_pillar_as_it_would_be_stored(store):
    edit = mod("ops.nodes").edit_node
    refused = refusal_of(
        person,
        edit,
        store,
        {"node_id": "g-legs", "version": version_of(store, "g-legs"), "fields": {"test_of_done": "x"}},
    )
    assert refused.rule == "a_pillar_has_no_test_of_done"
    refused = refusal_of(
        person, edit, store, {"node_id": "g-legs", "version": version_of(store, "g-legs"), "fields": {"lasting": False}}
    )
    assert refused.rule == "a_finishing_pillar_needs_a_test_of_done"
    both = {
        "node_id": "g-legs",
        "version": version_of(store, "g-legs"),
        "fields": {"lasting": False, "test_of_done": "My legs carry me 30 km."},
    }
    assert person(edit, store, both)["ok"] is True
    refused = refusal_of(
        person, edit, store, {"node_id": "g-legs", "version": version_of(store, "g-legs"), "fields": {"lasting": True}}
    )
    assert refused.rule == "a_pillar_has_no_test_of_done"  # a lasting pillar holds no line: the line goes first
    gone = {
        "node_id": "g-gear",
        "version": version_of(store, "g-gear"),
        "fields": {"lasting": True, "test_of_done": None, "target_date": None},
    }
    assert person(edit, store, gone)["ok"] is True


def test_a_grid_file_judges_a_pillar_by_its_kind():
    def rules(data):
        return {p["rule"] for p in mod("gridfile").validate(data)}

    assert rules(GRID) == set()
    lasting_with_line = copy.deepcopy(GRID)
    next(n for n in lasting_with_line["nodes"] if n["id"] == "g-legs")["test_of_done"] = "I am strong."
    assert "a_pillar_has_no_test_of_done" in rules(lasting_with_line)
    no_line = copy.deepcopy(GRID)
    del next(n for n in no_line["nodes"] if n["id"] == "g-gear")["test_of_done"]
    assert "a_finishing_pillar_needs_a_test_of_done" in rules(no_line)


# ---------------------------------------------------------------- schema 6: every pillar takes `lasting`; the lines 0.3.2 moved to Notes come back
def test_schema_6_gives_every_pillar_its_kind_and_restores_a_line_a_note_holds(tmp_path):
    s = mod("store").open_store(str(tmp_path / "store"))
    mod("schema").ensure(s)
    for node_id, title in (
        ("g-centre", "The main goal"),
        ("g-ship", "Finish and release it"),
        ("g-test", "Validate it"),
        ("g-rest", "Rest"),
    ):
        role = "centre" if node_id == "g-centre" else "pillar"
        s.query(
            "CREATE (n:Node:Goal) SET n = $p",
            {
                "p": {
                    "id": node_id,
                    "title": title,
                    "role": role,
                    "important": False,
                    "urgent": False,
                    "owner": "person",
                }
            },
        )
    for note_id, text in (
        ("n-1", "Finish and release it · Version 1 is public · 2027-01-31"),
        ("n-2", "Validate it · Ten people use it"),
        ("n-3", "Rest · 2027-05-01"),
        ("n-4", "A thought about something else"),
    ):
        s.query("CREATE (n:Note {id: $id, title: $t}) RETURN n.id", {"id": note_id, "t": text})
    s.query("MATCH (m:Meta {key: 'schema'}) SET m.version = 5")
    mod("schema").ensure(s)
    got = {
        r["id"]: r
        for r in s.query(
            "MATCH (g:Goal) RETURN g.id AS id, g.lasting AS lasting, g.test_of_done AS line, toString(g.target_date) AS day"
        )
    }
    assert got["g-ship"] == {"id": "g-ship", "lasting": False, "line": "Version 1 is public", "day": "2027-01-31"}
    assert got["g-test"] == {"id": "g-test", "lasting": False, "line": "Ten people use it", "day": None}
    assert (
        got["g-rest"]["lasting"] is True and got["g-rest"]["line"] is None
    )  # a note holding only a date gives no finish line
    assert got["g-centre"]["lasting"] is None  # the centre is no pillar
    assert s.query("MATCH (n:Note) RETURN count(n) AS n") == [{"n": 4}]  # the Notes stay
    assert s.query("MATCH (m:Meta {key: 'schema'}) RETURN m.version AS v") == [{"v": 7}]
    s.close()


# ---------------------------------------------------------------- the Milestone's square (GR37 Q12)
def test_a_milestones_square_shows_the_next_step_in_planned_order_with_its_count(store):
    state = square(store)
    assert state["next_step"]["node_id"] == "s-a"
    assert (state["target"], state["done_today"], state["badge"]) == (2, 0, "0/2")
    assert state["actions"][0] == "done"
    assert state["state"] == "milestone"


def test_done_on_the_square_records_the_next_item_then_the_one_after_in_the_order_of_positions_then_the_quests_steps(
    store,
):
    order = []
    for _ in range(4):
        out = done(store, "m-hills")
        assert out["ok"] is True, out
        order.append(out["result"]["node_id"])
    assert order == [
        "s-a",
        "s-q1",
        "s-q2",
        "s-b",
    ]  # its own Step, then the Quest's two in the Quest's order, then its last Step


def test_the_count_goes_up_and_reaching_the_daily_number_shows_done_for_today(store):
    done(store, "m-hills")
    one = square(store)
    assert (one["done_today"], one["badge"], one["next_step"]["node_id"]) == (1, "1/2", "s-q1")
    done(store, "m-hills")
    two = square(store)
    assert (two["done_today"], two["target"], two["level"]) == (2, 2, 1)
    assert two["next_step"]["node_id"] == "s-q2" and "done" in two["actions"]  # more may still be done, as on a Quest


def test_the_square_undoes_its_last_done_and_the_step_comes_back(store):
    done(store, "m-hills")
    state = square(store)
    assert "undo" in state["actions"] and state["undo_event_id"]
    assert person(mod("ops.record").reverse_event, store, {"event_id": state["undo_event_id"]})["ok"] is True
    back = square(store)
    assert (back["done_today"], back["next_step"]["node_id"]) == (0, "s-a")


def test_tomorrow_the_count_starts_again_and_the_next_item_is_the_one_not_done(store):
    done(store, "m-hills")
    done(store, "m-hills")
    tomorrow = square(store, day=TUE, now=NOW_TUE)
    assert (tomorrow["done_today"], tomorrow["target"], tomorrow["next_step"]["node_id"]) == (0, 2, "s-q2")


def test_with_no_step_left_the_square_offers_confirm_reached_and_takes_no_more_done(store):
    for _ in range(4):
        done(store, "m-hills")
    state = square(store)
    assert state["next_step"] is None and state["ready"] is True
    assert "done" not in state["actions"] and "confirm_achieved" in state["actions"]
    refused = refusal_of(done, store, "m-hills")
    assert refused.rule == "a_milestone_has_no_step_left"
    assert person(mod("ops.confirm").confirm_achieved, store, {"node_id": "m-hills", "outcome": "yes"})["ok"] is True


def test_a_milestone_with_no_steps_has_no_count_and_its_routine_keeps_its_own_square(store):
    bare = square(store, "m-gear")
    assert bare["target"] == 0 and bare["next_step"] is None and "done" not in bare["actions"]
    routine = square(store, "h-stretch")
    assert routine["type"] == "habit" and routine["target"] == 1
    done(store, "m-hills")
    assert square(store, "h-stretch")["done_today"] == 0  # a Done on the Milestone's square never lands on its routine


def test_a_milestone_square_takes_only_a_done(store):
    for kind in ("skipped", "planned_today", "extra"):
        refused = refusal_of(person, mod("ops.record").record_event, store, {"kind": kind, "node_id": "m-hills"})
        assert refused.rule == "a_milestone_takes_a_done_through_its_next_step"


def test_the_daily_number_defaults_to_one(store):
    store.query("MATCH (n:Milestone {id: 'm-hills'}) REMOVE n.daily_target")
    assert square(store)["target"] == 1
