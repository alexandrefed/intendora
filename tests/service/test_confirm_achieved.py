"""Step 9c: confirming a goal or milestone is one atomic step, and its successor takes the position with the reason written for it.
Written by the tester; the builder never edits tests/.

Acceptance check of the node: `confirm_achieved yes` writes achieved and replaced in one transaction, the successor gets the position with
placement_reason as its link reason; a failure keeps nothing; every confirmable Goal and Milestone lists confirm_achieved. Stories: 8.3.

The names (operation, input fields, refusal rule ids) are in the docstring of support_confirm_achieved.py; each arm says "derived" when it is the tester's
reading of Story 8.3 rather than a line of the node's check. Every refusal sits beside the allowed twin that proves the refusal is not a blanket
one, and every refusal checks the event count and `Meta.seq` before and after (support_record_and_patch.counts).
"""

import pytest
from support_confirm_achieved import (
    NEXT_REASON,
    SHARED_REASON,
    add_goal_heir,
    add_shared_link,
    all_supports,
    confirm,
    events_on,
    holder_of,
    js,
    link_of,
    live_supports,
    node_props,
    open_confirm,
)
from support_record_and_patch import CLOCK_MON, ORIGIN, bad, counts, day_body, good, new_key, nodes_of

AGENT = {"Intendora-Agent": "helper"}


@pytest.fixture
def store(tmp_path):
    s = open_confirm(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


def kinds(body):
    return [e["kind"] for e in body["events"]]


def is_achieved(store, node_id):
    p = node_props(store, node_id)
    return p.get("status") == "achieved" or p.get("achieved_at") is not None


# ------------------------------------------------------------------ refusals first, each with its allowed twin
def test_an_ongoing_goal_is_refused_and_nothing_is_written(mon, store):
    before = counts(store)
    bad(confirm(mon, "g-ongoing"), 409, "an_ongoing_goal_is_never_confirmed")
    assert counts(store) == before
    assert not is_achieved(store, "g-ongoing")


def test_a_goal_that_is_not_ongoing_is_confirmed_beside_it(mon, store):
    """The allowed twin: g-lone is an ordinary Goal with a test of done, and no successor."""
    body = good(confirm(mon, "g-lone"))
    assert kinds(body) == ["achieved"]
    assert node_props(store, "g-lone")["status"] == "achieved"
    assert node_props(store, "g-lone")["achieved_at"] is not None


@pytest.mark.parametrize("node_id", ["h-a", "s-one", "q-a"])
def test_only_a_goal_or_a_milestone_is_confirmed(mon, store, node_id):
    """derived: a Habit is never done, a Step is done by `done`, a Quest is delivered."""
    before = counts(store)
    bad(confirm(mon, node_id), 409, "only_a_goal_or_milestone_is_confirmed")
    assert counts(store) == before


def test_an_unknown_outcome_is_invalid_beside_the_three_known_ones(mon, store):
    """derived: the three outcomes are the only ones; each of them is accepted on a node of its own."""
    before = counts(store)
    bad(confirm(mon, "m-d", outcome="maybe"), 422, "an_outcome_is_yes_not_yet_or_another_way", field="outcome")
    assert counts(store) == before
    good(confirm(mon, "m-d", outcome="not_yet"))
    good(confirm(mon, "m-e", outcome="another_way", open_children="keep"))
    good(confirm(mon, "m-d", outcome="yes"))


def test_a_node_already_achieved_is_not_confirmed_again_but_the_same_key_replays(mon, store):
    """derived: a second confirmation with a new key is refused; a retry with the first key writes nothing and says it replayed."""
    key = new_key()
    first = good(confirm(mon, "m-d", key=key))
    before = counts(store)
    again = good(confirm(mon, "m-d", key=key))
    assert again["result"]["replayed"] is True and again["events"] == [first["events"][0]]
    assert counts(store) == before
    bad(confirm(mon, "m-d"), 409, "a_node_is_confirmed_once")
    assert counts(store) == before


def test_an_agent_cannot_confirm_but_the_person_can(client, store):
    """derived: confirming is the person's, in the app (8.2: Surfaces W only). The door names the actor; an agent on the command line is refused."""
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)
    before = counts(store)
    r = c.post(
        "/api/ops/confirm_achieved",
        json={"node_id": "m-d", "outcome": "yes", "idempotency_key": new_key()},
        headers=AGENT,
    )
    assert r.status_code == 409, (r.status_code, r.text)
    err = r.json()["error"]
    assert err["code"] == "refused" and err["nothing_written"] is True, err
    assert counts(store) == before
    assert not is_achieved(store, "m-d")
    good(confirm(c, "m-d"))


# ------------------------------------------------------------------ the one atomic step
def test_yes_writes_achieved_and_replaced_in_one_transaction_and_the_successor_takes_the_position(mon, store):
    link_before = live_supports(store, "m-a", "g-centre")
    assert [x["position"] for x in link_before] == [3]
    body = good(confirm(mon, "m-a", note="Done on the day."))

    # one transaction: the two events come back together, and their sequence numbers follow each other
    assert kinds(body) == ["achieved", "replaced"], body["events"]
    assert body["events"][1]["seq"] == body["events"][0]["seq"] + 1

    a = node_props(store, "m-a")
    assert a["status"] == "achieved" and a["achieved_at"] is not None
    achieved = events_on(store, "m-a", "achieved")
    assert len(achieved) == 1
    assert (achieved[0]["actor"], achieved[0]["via"], achieved[0]["note"]) == ("person", "web", "Done on the day.")
    assert achieved[0]["before_json"] and achieved[0]["after_json"]

    # the successor takes the same position under the same parent, with the reason written for it
    assert holder_of(store, "g-centre", 3) == ["m-next"]
    (link,) = live_supports(store, "m-next", "g-centre")
    assert link["position"] == 3
    assert link["reason"] == NEXT_REASON and link["reason_source"] == "person"
    nxt = node_props(store, "m-next")
    assert "placement_reason" not in nxt and "placement_reason_source" not in nxt
    # the replaced link no longer holds the position
    assert all(
        x.get("position") is None or x.get("ended_at") is not None for x in all_supports(store, "m-a", "g-centre")
    )

    replaced = events_on(store, "m-next", "replaced")
    assert len(replaced) == 1
    both = (replaced[0]["before_json"] or "") + (replaced[0]["after_json"] or "")
    assert both.count(NEXT_REASON) >= 2, (
        "the replaced event records the placement reason before and the link reason after"
    )
    assert js(replaced[0]["after_json"]).get("position") == 3

    # the patch shows the successor in the grid
    assert any(c["node_id"] == "m-next" for c in body["patch"]["cells"]), body["patch"]["cells"]


def test_a_new_reason_for_the_successor_link_replaces_the_placement_reason(mon, store):
    """derived: the optional `reason` input is what the person wrote in the sheet; it is theirs (`person`)."""
    good(confirm(mon, "m-a", reason="Because the first step is behind us."))
    (link,) = live_supports(store, "m-next", "g-centre")
    assert (link["reason"], link["reason_source"]) == ("Because the first step is behind us.", "person")


def test_a_successor_with_no_placement_reason_carries_the_replaced_links_reason(mon, store):
    """derived (Story 8.3): carried, never counted as the person's."""
    (old,) = live_supports(store, "m-b", "g-b")
    good(confirm(mon, "m-b"))
    assert holder_of(store, "g-b", 6) == ["m-b-next"]
    (link,) = live_supports(store, "m-b-next", "g-b")
    assert link["reason"] == old["reason"] == "m-b helps g-b"
    assert link["reason_source"] == f"carried:{old['id']}"


def test_a_node_with_no_successor_leaves_its_position_empty_and_is_not_an_error(mon, store):
    """derived: the empty position offers `Place something here`, never an error."""
    body = good(confirm(mon, "m-d"))
    assert kinds(body) == ["achieved"]
    assert holder_of(store, "g-b", 8) == []
    assert is_achieved(store, "m-d")


def test_a_successor_that_supports_another_live_parent_keeps_its_place_there(mon, store):
    """derived: only the position under the confirmed node's parent changes."""
    add_shared_link(store)
    other = live_supports(store, "m-c-next", "g-a")
    assert [x["position"] for x in other] == [4]
    good(confirm(mon, "m-c"))
    assert holder_of(store, "g-b", 7) == ["m-c-next"]
    assert live_supports(store, "m-c-next", "g-a") == other, "the place under the other parent is untouched"
    (link,) = live_supports(store, "m-c-next", "g-b")
    assert link["reason"] == SHARED_REASON


# ------------------------------------------------------------------ a failure keeps nothing
def test_a_placement_that_breaks_a_rule_changes_nothing_and_names_the_rule(mon, store):
    """The node's check: a failure keeps nothing. A Goal named as the successor of a Milestone cannot support the Milestone's parent
    (a Goal never supports a Milestone), so the placement is refused and the confirmation with it. The twin is the next test."""
    add_goal_heir(store)
    # m-spare sits under the Milestone m-a: its successor would have to support a Milestone
    before = counts(store)
    bad(confirm(mon, "m-spare"), 409, "that_link_is_not_allowed_between_these_types")
    assert counts(store) == before
    assert not is_achieved(store, "m-spare")
    assert node_props(store, "g-heir").get("placement_reason") == "It follows."
    assert store.query("MATCH (:Node {id:'g-heir'})-[r:SUPPORTS]->() RETURN count(r) AS n")[0]["n"] == 0
    assert link_of(store, "m-spare", "q-a", "BLOCKS").get("satisfied_at") is None


def test_the_same_confirmation_without_the_unplaceable_successor_goes_through(mon, store):
    good(confirm(mon, "m-spare"))
    assert is_achieved(store, "m-spare")


# ------------------------------------------------------------------ links and children
def test_the_links_whose_blocker_is_the_confirmed_node_are_satisfied(mon, store):
    """derived. REQUIRES m-a -> g-a has g-a as its blocker; BLOCKS m-spare -> q-a has m-spare. Confirming one satisfies only its own links."""
    assert link_of(store, "m-a", "g-a", "REQUIRES").get("satisfied_at") is None
    good(confirm(mon, "g-a"))
    assert link_of(store, "m-a", "g-a", "REQUIRES").get("satisfied_at") is not None
    assert link_of(store, "m-spare", "q-a", "BLOCKS").get("satisfied_at") is None, "another blocker's link stays open"
    good(confirm(mon, "m-spare"))
    assert link_of(store, "m-spare", "q-a", "BLOCKS").get("satisfied_at") is not None


def test_not_yet_achieves_nothing_and_marks_nothing(mon, store):
    """derived."""
    before = counts(store)
    body = good(confirm(mon, "m-a", outcome="not_yet"))
    assert body["events"] == []
    assert counts(store) == before
    assert not is_achieved(store, "m-a")
    assert holder_of(store, "g-centre", 3) == ["m-a"], "the successor does not move"


def test_another_way_with_archive_archives_each_open_child_in_the_same_transaction(mon, store):
    """derived."""
    seen = {c: len(events_on(store, c, "changed")) for c in ("m-e1", "m-e2")}  # the loader already wrote some
    body = good(confirm(mon, "m-e", outcome="another_way", open_children="archive"))
    assert is_achieved(store, "m-e")
    assert kinds(body).count("achieved") == 1 and kinds(body).count("changed") == 2, kinds(body)
    for child in ("m-e1", "m-e2"):
        assert node_props(store, child).get("archived_at") is not None, child
        assert len(events_on(store, child, "changed")) == seen[child] + 1, child


def test_another_way_with_keep_leaves_the_open_children_as_they_are(mon, store):
    """derived."""
    body = good(confirm(mon, "m-f", outcome="another_way", open_children="keep"))
    assert is_achieved(store, "m-f")
    assert kinds(body) == ["achieved"]
    assert node_props(store, "m-f1").get("archived_at") is None
    assert len(live_supports(store, "m-f1", "m-f")) == 1


def test_the_centre_goal_with_a_successor_hands_the_two_review_habits_to_it(mon, store):
    """derived (Story 8.3, centre): the Habits with role weekly_review and monthly_revision are re-linked to the successor in the same
    transaction and the settings stay as they are. What the new centre's own position or flag is, is not pinned here."""
    settings = store.query("MATCH (s:Settings {key:'settings'}) RETURN properties(s) AS p")[0]["p"]
    for h in ("h-week", "h-month"):
        assert len(live_supports(store, h, "g-centre")) == 1 and live_supports(store, h, "g-next") == []
    good(confirm(mon, "g-centre"))
    for h in ("h-week", "h-month"):
        assert live_supports(store, h, "g-centre") == [], h
        assert len(live_supports(store, h, "g-next")) == 1, h
    assert store.query("MATCH (s:Settings {key:'settings'}) RETURN properties(s) AS p")[0]["p"] == settings


# ------------------------------------------------------------------ what the day lists
def test_every_confirmable_goal_and_milestone_lists_confirm_achieved(store):
    """The node's check, the last clause. A Goal or Milestone that is not ongoing, not achieved and not parked lists the action;
    an ongoing Goal, a Quest and a Habit never do. (A parked branch is not pinned: the story is silent.)"""
    from support_record_and_patch import NOW_MON

    states = nodes_of(day_body(store, now=NOW_MON))
    for node_id in ("g-a", "g-b", "m-a"):
        assert "confirm_achieved" in states[node_id]["actions"], (node_id, states[node_id]["actions"])
    assert "confirm_achieved" not in states["g-ongoing"]["actions"]
    assert "confirm_achieved" not in states["q-a"]["actions"]
    assert all(
        "confirm_achieved" not in s["actions"] for s in states.values() if s["type"] in ("habit", "step", "quest")
    )
