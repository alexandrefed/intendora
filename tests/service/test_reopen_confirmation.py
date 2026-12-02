"""Step 9e: undo or reopen puts everything back as it was, the successor waiting again with its reason (Story 8.5; architecture 8.2 row `reopen`, 8.4 "What each reversal does"
rows `achieved` and `changed` and `undone`, 7.4 "Successor placement"; step 9c's `confirm_achieved`). Written by the tester; the builder never edits tests/.

Acceptance check of the node: "reopen writes `reopened` with REVERSES, ends the successor's link and writes its reason and source back into `placement_reason`; the receipt's Undo does the same".

Spec wording tested: 8.2 `reopen` "Goal or Milestone id -> patch; what else changed (successor back to waiting, its reason and source back into `placement_reason`)", refused "not achieved"; 8.4 `achieved`, "from the 10-second Undo or
from History": "runs `reopen`: `reopened` with REVERSES; the successor returns to waiting with its reason in `placement_reason`"; `changed`: "refused if what it changed has changed again since: reverse the later change first"; `undone`:
"refused (`Record it again instead.`)". Story 8.5: "the Milestone returns to `in_progress`, a `reopened` event reverses the `achieved` event, the successor's link is ended before the old link is restored (no uniqueness refusal), the successor
returns to waiting with `placement_reason` set back to the reason of its ended link, and the successor keeps every event it already had"; "a node that is not achieved ... is refused"; "a reopened node confirmed again ... uses the same
words as the first time; and a reason that was carried the first time is placed again with `reason_source: carried:<link id>`, never `person`".

Names (derived; the spec names the operation and the events): POST /api/ops/reopen {node_id, idempotency_key}, the person in the app only; the same transaction runs for `reverse_event` on the node's `achieved` event (the receipt's Undo is
`undo = {operation: "reverse_event", event_id}` of the confirm's answer). It writes ONE event of kind `reopened` ON the node, with a REVERSES link to the `achieved` event; other events of the same transaction (the successor's) are not pinned.
The grid is `confirm_grid()` of support_confirm_achieved: m-a (position 3 under g-centre) with the waiting successor m-next (placement reason, source person), m-b with the successor m-b-next that has none (its reason is carried).
"""

import pytest
from support_confirm_achieved import (
    NEXT_REASON,
    all_supports,
    confirm,
    events_on,
    holder_of,
    live_supports,
    node_props,
    open_confirm,
)
from support_readiness_and_acknowledge import AGENT
from support_record_and_patch import CLOCK_MON, ORIGIN, counts, day_body, good, new_key, post

from conftest import mod

CENTRE = "g-centre"


@pytest.fixture
def store(tmp_path):
    s = open_confirm(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


def reopen(c, node_id, key=None, origin=ORIGIN, headers=None):
    body = {"node_id": node_id, "idempotency_key": key or new_key()}
    if headers is None:
        return post(c, "reopen", body, origin)
    return c.post("/api/ops/reopen", json=body, headers={**({} if origin is None else {"Origin": origin}), **headers})


def undo(c, event_id):
    return post(c, "reverse_event", {"event_id": event_id, "idempotency_key": new_key()})


def square(store, node_id):
    body = day_body(store)
    state = next((n for n in body["nodes"] if n["node_id"] == node_id), None)
    return body["cells"], ({k: v for k, v in state.items() if k not in ("seq", "undo_event_id")} if state else None)


def snapshot(store, node, successor):
    return {
        "node": {k: v for k, v in node_props(store, node).items() if k not in ("seq",)},
        "successor": {k: v for k, v in node_props(store, successor).items() if k not in ("seq",)},
        "live": {"node": live_supports(store, node, CENTRE), "successor": live_supports(store, successor, CENTRE)},
        "holder": holder_of(store, CENTRE, 3),
        "square": square(store, node),
    }


def achieved_event(store, node):
    (event,) = events_on(store, node, "achieved")
    return event


def reopened_events(store, node):
    return events_on(store, node, "reopened")


def reverses(store, event_id):
    rows = store.query(
        "MATCH (r:Event)-[:REVERSES]->(e:Event {id: $id}) RETURN r.id AS id, r.kind AS kind", {"id": event_id}
    )
    return [(r["id"], r["kind"]) for r in rows]


def confirmed(mon, store, node="m-a"):
    body = good(confirm(mon, node))
    return body, store.query(
        "MATCH (e:Event {kind:'achieved'})-[:ON]->(:Node {id:$id}) RETURN e.id AS id", {"id": node}
    )[0]["id"]


# ---------------------------------------------------------------- refusals first, each beside its twin
def test_reopening_a_node_that_is_not_achieved_is_refused_beside_the_one_that_is(mon, store):
    before = counts(store)
    r = reopen(mon, "m-a")
    assert r.status_code == 409 and r.json()["error"]["rule"] != "no_such_operation", r.text
    r = reopen(mon, "s-one")  # a Step is neither achievable nor reopenable
    assert r.status_code in (409, 422) and r.json()["error"]["rule"] != "no_such_operation", r.text
    assert counts(store) == before
    confirmed(mon, store)
    good(reopen(mon, "m-a"))  # the twin


def test_an_agent_and_an_ai_token_cannot_reopen_but_the_person_can(mon, store):
    confirmed(mon, store)
    before = counts(store)
    r = reopen(mon, "m-a", origin=None, headers=AGENT)
    assert r.status_code == 409 and r.json()["error"]["rule"] != "no_such_operation", r.text
    token = mod("ops.connections").connect_ai(store, {"name": "Walker"}, actor="person", via="web")["result"]["token"]
    assert reopen(mon, "m-a", headers={"Authorization": f"Bearer {token}"}).status_code == 403
    assert counts(store) == before and reopened_events(store, "m-a") == []
    good(reopen(mon, "m-a"))


def test_an_agent_cannot_reverse_a_confirmation_but_the_person_can(mon, store):
    _, achieved = confirmed(mon, store)
    before = counts(store)
    r = mon.post("/api/ops/reverse_event", json={"event_id": achieved, "idempotency_key": new_key()}, headers=AGENT)
    assert r.status_code in (403, 409), r.text
    assert counts(store) == before and reopened_events(store, "m-a") == []
    good(undo(mon, achieved))


def test_a_second_reversal_of_the_same_confirmation_is_refused_whichever_way_the_first_was_made(mon, store):
    _, achieved = confirmed(mon, store)
    good(reopen(mon, "m-a"))
    after_first = counts(store)
    r = undo(mon, achieved)
    assert r.status_code == 409 and r.json()["error"]["rule"] != "no_such_operation", r.text
    r = reopen(mon, "m-a")  # not achieved any more
    assert r.status_code == 409, r.text
    assert counts(store) == after_first


def test_the_reopening_itself_cannot_be_undone(mon, store):
    _, achieved = confirmed(mon, store)
    good(reopen(mon, "m-a"))
    reopened_id = store.query("MATCH (e:Event {kind:'reopened'})-[:ON]->(:Node {id:'m-a'}) RETURN e.id AS id")[0]["id"]
    before = counts(store)
    r = undo(mon, reopened_id)
    assert r.status_code == 409 and r.json()["error"]["rule"] != "no_such_operation" and r.json()["error"]["message"], (
        r.text
    )  # a reopening is not undone: the person confirms again
    assert counts(store) == before


def test_a_change_made_since_refuses_the_reversal_until_the_later_change_is_reversed_first(mon, store):
    _, achieved = confirmed(mon, store)
    (successor_link,) = live_supports(store, "m-next", CENTRE)
    good(
        post(
            mon,
            "edit_link",
            {
                "link_id": successor_link["id"],
                "reason": "My own words for the successor.",
                "idempotency_key": new_key(),
            },
        )
    )
    before = counts(store)
    r = reopen(mon, "m-a")
    assert r.status_code == 409 and "Reverse the later change first." in r.text, r.text
    r2 = undo(mon, achieved)
    assert r2.status_code == 409 and "Reverse the later change first." in r2.text, r2.text
    assert counts(store) == before and node_props(store, "m-a").get("status") == "achieved"
    edit_event = store.query("MATCH (e:Event {op:'edit_link'}) RETURN e.id AS id ORDER BY e.seq DESC LIMIT 1")[0]["id"]
    good(undo(mon, edit_event))  # the later change first
    good(reopen(mon, "m-a"))  # then the confirmation


# ---------------------------------------------------------------- what the reopen puts back (by `reopen` and by the receipt's Undo)
@pytest.mark.parametrize("how", ["reopen", "undo"])
def test_reopening_restores_the_node_its_square_and_the_successor_waiting_as_before(mon, store, how):
    before = snapshot(store, "m-a", "m-next")
    assert before["node"].get("status") != "achieved" and before["holder"] == ["m-a"]
    body, achieved = confirmed(mon, store)
    assert holder_of(store, CENTRE, 3) == ["m-next"], "the confirmation placed the successor"
    placed = live_supports(store, "m-next", CENTRE)[0]
    successor_events = len(events_on(store, "m-next"))
    out = good(reopen(mon, "m-a") if how == "reopen" else undo(mon, achieved))
    after = snapshot(store, "m-a", "m-next")
    assert after["node"].get("status") != "achieved" and after["node"].get("achieved_at") is None, after["node"]
    assert str(after["node"].get("status") or "in_progress") == "in_progress"
    assert after["live"]["node"] == before["live"]["node"], (
        "the Milestone's own link (id, position, reason) is as it was"
    )
    assert after["holder"] == ["m-a"] and after["live"]["successor"] == [], (
        "the position is the Milestone's again and the successor holds none"
    )
    assert (
        after["successor"].get("placement_reason") == NEXT_REASON
        and after["successor"].get("placement_reason_source") == "person"
    ), after["successor"]
    assert after["successor"] == {**before["successor"]}, "the successor is waiting exactly as it was"
    (ended,) = [link for link in all_supports(store, "m-next", CENTRE) if link["id"] == placed["id"]]
    assert ended.get("ended_at") is not None and ended.get("position_was") == 3 and ended["reason"] == NEXT_REASON, (
        "its link is kept as history"
    )
    assert len(events_on(store, "m-next")) >= successor_events, "the successor keeps every event it had"
    assert after["square"] == before["square"], "its square and level are as before"
    (reopened_id,) = [r[0] for r in reverses(store, achieved) if r[1] == "reopened"]
    assert reopened_id, "a `reopened` event reverses the `achieved` event"
    assert len(reopened_events(store, "m-a")) == 1 and len(events_on(store, "m-a", "achieved")) == 1
    assert out["events"] and out["events"][0]["kind"] == "reopened"


def held_positions(store, parent=CENTRE):
    """`{child id: position}` of every live positioned SUPPORTS link under `parent`."""
    rows = store.query(
        "MATCH (c:Node)-[r:SUPPORTS]->(:Node {id:$p}) WHERE r.ended_at IS NULL AND r.position IS NOT NULL RETURN c.id AS id, r.position AS pos",
        {"p": parent},
    )
    return {r["id"]: r["pos"] for r in rows}


def test_the_successors_link_is_ended_before_the_old_one_is_restored_so_no_position_is_ever_held_twice(mon, store):
    before = held_positions(store)  # taken from the store, not assumed: the centre already holds several
    assert before and len(set(before.values())) == len(before)
    _, achieved = confirmed(mon, store)
    assert held_positions(store)["m-next"] == before["m-a"], (
        "the confirmation placed the successor at the Milestone's position"
    )
    good(reopen(mon, "m-a"))
    rows = store.query(
        "MATCH (c:Node)-[r:SUPPORTS]->(:Node {id:$p}) WHERE r.ended_at IS NULL AND r.position IS NOT NULL RETURN r.position AS pos, c.id AS id",
        {"p": CENTRE},
    )
    positions = [r["pos"] for r in rows]
    assert len(positions) == len(set(positions)), f"a position is held twice: {rows}"
    assert held_positions(store) == before, "every position is held by whom held it before the confirmation"


# ---------------------------------------------------------------- confirmed again
def test_confirmed_again_the_successor_takes_the_same_words_the_same_way(mon, store):
    first, _ = confirmed(mon, store)
    first_link = live_supports(store, "m-next", CENTRE)[0]
    good(reopen(mon, "m-a"))
    good(confirm(mon, "m-a"))
    again = live_supports(store, "m-next", CENTRE)[0]
    assert (again["reason"], again["reason_source"], again["position"]) == (
        first_link["reason"],
        first_link["reason_source"],
        first_link["position"],
    )


def test_a_reason_that_was_carried_is_carried_again_never_made_the_persons(mon, store):
    first, achieved = confirmed(mon, store, "m-b")
    first_link = live_supports(store, "m-b-next", "g-b")[0]
    assert first_link["reason_source"].startswith("carried:"), first_link
    good(undo(mon, achieved))
    old = live_supports(store, "m-b", "g-b")[0]
    assert old["position"] == 6, "the Milestone's own link is restored"
    good(confirm(mon, "m-b"))
    again = live_supports(store, "m-b-next", "g-b")[0]
    assert again["reason_source"] == f"carried:{old['id']}" and again["reason_source"] != "person", again
    assert again["reason"] == first_link["reason"]


# ---------------------------------------------------------------- what a confirmation did besides the successor: recorded in its event, put back exactly
def after_of(store, achieved_id):
    import json

    text = store.query("MATCH (e:Event {id:$id}) RETURN e.after_json AS a", {"id": achieved_id})[0]["a"]
    return json.loads(text)


def old_format(store, achieved_id, keep=("status", "achieved_at", "ended_links", "satisfied_links", "command")):
    """Rewrite an `achieved` event as an older confirmation left it: only the fields that existed then."""
    import json

    after = {k: v for k, v in after_of(store, achieved_id).items() if k in keep}
    done = store.query(
        "MATCH (e:Event {id:$id}) SET e.after_json = $a RETURN count(e) AS n",
        {"id": achieved_id, "a": json.dumps(after, sort_keys=True)},
    )
    assert done[0]["n"] == 1


def archived_at(store, node_id):
    return store.query("MATCH (n:Node {id:$id}) RETURN n.archived_at AS a", {"id": node_id})[0]["a"]


def another_way(mon, store, node="m-e"):
    body = good(confirm(mon, node, outcome="another_way", open_children="archive"))
    return body, store.query(
        "MATCH (e:Event {kind:'achieved'})-[:ON]->(:Node {id:$id}) RETURN e.id AS id", {"id": node}
    )[0]["id"]


def recorded_ids(store, achieved_id):
    """The lists of ids the achieved event carries, whatever the field is called."""
    return [
        set(v)
        for v in after_of(store, achieved_id).values()
        if isinstance(v, list) and v and all(isinstance(x, str) for x in v)
    ]


def test_an_another_way_confirmation_records_the_ids_it_archived_in_its_achieved_event(mon, store):
    _, achieved = another_way(mon, store)
    assert archived_at(store, "m-e1") is not None and archived_at(store, "m-e2") is not None
    assert {"m-e1", "m-e2"} in recorded_ids(store, achieved), after_of(store, achieved)


def test_reopening_brings_back_exactly_the_recorded_children_and_not_another_child_of_the_node_archived_in_the_same_second(
    mon, store
):
    _, achieved = another_way(mon, store)
    same_second = archived_at(store, "m-e1")
    # someone adds a third child under the same Milestone after the confirmation and archives it at once: the same node, the same second, not recorded
    made = good(
        post(
            mon,
            "create_node",
            {
                "type": "Step",
                "title": "A late child",
                "parent_id": "m-e",
                "position": 3,
                "reason": "It helps m-e.",
                "idempotency_key": new_key(),
            },
        )
    )["result"]["node_id"]
    good(post(mon, "archive_node", {"node_id": made, "idempotency_key": new_key()}))
    assert str(archived_at(store, made))[:19] == str(same_second)[:19], (
        "the probe: archived in the same second (the test clock does not move)"
    )
    good(reopen(mon, "m-e"))
    assert archived_at(store, "m-e1") is None and archived_at(store, "m-e2") is None, (
        "the children the confirmation archived are back"
    )
    assert archived_at(store, made) is not None, "a child archived by someone else in the same second came back too"


def test_reopening_by_the_receipts_undo_brings_back_the_same_children(mon, store):
    _, achieved = another_way(mon, store)
    good(undo(mon, achieved))
    assert archived_at(store, "m-e1") is None and archived_at(store, "m-e2") is None


def review_links(store, parent):
    rows = store.query(
        "MATCH (h:Node)-[r:SUPPORTS]->(:Node {id:$p}) WHERE h.id IN ['h-week', 'h-month'] AND r.ended_at IS NULL RETURN h.id AS id, properties(r) AS p ORDER BY h.id",
        {"p": parent},
    )
    return {r["id"]: {k: r["p"].get(k) for k in ("id", "position", "rank", "reason", "reason_source")} for r in rows}


def test_the_review_habits_handed_to_the_successor_come_back_with_the_same_links_positions_and_reasons(mon, store):
    before = review_links(store, CENTRE)
    assert set(before) == {"h-week", "h-month"}
    body = good(confirm(mon, CENTRE))
    achieved = store.query(
        "MATCH (e:Event {kind:'achieved'})-[:ON]->(:Node {id:$id}) RETURN e.id AS id", {"id": CENTRE}
    )[0]["id"]
    assert review_links(store, CENTRE) == {} and set(review_links(store, "g-next")) == {"h-week", "h-month"}, (
        "the confirmation handed them over"
    )
    good(reopen(mon, CENTRE))
    assert review_links(store, CENTRE) == before, "the same link ids, positions, ranks and reasons as before"
    assert review_links(store, "g-next") == {}, "the successor no longer holds them"
    assert body and achieved


def test_the_receipts_undo_hands_the_review_habits_back_too(mon, store):
    before = review_links(store, CENTRE)
    good(confirm(mon, CENTRE))
    achieved = store.query(
        "MATCH (e:Event {kind:'achieved'})-[:ON]->(:Node {id:$id}) RETURN e.id AS id", {"id": CENTRE}
    )[0]["id"]
    good(undo(mon, achieved))
    assert review_links(store, CENTRE) == before and review_links(store, "g-next") == {}


# ---------------------------------------------------------------- an old confirmation, written before these fields, reopens with nothing extra and no error
def test_an_old_achieved_event_without_the_recorded_ids_reopens_with_no_child_brought_back_and_no_error(mon, store):
    _, achieved = another_way(mon, store)
    old_format(store, achieved)
    assert not [ids for ids in recorded_ids(store, achieved) if {"m-e1", "m-e2"} & ids], (
        "the probe: the event now has no record of the archived children"
    )
    out = good(reopen(mon, "m-e"))
    assert out["events"] and out["events"][0]["kind"] == "reopened"
    assert node_props(store, "m-e").get("status") != "achieved"
    assert archived_at(store, "m-e1") is not None and archived_at(store, "m-e2") is not None, (
        "nothing the event did not record was restored"
    )


def test_an_old_achieved_event_of_the_centre_without_the_handed_over_habits_reopens_with_the_habits_left_where_they_are(
    mon, store
):
    good(confirm(mon, CENTRE))
    achieved = store.query(
        "MATCH (e:Event {kind:'achieved'})-[:ON]->(:Node {id:$id}) RETURN e.id AS id", {"id": CENTRE}
    )[0]["id"]
    old_format(store, achieved)
    good(reopen(mon, CENTRE))
    assert node_props(store, CENTRE).get("status") != "achieved"
    assert set(review_links(store, "g-next")) == {"h-week", "h-month"} and review_links(store, CENTRE) == {}, (
        "nothing the event did not record was handed back"
    )
