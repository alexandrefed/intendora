"""The server half of "add what comes next" after a Milestone or a Goal: `add_successor`, `change_successor`, their reversal through the record's one rule, a guard on `archive_node`, and the chain in `read_node`.
Written by the tester; the builder never edits tests/. Every test that already passes on the base is marked GUARD; every other one is red because an operation or a field is missing.

THE CONTRACT (rule ids and sentences are pinned exactly).

`add_successor {node_id, title, type?, fields?, reason, idempotency_key}` makes ONE new waiting node at the END of `node_id`'s chain (behind the last node that waits after it, or behind `node_id` itself when nothing waits):
`predecessor_id` = that last node, `placement_reason` = `reason`, `placement_reason_source` = `person`, no link of any kind, no cell on the day. `type` is `Goal` or `Milestone`, by default the type of `node_id`; it must be
allowed under the parent the chain's first node sits under (`SUPPORTS_PAIRS`), since it takes that place one day. `fields` are the type's own. Answer `result {node_id, after_id}`; one event, `op` `add_successor`. Refusals, each writing nothing:
  not the person in the app (an agent through the door's agent header, or the person through an AI, `via` starting `ai:`) -> adding_what_comes_next_is_the_persons, "What comes next is added in the app, by the person."
  unknown node -> no_such_node (404); a Quest, Step or Habit, or a `type` other than Goal or Milestone -> only_a_goal_or_milestone_has_what_comes_next, "Only a Goal or a Milestone comes after a Goal or a Milestone."
  a type its future parent cannot hold (a Goal after `m-shop-list`, whose parent is a Milestone) -> that_link_is_not_allowed_between_these_types (existing)
  archived -> that_node_is_already_archived; achieved -> an_achieved_node_takes_nothing_new_after_it, "This is reached already. Add the next thing in the place it left."
  an ongoing Goal -> an_ongoing_goal_is_never_replaced, "An ongoing goal is never replaced, so nothing comes after it."
  the centre Goal -> the_centre_goal_is_followed_when_it_is_reached, "What comes after your main goal is chosen when it is reached."
  blank title -> a_title_is_not_empty; blank reason -> a_reason_cannot_be_empty, "What comes next needs a reason in words."
  a Milestone without a test of done or a date -> a_milestone_needs_a_test_of_done, a_milestone_needs_a_date (existing); an unknown field -> an_unknown_field_is_refused.
`change_successor {node_id, fields?, reason?, remove?, idempotency_key}`: only a node that waits behind another (has `predecessor_id`, no live link of any kind).
  `fields` and or `reason` (no `remove`): the node's own fields change (`title`, `test_of_done`, `target_date`, and for a Goal `ongoing`; the type's rules hold) and `reason` becomes its `placement_reason` (source `person`).
  One event, `op` `change_successor`, whose before and after hold the old and new values. Nothing changed: no event, `changed: false`.
  `remove: true` (alone): the node gets `archived_at`, loses `predecessor_id`, and the node that waited behind it now waits behind its predecessor (the chain closes up). One event, `op` `change_successor`, before and after name both nodes.
  Refusals: not the person in the app -> changing_what_comes_next_is_the_persons, "What comes next is changed in the app, by the person."; a placed node or one with no predecessor -> only_what_waits_to_come_next_is_changed_here,
  "Only something that waits to come next is changed here. A square on the grid is edited from its details."; archived -> that_node_is_already_archived; `remove` with `fields` or `reason` -> remove_alone, "Remove it, or change it, not both."; nothing given -> fields_are_needed.
Reversal, through `reverse_event {event_id}` and the History's `cannot_reverse` (both read `record.check_reversible`): reversing an `add_successor` archives the node it made when nothing was added behind it since, otherwise it is refused with
"This was changed again since. Reverse the later change first."; reversing a change puts the old values back; reversing a removal brings the node back into its place in the chain.
`archive_node` on a node with a follow-up waiting behind it -> a_node_with_something_waiting_after_it_is_archived_after_it, "Something waits to come after this. Remove it under Comes next first, or confirm this one.", nothing changed.
`GET /api/node/<id>` (and `read_node`, one function) also answers `chain` (every live node waiting after this one, in order, each `{id, type, title, test_of_done, target_date, placement_reason, placement_reason_source}`),
`chain_parent` (`{id, title}` of the node the first placed node of the chain sits under, found by following `predecessor_id` back with the node itself included, so a placed node with no predecessor is its own chain's start; null for the centre),
`offers_add_successor` and `offers_change_successor` (true exactly when the matching operation would accept the node).

Derived by the tester: refusal statuses are 409 except `no_such_node` (404); blank title or reason may be 409 or 422 (the rule id is exact); the AI case is made through the module's own function
(`ops.successors.add_successor/change_successor`) because the door refuses a Bearer token before an operation runs; an agent through the door sends no Origin; "achieved" is reached by `confirm_achieved` yes on the door;
the loop rule (`a_successor_chain_cannot_loop`) cannot be reached through these operations, which only append, so it is not tested here.
The demo grid: `m-dinner-party` (Milestone at `g-kitchen` position 5, REQUIRES `m-cook-three`, blocked by `m-shop-list`) with `m-dinner-party-2` waiting behind it; `g-pantry` a Goal around the centre with a test of done; `g-health` ongoing;
`g-kitchen` the centre; `m-shop-list` a Milestone under the Milestone `m-cook-three`; `s-clean-out` a Step under `g-pantry`; `h-cook-supper` a Habit.
"""

import json
from datetime import datetime

import pytest
from support_backup_restore_export import demo_store
from support_place_move_retire import link_count, node_count, node_props
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, TZ, counts, good, new_key, nodes_of
from support_setup_drafts_and_tools import refuse

from conftest import mod

AGENT = {"Intendora-Agent": "helper"}
NOT_PERSON_ADD = ("adding_what_comes_next_is_the_persons", "What comes next is added in the app, by the person.")
NOT_PERSON_CHANGE = ("changing_what_comes_next_is_the_persons", "What comes next is changed in the app, by the person.")
ONLY_GOAL = (
    "only_a_goal_or_milestone_has_what_comes_next",
    "Only a Goal or a Milestone comes after a Goal or a Milestone.",
)
ACHIEVED = (
    "an_achieved_node_takes_nothing_new_after_it",
    "This is reached already. Add the next thing in the place it left.",
)
ONGOING = ("an_ongoing_goal_is_never_replaced", "An ongoing goal is never replaced, so nothing comes after it.")
CENTRE = (
    "the_centre_goal_is_followed_when_it_is_reached",
    "What comes after your main goal is chosen when it is reached.",
)
NEEDS_REASON = ("a_reason_cannot_be_empty", "What comes next needs a reason in words.")
NOT_WAITING = (
    "only_what_waits_to_come_next_is_changed_here",
    "Only something that waits to come next is changed here. A square on the grid is edited from its details.",
)
REMOVE_ALONE = ("remove_alone", "Remove it, or change it, not both.")
STILL_WAITING = (
    "a_node_with_something_waiting_after_it_is_archived_after_it",
    "Something waits to come after this. Remove it under Comes next first, or confirm this one.",
)
AGAIN = "This was changed again since. Reverse the later change first."
MILESTONE = {"test_of_done": "Eight guests, and nobody left hungry.", "target_date": "2027-05-30"}
GOAL = {"test_of_done": "Every guest has a seat."}
REASON = "Eight guests shows the table is ready for any evening."
FIRST, SECOND = "m-dinner-party", "m-dinner-party-2"
DAY = "2026-12-07"


@pytest.fixture
def store(tmp_path):
    s = demo_store(tmp_path)
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def totals(store):
    return counts(store), node_count(store), link_count(store)


def door(c, name, body, headers=None, key=None):
    sent = headers if headers is not None else {"Origin": ORIGIN}  # an agent is the command line: it sends no Origin
    return c.post(f"/api/ops/{name}", json={**body, "idempotency_key": key or new_key()}, headers=sent)


def add(c, node_id, title="Dinner for eight", fields=None, reason=REASON, **kw):
    body = {"node_id": node_id, "title": title, "reason": reason}
    kind = kw.pop("type", None)
    if kind is not None:
        body["type"] = kind
    if fields is not None:
        body["fields"] = fields
    return door(c, "add_successor", body, **kw)


def change(c, node_id, **body_and_kw):
    kw = {k: body_and_kw.pop(k) for k in ("headers", "key") if k in body_and_kw}
    return door(c, "change_successor", {"node_id": node_id, **body_and_kw}, **kw)


def reverse(c, event_id):
    return door(c, "reverse_event", {"event_id": event_id})


def refused(response, rule, message=None, statuses=(409, 422)):
    """One refusal in the one error shape, with this rule id (and these words), writing nothing."""
    assert response.status_code in statuses, (response.status_code, response.text)
    body = response.json()
    assert body["ok"] is False and "patch" not in body, body
    err = body["error"]
    assert err["rule"] == rule and err["nothing_written"] is True, err
    if message is not None:
        assert err["message"] == message, err
    return err


def node_read(c, node_id):
    got = c.get(f"/api/node/{node_id}")
    assert got.status_code == 200, got.text
    return got.json()


def chain_ids(c, node_id):
    return [e["id"] for e in node_read(c, node_id)["chain"]]


def live_links_of(store, node_id):
    return store.query(
        "MATCH (n:Node {id:$id})-[r:SUPPORTS|REQUIRES|BLOCKS]-(:Node) WHERE r.ended_at IS NULL RETURN count(r) AS n",
        {"id": node_id},
    )[0]["n"]


def made(body):
    return body["result"]["node_id"]


def event_of(body):
    return body["events"][0]["id"]


def make_achieved(c, node_id):
    """Reached the real way: `confirm_achieved` yes, through the door."""
    good(door(c, "confirm_achieved", {"node_id": node_id, "outcome": "yes"}))


def archived(store, node_id):
    return node_props(store, node_id).get("archived_at") is not None


def history_rows(c):
    got = c.get("/api/history", params={"day": DAY})
    assert got.status_code == 200, got.text
    return {r["id"]: r for r in got.json()["events"]}


def parsed(raw):
    return json.loads(raw) if raw else None


def chain_of_three(mon):
    a = made(good(add(mon, FIRST, title="Dinner for eight", fields=MILESTONE)))
    b = made(good(add(mon, FIRST, title="Dinner for ten", fields=MILESTONE, reason="Ten is a party.")))
    return a, b  # m-dinner-party <- m-dinner-party-2 <- a <- b


# ---------------------------------------------------------------- add_successor: refusals first, each beside its allowed twin
def test_an_agent_cannot_add_what_comes_next_but_the_person_can(mon, store):
    before = totals(store)
    refused(add(mon, FIRST, fields=MILESTONE, headers=AGENT), *NOT_PERSON_ADD)
    assert totals(store) == before
    good(add(mon, FIRST, fields=MILESTONE))  # twin: the person in the app


def test_the_person_through_an_ai_cannot_add_what_comes_next_but_in_the_app_can(mon, store):
    before = totals(store)
    body = {
        "node_id": FIRST,
        "title": "Dinner for eight",
        "fields": MILESTONE,
        "reason": REASON,
        "idempotency_key": new_key(),
    }
    refuse(
        lambda: mod("ops.successors").add_successor(store, body, actor="person", via="ai:c-test", now=NOW_MON),
        NOT_PERSON_ADD[0],
    )
    assert totals(store) == before
    good(add(mon, FIRST, fields=MILESTONE))


def test_an_unknown_node_is_not_found_and_a_known_one_takes_a_follow_up(mon, store):
    before = totals(store)
    refused(add(mon, "m-nowhere", fields=MILESTONE), "no_such_node", statuses=(404,))
    assert totals(store) == before
    good(add(mon, FIRST, fields=MILESTONE))


def test_a_step_a_habit_a_quest_and_a_type_other_than_goal_or_milestone_have_no_what_comes_next(mon, store):
    quest = store.query("MATCH (n:Quest) RETURN n.id AS id LIMIT 1")
    assert quest, "the demo grid holds no Quest"
    before = totals(store)
    for node_id in ("s-clean-out", "h-cook-supper", quest[0]["id"]):
        refused(add(mon, node_id), *ONLY_GOAL)
    refused(add(mon, FIRST, type="Step", fields=MILESTONE), *ONLY_GOAL)  # a type that is neither a Goal nor a Milestone
    assert totals(store) == before
    good(add(mon, FIRST, fields=MILESTONE))


def test_a_type_the_future_parent_cannot_hold_is_refused_and_one_it_can_hold_is_accepted(mon, store):
    before = totals(store)
    refused(
        add(mon, "m-shop-list", type="Goal", fields=GOAL), "that_link_is_not_allowed_between_these_types"
    )  # m-shop-list sits under a Milestone
    assert totals(store) == before
    good(add(mon, "m-shop-list", fields=MILESTONE))  # twin: a Milestone after a Milestone, the default type


def test_an_archived_node_takes_nothing_after_it_but_a_live_one_does(mon, store):
    store.query(
        "MATCH (n:Node {id:'m-shop-list'}) SET n.archived_at = $at RETURN n.id AS id",
        {"at": datetime(2026, 12, 1, tzinfo=TZ)},
    )
    before = totals(store)
    refused(add(mon, "m-shop-list", fields=MILESTONE), "that_node_is_already_archived")
    assert totals(store) == before
    good(add(mon, FIRST, fields=MILESTONE))


def test_an_achieved_node_takes_nothing_after_it_but_one_not_reached_does(mon, store):
    make_achieved(mon, "m-shop-list")
    before = totals(store)
    refused(add(mon, "m-shop-list", fields=MILESTONE), *ACHIEVED)
    assert totals(store) == before
    good(add(mon, FIRST, fields=MILESTONE))


def test_an_ongoing_goal_is_never_replaced_but_another_goal_has_a_follow_up(mon, store):
    before = totals(store)
    refused(add(mon, "g-health", fields=GOAL), *ONGOING)
    assert totals(store) == before
    good(add(mon, "g-pantry", title="A kitchen for guests", fields=GOAL))


def test_the_centre_goal_is_followed_only_when_it_is_reached(mon, store):
    before = totals(store)
    refused(add(mon, "g-kitchen", fields=GOAL), *CENTRE)
    assert totals(store) == before
    good(add(mon, "g-pantry", fields=GOAL))


@pytest.mark.parametrize("title", ["", "   "])
def test_a_blank_title_is_refused_beside_a_titled_follow_up(mon, store, title):
    before = totals(store)
    refused(add(mon, FIRST, title=title, fields=MILESTONE), "a_title_is_not_empty")
    assert totals(store) == before
    good(add(mon, FIRST, fields=MILESTONE))


@pytest.mark.parametrize("reason", ["", "  "])
def test_a_blank_reason_is_refused_with_its_words_beside_a_reasoned_follow_up(mon, store, reason):
    before = totals(store)
    refused(add(mon, FIRST, fields=MILESTONE, reason=reason), *NEEDS_REASON)
    assert totals(store) == before
    good(add(mon, FIRST, fields=MILESTONE))


def test_a_milestone_follow_up_needs_a_test_of_done_and_a_date(mon, store):
    before = totals(store)
    refused(add(mon, FIRST, fields={"target_date": "2027-05-30"}), "a_milestone_needs_a_test_of_done")
    refused(add(mon, FIRST, fields={"test_of_done": "Eight guests."}), "a_milestone_needs_a_date")
    assert totals(store) == before
    good(add(mon, FIRST, fields=MILESTONE))


def test_an_unknown_field_is_refused_beside_the_fields_of_the_type(mon, store):
    before = totals(store)
    refused(add(mon, FIRST, fields={**MILESTONE, "bogus": 1}), "an_unknown_field_is_refused")
    assert totals(store) == before
    good(add(mon, FIRST, fields=MILESTONE))


# ---------------------------------------------------------------- add_successor: what it makes
def test_a_milestone_follow_up_waits_at_the_end_of_the_chain_with_no_link_and_no_cell(mon, store):
    before_nodes, before_links = node_count(store), link_count(store)
    body = good(add(mon, FIRST, title="Dinner for eight", fields=MILESTONE))
    new = made(body)
    assert body["result"]["after_id"] == SECOND  # behind the last node that already waited
    props = node_props(store, new)
    assert props["title"] == "Dinner for eight" and props["predecessor_id"] == SECOND
    assert (props["placement_reason"], props["placement_reason_source"]) == (REASON, "person")
    assert (
        props["test_of_done"] == MILESTONE["test_of_done"]
        and str(props["target_date"])[:10] == MILESTONE["target_date"]
    )
    assert (node_count(store), link_count(store)) == (before_nodes + 1, before_links)  # a node and no link of any kind
    assert live_links_of(store, new) == 0
    assert len(body["events"]) == 1
    ev = store.query("MATCH (e:Event {op:'add_successor'})-[:ON]->(n:Node) RETURN n.id AS id")
    assert [r["id"] for r in ev] == [new]
    day = mon.get("/api/day").json()
    assert new not in nodes_of(day) and all(c.get("node_id") != new for c in day["cells"])
    assert chain_ids(mon, FIRST) == [SECOND, new]


def test_adding_after_the_second_also_appends_at_the_end_of_the_same_chain(mon, store):
    first = made(good(add(mon, FIRST, title="Dinner for eight", fields=MILESTONE)))
    second = made(good(add(mon, SECOND, title="Dinner for ten", fields=MILESTONE, reason="Ten is a party.")))
    assert (
        node_props(store, second)["predecessor_id"] == first
    )  # behind the node made first, not behind m-dinner-party-2
    assert chain_ids(mon, FIRST) == [SECOND, first, second]


def test_a_node_with_nothing_waiting_gets_its_follow_up_behind_itself(mon, store):
    body = good(add(mon, "m-cook-three", title="Four suppers", fields=MILESTONE))
    assert (
        body["result"]["after_id"] == "m-cook-three"
        and node_props(store, made(body))["predecessor_id"] == "m-cook-three"
    )


def test_a_goal_after_g_pantry_waits_behind_it_and_a_milestone_after_it_is_accepted_too(mon, store):
    new = made(good(add(mon, "g-pantry", title="A kitchen for guests", fields=GOAL)))  # the default type: a Goal
    props = node_props(store, new)
    assert props["predecessor_id"] == "g-pantry" and live_links_of(store, new) == 0
    assert chain_ids(mon, "g-pantry") == [new] and node_read(mon, "g-pantry")["chain"][0]["type"] == "Goal"
    again = made(
        good(add(mon, "g-pantry", title="A dinner for the street", type="Milestone", fields=MILESTONE))
    )  # a Milestone may sit under the centre
    assert node_props(store, again)["predecessor_id"] == new
    assert [e["type"] for e in node_read(mon, "g-pantry")["chain"]] == ["Goal", "Milestone"]


def test_the_same_key_twice_makes_one_node(mon, store):
    key = new_key()
    first = good(add(mon, FIRST, fields=MILESTONE, key=key))
    n = node_count(store)
    again = good(add(mon, FIRST, fields=MILESTONE, key=key))
    assert node_count(store) == n and made(again) == made(first)


def test_after_confirm_the_successor_takes_the_place_and_the_added_one_still_waits(mon, store):
    new = made(good(add(mon, FIRST, title="Dinner for eight", fields=MILESTONE)))
    ended = {"at": datetime(2026, 12, 1, tzinfo=TZ)}
    store.query(
        f"MATCH (:Node {{id:'{FIRST}'}})-[r:REQUIRES]->(:Node) SET r.ended_at = $at RETURN count(r) AS n", ended
    )
    store.query(
        f"MATCH (:Node)-[r:BLOCKS]->(:Node {{id:'{FIRST}'}}) SET r.ended_at = $at RETURN count(r) AS n", ended
    )  # the demo's own blockers are not what this is about
    good(door(mon, "confirm_achieved", {"node_id": FIRST, "outcome": "yes"}))
    held = store.query(
        "MATCH (c:Node)-[r:SUPPORTS]->(:Node {id:'g-kitchen'}) WHERE r.ended_at IS NULL AND r.position = 5 RETURN c.id AS id, r.reason AS reason"
    )
    assert [h["id"] for h in held] == [SECOND], held
    assert held[0]["reason"] == "A second dinner shows the first one was not luck."  # its own placement reason
    assert chain_ids(mon, SECOND) == [new]
    assert node_props(store, new)["predecessor_id"] == SECOND and live_links_of(store, new) == 0


# ---------------------------------------------------------------- change_successor: refusals first, each beside its allowed twin
def test_an_agent_cannot_change_what_comes_next_but_the_person_can(mon, store):
    before = totals(store)
    refused(change(mon, SECOND, fields={"title": "Second dinner, for seven"}, headers=AGENT), *NOT_PERSON_CHANGE)
    assert totals(store) == before and node_props(store, SECOND)["title"] == "Second dinner, for six"
    good(change(mon, SECOND, fields={"title": "Second dinner, for seven"}))


def test_the_person_through_an_ai_cannot_change_what_comes_next(mon, store):
    before = totals(store)
    body = {"node_id": SECOND, "fields": {"title": "Second dinner, for seven"}, "idempotency_key": new_key()}
    refuse(
        lambda: mod("ops.successors").change_successor(store, body, actor="person", via="ai:c-test", now=NOW_MON),
        NOT_PERSON_CHANGE[0],
    )
    assert totals(store) == before and node_props(store, SECOND)["title"] == "Second dinner, for six"
    good(change(mon, SECOND, fields={"title": "Second dinner, for seven"}))


@pytest.mark.parametrize("node_id", [FIRST, "g-pantry", "s-clean-out"])
def test_a_placed_node_or_one_with_no_predecessor_is_not_changed_here(mon, store, node_id):
    before = totals(store)
    refused(change(mon, node_id, remove=True), *NOT_WAITING)
    refused(change(mon, node_id, fields={"title": "Another title"}), *NOT_WAITING)
    assert totals(store) == before and not archived(store, node_id)
    good(change(mon, SECOND, fields={"title": "Second dinner, for seven"}))  # twin


def test_an_unknown_node_is_not_found_for_a_change_too(mon, store):
    before = totals(store)
    refused(change(mon, "m-nowhere", remove=True), "no_such_node", statuses=(404,))
    assert totals(store) == before
    good(change(mon, SECOND, remove=True))


def test_an_archived_follow_up_is_not_changed_or_removed_again(mon, store):
    last = made(good(add(mon, FIRST, fields=MILESTONE)))
    good(change(mon, last, remove=True))
    before = totals(store)
    refused(change(mon, last, remove=True), "that_node_is_already_archived")
    refused(change(mon, last, fields={"title": "Back again"}), "that_node_is_already_archived")
    assert totals(store) == before


def test_remove_cannot_be_combined_with_a_change_and_a_call_with_nothing_is_refused(mon, store):
    before = totals(store)
    refused(change(mon, SECOND, remove=True, fields={"title": "Another"}), *REMOVE_ALONE)
    refused(change(mon, SECOND, remove=True, reason="Another reason."), *REMOVE_ALONE)
    refused(change(mon, SECOND), "fields_are_needed")
    assert totals(store) == before and not archived(store, SECOND)
    good(change(mon, SECOND, remove=True))  # twin: remove alone


def test_a_milestone_cannot_lose_its_date_but_can_take_a_new_one(mon, store):
    before = totals(store)
    refused(change(mon, SECOND, fields={"target_date": None}), "a_milestone_needs_a_date")
    assert totals(store) == before
    good(change(mon, SECOND, fields={"target_date": "2027-04-15"}))


# ---------------------------------------------------------------- change_successor: what it does
def test_a_new_title_and_date_change_both_in_one_event_holding_the_old_and_new_values(mon, store):
    old_date = str(node_props(store, SECOND)["target_date"])[:10]
    body = good(change(mon, SECOND, fields={"title": "Second dinner, for seven", "target_date": "2027-04-15"}))
    props = node_props(store, SECOND)
    assert props["title"] == "Second dinner, for seven" and str(props["target_date"])[:10] == "2027-04-15"
    assert len(body["events"]) == 1
    rows = store.query(
        "MATCH (e:Event {op:'change_successor'})-[:ON]->(n:Node) RETURN n.id AS id, e.before_json AS b, e.after_json AS a"
    )
    assert [r["id"] for r in rows] == [SECOND]
    before, after = parsed(rows[0]["b"]), parsed(rows[0]["a"])
    assert before["title"] == "Second dinner, for six" and str(before["target_date"])[:10] == old_date
    assert after["title"] == "Second dinner, for seven" and str(after["target_date"])[:10] == "2027-04-15"


def test_the_same_values_again_write_nothing(mon, store):
    good(change(mon, SECOND, fields={"title": "Second dinner, for seven"}))
    before = totals(store)
    again = good(change(mon, SECOND, fields={"title": "Second dinner, for seven"}))
    assert again["result"]["changed"] is False and again["events"] == []
    assert totals(store) == before


def test_a_new_reason_is_stored_as_the_placement_reason_by_the_person(mon, store):
    good(change(mon, SECOND, reason="Six guests is the real test."))
    props = node_props(store, SECOND)
    assert (props["placement_reason"], props["placement_reason_source"]) == ("Six guests is the real test.", "person")
    assert props["title"] == "Second dinner, for six"  # only the reason changed


def test_removing_a_middle_follow_up_closes_the_chain_up(mon, store):
    a, b = chain_of_three(mon)
    body = good(change(mon, a, remove=True))
    gone = node_props(store, a)
    assert gone.get("archived_at") is not None and gone.get("predecessor_id") is None
    assert node_props(store, b)["predecessor_id"] == SECOND  # the last now waits behind the one before the removed
    assert chain_ids(mon, FIRST) == [SECOND, b]
    events = store.query("MATCH (e:Event {op:'change_successor'}) RETURN e.before_json AS b, e.after_json AS a")
    assert len(events) == 1 and len(body["events"]) == 1
    before, after = parsed(events[0]["b"]), parsed(events[0]["a"])
    assert before["id"] == a and before["predecessor_id"] == SECOND  # the removed node and the one it waited behind
    assert after == {"id": b, "predecessor_id": SECOND}  # the node that moved up, and where it waits now


def test_removing_the_last_follow_up_re_points_nothing(mon, store):
    a, b = chain_of_three(mon)
    good(change(mon, b, remove=True))
    assert archived(store, b) and not archived(store, a)
    assert node_props(store, a)["predecessor_id"] == SECOND
    assert chain_ids(mon, FIRST) == [SECOND, a]
    ev = store.query("MATCH (e:Event {op:'change_successor'}) RETURN e.before_json AS b, e.after_json AS a")[0]
    assert parsed(ev["b"])["id"] == b and parsed(ev["b"])["predecessor_id"] == a
    assert parsed(ev["a"]) is None  # nothing moved up


# ---------------------------------------------------------------- reversal: the record's one rule
def test_reversing_an_add_archives_the_node_and_the_chain_is_as_before(mon, store):
    new = made(added := good(add(mon, FIRST, fields=MILESTONE)))
    good(reverse(mon, event_of(added)))
    assert archived(store, new) and chain_ids(mon, FIRST) == [SECOND]
    assert node_props(store, SECOND)["predecessor_id"] == FIRST  # the rest of the chain is untouched


def test_an_add_cannot_be_reversed_once_something_was_added_behind_it_and_the_later_one_can(mon, store):
    first = good(add(mon, FIRST, title="Dinner for eight", fields=MILESTONE))
    second = good(add(mon, FIRST, title="Dinner for ten", fields=MILESTONE, reason="Ten is a party."))
    before = totals(store)
    r = reverse(mon, event_of(first))
    assert r.status_code == 409 and AGAIN in r.text, r.text
    assert totals(store) == before and not archived(store, made(first))
    rows = history_rows(mon)  # the History says the same as the operation
    assert rows[event_of(first)]["cannot_reverse"] == AGAIN
    assert rows[event_of(second)]["cannot_reverse"] is None
    good(reverse(mon, event_of(second)))  # twin: the later one first
    good(reverse(mon, event_of(first)))
    assert chain_ids(mon, FIRST) == [SECOND]


def test_reversing_a_change_puts_the_old_values_back_and_a_second_change_blocks_the_first(mon, store):
    first = good(change(mon, SECOND, fields={"title": "Second dinner, for seven"}))
    second = good(change(mon, SECOND, fields={"title": "Second dinner, for eight"}))
    r = reverse(mon, event_of(first))
    assert r.status_code == 409 and AGAIN in r.text, r.text
    rows = history_rows(mon)
    assert rows[event_of(first)]["cannot_reverse"] == AGAIN and rows[event_of(second)]["cannot_reverse"] is None
    good(reverse(mon, event_of(second)))
    assert node_props(store, SECOND)["title"] == "Second dinner, for seven"
    good(reverse(mon, event_of(first)))
    assert node_props(store, SECOND)["title"] == "Second dinner, for six"  # the old title is back


def test_reversing_a_removal_puts_the_node_back_between_its_two_neighbours(mon, store):
    a, b = chain_of_three(mon)
    removed = good(change(mon, a, remove=True))
    assert chain_ids(mon, FIRST) == [SECOND, b]
    good(reverse(mon, event_of(removed)))
    assert not archived(store, a)
    assert node_props(store, a)["predecessor_id"] == SECOND and node_props(store, b)["predecessor_id"] == a
    assert chain_ids(mon, FIRST) == [SECOND, a, b]


def test_a_removal_cannot_be_reversed_once_the_chain_changed_after_it(mon, store):
    a, b = chain_of_three(mon)
    removed = good(change(mon, a, remove=True))
    good(change(mon, b, fields={"title": "Dinner for twelve"}))  # the chain changed in between
    before = totals(store)
    r = reverse(mon, event_of(removed))
    assert r.status_code == 409 and AGAIN in r.text, r.text
    assert totals(store) == before and archived(store, a)
    assert history_rows(mon)[event_of(removed)]["cannot_reverse"] == AGAIN


def test_the_history_row_of_a_fresh_follow_up_event_says_it_can_be_reversed(mon, store):  # noqa: ARG001
    added = good(add(mon, FIRST, fields=MILESTONE))
    row = history_rows(mon)[event_of(added)]
    assert row["cannot_reverse"] is None and row["reversed_by"] is None, row


# ---------------------------------------------------------------- archive_node keeps a chain whole
def test_archiving_a_node_with_something_waiting_after_it_is_refused_with_the_sentence(mon, store):
    before = totals(store)
    refused(door(mon, "archive_node", {"node_id": FIRST}), *STILL_WAITING)
    assert totals(store) == before and not archived(store, FIRST)


def test_archiving_a_node_with_nothing_waiting_after_it_goes_through(mon, store):  # GUARD: passes today
    good(door(mon, "archive_node", {"node_id": "s-clean-out"}))
    assert archived(store, "s-clean-out")


def test_archiving_a_waiting_follow_up_with_nothing_behind_it_closes_the_chain_like_a_removal(mon, store):
    before = totals(store)
    refused(
        door(mon, "archive_node", {"node_id": FIRST}), *STILL_WAITING
    )  # must-refuse: the node with something waiting behind it
    assert totals(store) == before and not archived(store, FIRST)
    good(door(mon, "archive_node", {"node_id": SECOND}))  # twin: the waiting node with nothing behind it
    gone = node_props(store, SECOND)
    assert (
        gone.get("archived_at") is not None and gone.get("predecessor_id") is None
    )  # it no longer holds its place in the chain
    assert chain_ids(mon, FIRST) == []
    new = made(
        good(add(mon, FIRST, title="Dinner for eight", fields=MILESTONE))
    )  # the place behind m-dinner-party is free again
    assert node_props(store, new)["predecessor_id"] == FIRST


def test_archiving_a_middle_follow_up_closes_the_chain_up_like_a_removal(mon, store):
    a, b = chain_of_three(mon)
    good(door(mon, "archive_node", {"node_id": a}))
    gone = node_props(store, a)
    assert gone.get("archived_at") is not None and gone.get("predecessor_id") is None
    assert node_props(store, b)["predecessor_id"] == SECOND  # the node behind it now waits behind its predecessor
    assert chain_ids(mon, FIRST) == [SECOND, b]
    good(
        add(mon, FIRST, title="Dinner for twelve", fields=MILESTONE, reason="Twelve is a feast.")
    )  # the chain still takes a new one at its end


def test_the_guard_is_for_a_placed_square_and_archiving_waiting_follow_ups_is_the_removal(mon, store):
    a, b = chain_of_three(mon)  # m-dinner-party <- m-dinner-party-2 <- a <- b
    before = totals(store)
    refused(
        door(mon, "archive_node", {"node_id": FIRST}), *STILL_WAITING
    )  # a placed square with something waiting after it
    assert totals(store) == before and not archived(store, FIRST)
    good(
        door(mon, "archive_node", {"node_id": a})
    )  # a waiting follow-up with something behind it: never refused by the guard
    assert node_props(store, b)["predecessor_id"] == SECOND and chain_ids(mon, FIRST) == [SECOND, b]
    good(door(mon, "archive_node", {"node_id": b}))  # the last one
    assert chain_ids(mon, FIRST) == [SECOND] and node_props(store, b).get("predecessor_id") is None
    good(door(mon, "archive_node", {"node_id": SECOND}))  # and the first waiting one, now the last
    assert chain_ids(mon, FIRST) == []
    new = made(
        good(add(mon, FIRST, title="Dinner for eight", fields=MILESTONE))
    )  # the place behind the placed square is free again
    assert node_props(store, new)["predecessor_id"] == FIRST


# ---------------------------------------------------------------- read_node's new fields
def test_chain_parent_is_the_goal_the_first_placed_node_sits_under(mon):
    want = {"id": "g-kitchen", "title": "A kitchen I cook in every day"}
    assert node_read(mon, FIRST).get("chain_parent") == want
    assert node_read(mon, SECOND).get("chain_parent") == want
    assert (
        node_read(mon, "g-pantry").get("chain_parent") == want
    )  # a placed node with no predecessor is its own chain's start


def test_the_centre_has_no_chain_parent_and_an_empty_chain(mon):
    got = node_read(mon, "g-kitchen")
    assert "chain_parent" in got and got["chain_parent"] is None
    assert got.get("chain") == []


def test_a_chain_member_lists_its_fields_and_archived_ones_are_never_listed(mon, store):  # noqa: ARG001
    new = made(good(add(mon, FIRST, title="Dinner for eight", fields=MILESTONE)))
    chain = node_read(mon, FIRST)["chain"]
    assert [c["id"] for c in chain] == [SECOND, new]
    for entry in chain:
        assert {
            "id",
            "type",
            "title",
            "test_of_done",
            "target_date",
            "placement_reason",
            "placement_reason_source",
        } <= set(entry), entry
    assert (
        chain[1]["type"] == "Milestone"
        and chain[1]["placement_reason_source"] == "person"
        and chain[1]["placement_reason"] == REASON
    )
    good(change(mon, new, remove=True))
    assert chain_ids(mon, FIRST) == [SECOND]


def test_the_offers_are_true_exactly_where_the_operation_accepts(mon, store):  # noqa: ARG001
    make_achieved(mon, "m-shop-list")
    for node_id in (FIRST, SECOND, "g-pantry"):
        assert node_read(mon, node_id).get("offers_add_successor") is True, node_id
    for node_id in ("g-health", "g-kitchen", "s-clean-out", "m-shop-list"):
        got = node_read(mon, node_id)
        assert "offers_add_successor" in got and got["offers_add_successor"] is False, node_id
    assert node_read(mon, SECOND).get("offers_change_successor") is True
    for node_id in (FIRST, "g-pantry", "g-health", "g-kitchen", "s-clean-out", "m-shop-list"):
        got = node_read(mon, node_id)
        assert "offers_change_successor" in got and got["offers_change_successor"] is False, node_id


def test_an_offer_is_the_operations_own_answer_not_a_copy(mon, store):
    own_fields = {FIRST: MILESTONE, "g-pantry": GOAL, "g-health": GOAL, "s-clean-out": MILESTONE}
    for node_id, fields in own_fields.items():
        offered = node_read(mon, node_id).get("offers_add_successor")
        accepted = add(mon, node_id, fields=fields).status_code == 200
        assert offered is accepted, (node_id, offered, accepted)
    for node_id in (SECOND, FIRST, "g-pantry"):
        offered = node_read(mon, node_id).get("offers_change_successor")
        accepted = change(mon, node_id, fields={"title": node_props(store, node_id)["title"]}).status_code == 200
        assert offered is accepted, (node_id, offered, accepted)


# ---------------------------------------------------------------- the doors and History
@pytest.mark.parametrize("name", ["add_successor", "change_successor"])
def test_both_operations_answer_at_the_door(mon, name):
    r = mon.post(f"/api/ops/{name}", json={"idempotency_key": new_key()}, headers={"Origin": ORIGIN})
    assert r.status_code != 404 or r.json()["error"]["rule"] != "no_such_operation", (
        r.text
    )  # a body of nothing is refused, not "no such operation"


def test_history_still_answers_after_each_new_operation(mon, store):  # noqa: ARG001
    assert mon.get("/api/history").status_code == 200  # GUARD: before
    new = made(good(add(mon, FIRST, fields=MILESTONE)))
    assert mon.get("/api/history").status_code == 200
    good(change(mon, new, remove=True))
    got = mon.get("/api/history")
    assert got.status_code == 200, got.text
    json.dumps(got.json())
