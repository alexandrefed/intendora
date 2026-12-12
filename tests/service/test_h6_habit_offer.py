"""The offer of a Habit for a Step that comes back: the page's flag, the answer, and what each answer writes.

The grid is `day_grid()` with the Step `s-placed` (position 6 under the Goal `g-a`) and the Step `s-trip1` marked as coming back.
"""

import copy

import pytest
from support_record_and_patch import CLOCK_MON, ORIGIN, bad, good, new_key

from conftest import day_grid, mod

STEP = "s-placed"


def grid(comes_back=True):
    data = copy.deepcopy(day_grid())
    for n in data["nodes"]:
        if n["id"] == STEP and comes_back:
            n["comes_back"] = True
    return data


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    mod("loader").load_grid(s, grid(), now=CLOCK_MON)
    yield s
    s.close()


@pytest.fixture
def plain(tmp_path):
    s = mod("store").open_store(str(tmp_path / "plain"))
    mod("loader").load_grid(s, grid(comes_back=False), now=CLOCK_MON)
    yield s
    s.close()


def day(c):
    r = c.get("/api/day?centre=g-a")
    assert r.status_code == 200, r.text
    return next(n for n in r.json()["nodes"] if n["node_id"] == STEP)


def answer(c, what, node=None, version=None, k=None):
    seen = version if version is not None else day(c)["seq"]
    return c.post(
        "/api/ops/answer_habit_offer?centre=g-a",
        json={"node_id": node or STEP, "answer": what, "version": seen, "idempotency_key": k or new_key()},
        headers={"Origin": ORIGIN},
    )


def habits_titled(store, title):
    return store.query(
        "MATCH (h:Habit {title: $t}) OPTIONAL MATCH (h)-[r:SUPPORTS]->(p) WHERE r.ended_at IS NULL "
        "RETURN h.id AS id, h.schedule_kind AS kind, h.schedule_per_week AS per, h.mode AS mode, h.daily_target AS target, "
        "p.id AS parent, r.position AS position, r.reason AS reason, r.reason_source AS source",
        {"t": title},
    )


def events_of(store, op):
    return store.query("MATCH (e:Event {op: $op}) RETURN e.id AS id", {"op": op})


def test_no_card_flag_without_comes_back(plain, client):
    c = client(plain, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    assert "habit_offer" not in day(c)


def test_the_flag_is_there_with_comes_back(store, client):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    assert day(c)["habit_offer"] is True


def test_no_is_stored_and_the_flag_goes_for_good(store, client):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    body = good(answer(c, "no"))
    assert len(events_of(store, "answer_habit_offer")) == 1 and len(body["events"]) == 1
    assert "habit_offer" not in day(c)
    stored = store.query(
        "MATCH (s:Step {id: $id}) RETURN s.habit_offer_answered AS a, s.archived_at AS gone", {"id": STEP}
    )
    assert stored[0]["a"] == "no" and stored[0]["gone"] is None
    assert habits_titled(store, STEP) == []
    again = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)  # a reload reads the same
    assert "habit_offer" not in day(again)


def test_yes_makes_the_habit_in_the_same_square_and_archives_the_step(store, client):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    before = store.query(
        "MATCH (s:Step {id: $id})-[r:SUPPORTS]->(p) WHERE r.ended_at IS NULL RETURN p.id AS parent, r.position AS position, r.reason AS reason",
        {"id": STEP},
    )[0]
    body = good(answer(c, "yes"))
    assert len(events_of(store, "answer_habit_offer")) == 1 and len(body["events"]) == 1
    (habit,) = habits_titled(store, STEP)
    assert (habit["kind"], habit["per"], habit["mode"], habit["target"]) == ("weekly", 1, "count", 1)
    assert (habit["parent"], habit["position"], habit["reason"]) == (
        before["parent"],
        before["position"],
        before["reason"],
    )
    step = store.query(
        "MATCH (s:Step {id: $id}) RETURN s.archived_at AS gone, s.habit_offer_answered AS a", {"id": STEP}
    )[0]
    assert step["gone"] is not None and step["a"] == "yes"


def test_a_second_answer_is_refused(store, client):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    version = day(c)["seq"]
    good(answer(c, "no", version=version))
    assert answer(c, "yes", version=version).status_code in (404, 409)
    assert habits_titled(store, STEP) == []


def test_an_answer_for_a_step_that_does_not_come_back_is_refused(plain, client):
    c = client(plain, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    r = answer(c, "yes")
    assert r.status_code == 404 and r.json()["error"]["rule"] == "no_offer_for_this_node"


def test_an_agent_cannot_answer_for_the_person(store, client):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    version = day(c)["seq"]
    r = c.post(
        "/api/ops/answer_habit_offer",
        json={"node_id": STEP, "answer": "yes", "version": version, "idempotency_key": new_key()},
        headers={"Intendora-Agent": "helper"},
    )
    assert r.status_code >= 400
    assert habits_titled(store, STEP) == []


def test_a_bad_answer_word_is_refused(store, client):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    bad(answer(c, "maybe"), 422, "an_answer_is_yes_or_no")


# ---------------------------------------------------------------- a Step under a Milestone
def milestone_world(tmp_path):
    from support_readiness_and_acknowledge import ready_grid

    data = ready_grid()
    base = {"important": False, "urgent": False, "owner": "person"}
    data["nodes"] += [  # a live Milestone under the Goal g-b, which has free places, with a Step that comes back
        {
            "id": "m-h6",
            "type": "Milestone",
            "title": "m-h6",
            "test_of_done": "It is done.",
            "target_date": "2027-03-31",
            **base,
        },
        {"id": "s-h6", "type": "Step", "title": "s-h6", "comes_back": True, **base},
    ]
    data["links"] += [
        {"type": "SUPPORTS", "from": "m-h6", "to": "g-b", "reason": "m-h6 helps g-b", "position": 5, "rank": 5},
        {"type": "SUPPORTS", "from": "s-h6", "to": "m-h6", "reason": "s-h6 helps m-h6", "position": 1, "rank": 1},
    ]
    for n in data["nodes"]:
        if n["id"] == "s-a":
            n["comes_back"] = True
    s = mod("store").open_store(str(tmp_path / "m"))
    mod("loader").load_grid(s, data, now=CLOCK_MON)
    return s


def state_of(c, centre, node):
    r = c.get(f"/api/day?centre={centre}")
    assert r.status_code == 200, r.text
    return next((n for n in r.json()["nodes"] if n["node_id"] == node), None)


def test_yes_under_a_milestone_makes_the_habit_under_the_goal_above(tmp_path, client):
    s = milestone_world(tmp_path)
    c = client(s, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    state = state_of(c, "m-h6", "s-h6")
    assert state["habit_offer"] is True
    r = c.post(
        "/api/ops/answer_habit_offer?centre=m-h6",
        json={"node_id": "s-h6", "answer": "yes", "version": state["seq"], "idempotency_key": new_key()},
        headers={"Origin": ORIGIN},
    )
    good(r)
    (habit,) = habits_titled(s, "s-h6")
    assert habit["parent"] == "g-b" and habit["reason"] == "s-h6 helps m-h6" and habit["position"] is not None
    assert s.query("MATCH (n:Step {id: 's-h6'}) RETURN n.archived_at AS a")[0]["a"] is not None
    s.close()


def test_a_full_block_above_a_milestone_offers_no_card(tmp_path, client):
    s = milestone_world(tmp_path)
    c = client(s, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    state = state_of(c, "m-two", "s-a")
    assert state is not None and "habit_offer" not in state  # the main goal's eight places are held
    r = c.post(
        "/api/ops/answer_habit_offer?centre=m-two",
        json={"node_id": "s-a", "answer": "yes", "version": state["seq"], "idempotency_key": new_key()},
        headers={"Origin": ORIGIN},
    )
    assert r.status_code == 409 and r.json()["error"]["rule"] == "this_step_has_no_free_place_for_a_habit"
    s.close()
