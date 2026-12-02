"""Group some under a new middle Goal: tick the children to group, name the new Goal and say why it supports the parent; one write moves them under it, each keeping its own reason, and frees their positions
(FR-7; EXPERIENCE.md line 215; UX 03 line 35; Story 7.6; node `group-middle`; "no screen designed: derived ... the plainest flow"). Written by the tester; the builder never edits tests/.

Names (derived; the spec names the operation and the fields in the brief only):
    POST /api/ops/group_under {parent_id, child_ids (two or more), title, reason, idempotency_key}   the person in the app only. One transaction:
      * creates the middle Goal `title`, linked to the parent with SUPPORTS, the reason `reason` (source `person`) and ONE of the positions the grouped children freed;
      * moves each child's SUPPORTS link under the middle Goal: a new live link with the child's own reason and reason source UNCHANGED, at a position under the middle Goal (distinct, 1 to 8, in the order
        the children held under the parent);
      * ends each old link as `retire_link` does (`ended_at`, the position kept as `position_was`), keeping it as history; no child keeps a live link to the parent;
      * its events carry the one moment of the transaction; the write result's `undo` is `{operation: "reverse_event", event_id}`.
    Refused (HTTP 409 or 422, nothing written): fewer than two children; an empty reason; an empty title; a child that is not under that parent; an unknown parent; an agent (409); an AI's token (403).
    reverse_event on the event restores the old links (their positions and reasons) and takes the middle Goal and its link away.
The store is the day grid (`day_grid` of conftest): g-a holds seven children at positions 1 to 7; `h-daily` (1) and `h-weekdays` (2) are grouped, the second one's link source being made `suggested:agent:scribe`
to show that a source is carried and not rewritten. Every refusal sits beside the allowed twin. "derived" marks the tester's reading.
"""

import pytest
from support_note_shown import refused_somehow
from support_readiness_and_acknowledge import AGENT
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, counts, good, new_key, open_loaded, post

from conftest import mod

PARENT = "g-a"
KIDS = ["h-daily", "h-weekdays"]
TITLE = "Daily rhythm"
REASON = "These two together set the rhythm of the whole branch."
AGENT_SOURCE = "suggested:agent:scribe"


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    s.query(
        "MATCH (:Node {id:'h-weekdays'})-[r:SUPPORTS]->(:Node {id:$p}) SET r.reason_source = $s RETURN count(r) AS n",
        {"p": PARENT, "s": AGENT_SOURCE},
    )
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def group(c, children=None, title=TITLE, reason=REASON, parent=PARENT, **more):
    body = {
        "parent_id": parent,
        "child_ids": KIDS if children is None else children,
        "title": title,
        "reason": reason,
        "idempotency_key": new_key(),
        **more,
    }
    return post(c, "group_under", body)


def links(store, child, parent, live=True):
    cond = "r.ended_at IS NULL" if live else "r.ended_at IS NOT NULL"
    return [
        r["p"]
        for r in store.query(
            f"MATCH (:Node {{id:$c}})-[r:SUPPORTS]->(:Node {{id:$p}}) WHERE {cond} RETURN properties(r) AS p",
            {"c": child, "p": parent},
        )
    ]


def middle_of(store):
    rows = store.query("MATCH (g:Goal {title:$t}) RETURN g.id AS id", {"t": TITLE})
    return [r["id"] for r in rows]


# ---------------------------------------------------------------- refusals first, each beside the allowed twin
@pytest.mark.parametrize(
    "children", [[], ["h-daily"], ["h-daily", "h-daily"]], ids=["none", "one", "the same one twice"]
)
def test_fewer_than_two_children_is_refused_beside_two(mon, store, children):
    before = counts(store)
    refused_somehow(group(mon, children))
    assert counts(store) == before and middle_of(store) == []
    good(group(mon))


def test_an_empty_reason_or_an_empty_title_is_refused_beside_both_given(mon, store):
    before = counts(store)
    for reason in ("", "   "):
        refused_somehow(group(mon, reason=reason))
    refused_somehow(group(mon, title="  "))
    assert counts(store) == before and middle_of(store) == []
    good(group(mon))


def test_a_child_that_is_not_under_that_parent_is_refused_and_nothing_moves(mon, store):
    before = counts(store)
    refused_somehow(group(mon, ["h-daily", "h-b-only"]))  # h-b-only is under g-b
    refused_somehow(group(mon, ["h-daily", "g-centre"]))  # the centre is under nothing
    refused_somehow(
        group(mon, ["h-daily", "h-nopos"])
    )  # a node with no live link under this parent's positions? it is under g-a but positionless: still a child
    assert counts(store) == before and middle_of(store) == []
    assert [p["position"] for p in links(store, "h-daily", PARENT)] == [1]
    good(group(mon))


def test_an_unknown_parent_is_refused(mon, store):
    before = counts(store)
    r = group(mon, parent="g-nosuch")
    assert r.status_code in (404, 409, 422) and r.json()["error"]["rule"] != "no_such_operation", r.text
    assert counts(store) == before
    good(group(mon))


def test_an_agent_and_an_ai_token_cannot_group_but_the_person_can(mon, store):
    before = counts(store)
    body = {"parent_id": PARENT, "child_ids": KIDS, "title": TITLE, "reason": REASON, "idempotency_key": new_key()}
    refused_somehow(mon.post("/api/ops/group_under", json=body, headers=AGENT), statuses=(409,))
    token = mod("ops.connections").connect_ai(store, {"name": "Walker"}, actor="person", via="web", now=NOW_MON)[
        "result"
    ]["token"]
    r = mon.post(
        "/api/ops/group_under",
        json={**body, "idempotency_key": new_key()},
        headers={"Origin": ORIGIN, "Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403, r.text
    assert counts(store) == before and middle_of(store) == []
    good(group(mon))


# ---------------------------------------------------------------- one write
def test_one_write_makes_the_middle_goal_with_the_reason_at_a_freed_position(mon, store):
    before = counts(store)
    body = good(group(mon))
    (middle,) = middle_of(store)
    assert (
        mod("store")
        and store.query("MATCH (g:Goal {id:$id}) RETURN g.archived_at AS a", {"id": middle})[0]["a"] is None
    )
    (link,) = links(store, middle, PARENT)
    assert link["reason"] == REASON and link["reason_source"] == "person", link
    assert link["position"] in (1, 2), (
        f"the middle Goal takes one of the positions the children freed: {link['position']}"
    )
    assert counts(store)[0] > before[0] and body["events"]
    moments = {r["at"] for r in store.query("MATCH (e:Event) WHERE e.seq > $s RETURN e.at AS at", {"s": before[1]})}
    assert len(moments) == 1, "one transaction: one moment"


def test_each_child_keeps_its_reason_and_its_source_under_the_middle_goal_and_the_old_links_stay_as_history(mon, store):
    olds = {k: links(store, k, PARENT)[0] for k in KIDS}
    assert olds["h-weekdays"]["reason_source"] == AGENT_SOURCE and olds["h-daily"]["position"] == 1
    good(group(mon))
    (middle,) = middle_of(store)
    for child in KIDS:
        (new,) = links(store, child, middle)
        assert (new["reason"], new["reason_source"]) == (olds[child]["reason"], olds[child]["reason_source"]), child
        assert links(store, child, PARENT) == [], f"{child} still has a live link to the parent"
        (old,) = links(store, child, PARENT, live=False)
        assert (
            old["id"] == olds[child]["id"]
            and old["ended_at"] is not None
            and old.get("position_was") == olds[child]["position"]
        )
        assert old.get("position") is None
    places = [links(store, child, middle)[0]["position"] for child in KIDS]
    assert places == sorted(places) and len(set(places)) == 2 and all(1 <= p <= 8 for p in places), places


def test_the_children_positions_under_the_parent_are_freed_and_the_other_children_do_not_move(mon, store):
    others = {
        k: links(store, k, PARENT)[0]["position"] for k in ("q-trip", "h-slots", "h-count2", "s-placed", "h-monthly")
    }
    good(group(mon))
    (middle,) = middle_of(store)
    held = {
        r["p"]["position"]
        for r in store.query(
            "MATCH (:Node)-[r:SUPPORTS]->(:Node {id:$p}) WHERE r.ended_at IS NULL AND r.position IS NOT NULL RETURN properties(r) AS p",
            {"p": PARENT},
        )
    }
    assert {k: links(store, k, PARENT)[0]["position"] for k in others} == others
    assert len(held) == 6 and links(store, middle, PARENT)[0]["position"] in held and len({1, 2} - held) == 1, (
        "one freed position stays free"
    )


def test_a_full_parent_can_still_group_because_the_children_free_places(mon, store):
    mod("ops.nodes").create_node(
        store,
        {"type": "Step", "title": "The eighth", "parent_id": PARENT, "position": 8, "reason": "Fills the block.", "idempotency_key": new_key()},
        actor="person", via="web", now=NOW_MON,
    )  # fmt: skip
    good(group(mon))
    (middle,) = middle_of(store)
    positions = [
        r["p"]
        for r in store.query(
            "MATCH (:Node)-[r:SUPPORTS]->(:Node {id:$p}) WHERE r.ended_at IS NULL AND r.position IS NOT NULL RETURN r.position AS p",
            {"p": PARENT},
        )
    ]
    assert (
        len(positions) == len(set(positions))
        and len(positions) <= 8
        and links(store, middle, PARENT)[0]["position"] in positions
    )


def test_a_retry_with_the_same_key_writes_nothing_more(mon, store):
    key = new_key()
    good(group(mon, idempotency_key=key))
    before = counts(store)
    again = group(mon, idempotency_key=key)
    assert again.status_code == 200, again.text
    assert counts(store) == before and len(middle_of(store)) == 1


# ---------------------------------------------------------------- undo
def test_reversing_the_write_puts_the_children_back_and_takes_the_middle_goal_away(mon, store):
    olds = {k: links(store, k, PARENT)[0] for k in KIDS}
    body = good(group(mon))
    assert body["undo"]["operation"] == "reverse_event", body["undo"]
    (middle,) = middle_of(store)
    good(post(mon, "reverse_event", {"event_id": body["undo"]["event_id"], "idempotency_key": new_key()}))
    for child in KIDS:
        (back,) = links(store, child, PARENT)
        assert (back["position"], back["reason"], back["reason_source"]) == (
            olds[child]["position"],
            olds[child]["reason"],
            olds[child]["reason_source"],
        ), child
        assert links(store, child, middle) == []
    assert links(store, middle, PARENT) == [], "the middle Goal is still linked to the parent"
