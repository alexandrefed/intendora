"""After a reached Milestone or Goal, the person may write a pause (excellence brief 4, server half). Written by the lead.

`save_pause` keeps two optional lines, what went well and what they would do differently, as one dated reflection on that Milestone or Goal,
shown in History; both empty records nothing. It is a reflection, never a count: the square's colour, its counts and the weekly review are the
same with and without one. The words of the two lines are the page's and a draft for his veto.
"""

import pytest
from support_record_and_patch import CLOCK_MON, ORIGIN, day_body, good, new_key, nodes_of, open_loaded, post

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def a_goal(db):
    return db.query("MATCH (g:Goal) RETURN g.id AS id ORDER BY g.id LIMIT 1")[0]["id"]


def pauses(db, node_id):
    return db.query(
        "MATCH (e:Event {kind: 'reflection'})-[:ON]->(n:Node {id: $id}) RETURN e.after_json AS a, e.day AS d",
        {"id": node_id},
    )


def test_a_pause_with_words_is_one_reflection_on_the_goal_shown_in_history(page, store):
    gid = a_goal(store)
    out = good(
        post(
            page,
            "save_pause",
            {"node_id": gid, "went_well": "I kept going in the cold.", "differently": "", "idempotency_key": new_key()},
        )
    )
    assert out["result"]["saved"] is True  # must-match
    (row,) = pauses(store, gid)
    assert "I kept going in the cold." in row["a"]
    wordings = [r["wording"] for r in mod("ops.history").read_history(store, node_id=gid)["events"]]
    assert any("pause" in w for w in wordings), wordings


def test_a_pause_with_both_lines_empty_records_nothing(page, store):
    gid = a_goal(store)
    out = good(
        post(page, "save_pause", {"node_id": gid, "went_well": " ", "differently": "", "idempotency_key": new_key()})
    )
    assert out["result"]["saved"] is False and pauses(store, gid) == []  # twin


def test_a_pause_changes_no_count_and_no_colour(page, store):
    gid = a_goal(store)

    def shown(node):  # the square as painted; its seq is the node's version and moves with any event on it
        return {k: v for k, v in node.items() if k != "seq"}

    before = shown(nodes_of(day_body(store))[gid])
    good(
        post(
            page,
            "save_pause",
            {"node_id": gid, "went_well": "Good.", "differently": "Earlier.", "idempotency_key": new_key()},
        )
    )
    assert shown(nodes_of(day_body(store))[gid]) == before


def test_a_pause_is_for_a_goal_or_a_milestone_and_the_person_only(page, store):
    habit = store.query("MATCH (h:Habit) RETURN h.id AS id LIMIT 1")[0]["id"]
    assert (
        post(page, "save_pause", {"node_id": habit, "went_well": "x", "idempotency_key": new_key()}).status_code >= 400
    )
    agent = page.post(
        "/api/ops/save_pause",
        json={"node_id": a_goal(store), "went_well": "x", "idempotency_key": new_key()},
        headers={"intendora-agent": "walker"},
    )
    assert agent.status_code >= 400 and pauses(store, a_goal(store)) == []
