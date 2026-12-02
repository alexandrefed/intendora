"""Reopening a kept part of the setup: its kept answers come back as drafts, and keeping it again edits the kept nodes instead of creating new ones (architecture 8.3 "A kept session can be
reopened; its changes are then ordinary edits"; 8.2 `open_session`, `save_draft`, `keep_session`, 8.4 reversals; 00-setup-overview). Written by the tester; the builder never edits tests/.

Today `save_draft` on a kept part is refused with `this_session_is_already_kept` ("Reopen it in Intendora first") and no operation reopens. Names (derived; the spec names no operation):
    POST /api/ops/reopen_session {session, scope?, idempotency_key}   the person in the app only; `session` and `scope` as `open_session` takes them.
        on a KEPT part: removes the part's key from `Settings.setup_kept`, writes one draft for each kept answer (keyed as the original drafts were, valued from the kept node's or link's CURRENT
        value), and writes ONE `changed` event (op `reopen_session`) on the Settings; the write result carries `undo` = `{operation: "reverse_event", event_id}`.
        refused (HTTP 409 or 422, nothing written): a part that is not kept; an agent (409); an AI's connection token (403).
    reverse_event on that event: puts the part back in `setup_kept` and removes the drafts the reopen wrote.
    The first sitting is kept for real with the `Sitting` of support_keepv2 (the real Keep path, on an empty store). `centre` is Sitting A's first part (the one the page reopens); `ring` makes
    related goals and their links.
Each must-refuse sits beside its allowed twin. "derived" marks the tester's reading.
"""

import json

import pytest
from support_keep_session import node_count, settings
from support_keepv2 import Sitting, goal, save
from support_readiness_and_acknowledge import AGENT
from support_record_and_patch import CLOCK_MON, ORIGIN, new_key
from support_setup_drafts_and_tools import body, refuse

from conftest import mod


@pytest.fixture
def sitting(tmp_path):
    s = Sitting(tmp_path / "sitting")
    yield s
    s.close()


@pytest.fixture
def page(client, sitting):
    return client(sitting.store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def values(store):
    """`{draft key: value}` of every draft."""
    return {
        r["k"]: json.loads(r["v"]) if isinstance(r["v"], str) else r["v"]
        for r in store.query("MATCH (d:Draft) RETURN d.key AS k, d.value_json AS v")
    }


def keep_centre(sitting):
    """The centre kept for real; returns the answers as drafted just before the Keep."""
    sitting.save("centre")
    save(sitting.store, body("1.4b", "Yes"))
    originals = values(sitting.store)
    sitting.keep("centre")
    return originals


def kept_keys(store):
    return [str(k) for k in settings(store)["setup_kept"]]


def counts(store):
    return (
        store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"],
        store.query("MATCH (m:Meta {key:'schema'}) RETURN m.seq AS seq")[0]["seq"],
    )


def reopen(c, session="centre", headers=None, origin=ORIGIN, **more):
    sent = {} if origin is None else {"Origin": origin}
    sent.update(headers or {})
    return c.post(
        "/api/ops/reopen_session", json={"session": session, "idempotency_key": new_key(), **more}, headers=sent
    )


def ok(response):
    assert response.status_code == 200, (response.status_code, response.text)
    out = response.json()
    assert out["ok"] is True, out
    return out


def refused(response, statuses=(409, 422)):
    assert response.status_code in statuses, (response.status_code, response.text)
    err = response.json()["error"]
    assert err["rule"] != "no_such_operation", "the operation does not exist yet"
    assert err["nothing_written"] is True, err
    return err


def centre_id(store):
    return store.query("MATCH (g:Goal {centre: true}) RETURN g.id AS id")[0]["id"]


# ---------------------------------------------------------------- refusals first, each beside its twin
def test_a_part_that_is_not_kept_cannot_be_reopened_but_a_kept_one_can(sitting, page):
    keep_centre(sitting)
    before, kept = counts(sitting.store), kept_keys(sitting.store)
    refused(reopen(page, "ring"))  # the ring is not kept yet
    assert counts(sitting.store) == before and kept_keys(sitting.store) == kept
    ok(reopen(page, "centre"))


def test_an_agent_and_an_ai_token_cannot_reopen_but_the_person_can(sitting, page):
    keep_centre(sitting)
    before, kept = counts(sitting.store), kept_keys(sitting.store)
    refused(reopen(page, headers=AGENT, origin=None), statuses=(409,))
    token = mod("ops.connections").connect_ai(sitting.store, {"name": "Walker"}, actor="person", via="web")["result"][
        "token"
    ]
    refused(reopen(page, headers={"Authorization": f"Bearer {token}"}), statuses=(403,))
    assert counts(sitting.store) == before and kept_keys(sitting.store) == kept and values(sitting.store) == {}
    ok(reopen(page))


def test_a_draft_is_refused_on_a_kept_part_and_accepted_once_it_is_reopened(sitting, page):
    keep_centre(sitting)
    refuse(lambda: save(sitting.store, body("1.4a", "A new line.")), "this_session_is_already_kept")
    ok(reopen(page))
    save(sitting.store, body("1.4a", "A new line."))  # the twin


# ---------------------------------------------------------------- what the reopen writes
def test_reopening_removes_the_part_from_the_kept_list_and_writes_one_changed_event(sitting, page):
    keep_centre(sitting)
    assert "centre" in kept_keys(sitting.store)
    before = counts(sitting.store)
    out = ok(reopen(page))
    assert "centre" not in kept_keys(sitting.store)
    assert counts(sitting.store) == (before[0] + 1, before[1] + 1), (
        "one event and one step of the sequence, whatever the number of drafts"
    )
    (event,) = out["events"]
    assert event["kind"] == "changed"
    row = sitting.store.query(
        "MATCH (e:Event {id: $id})-[:ON]->(s:Settings) RETURN e.op AS op, e.actor AS actor, e.via AS via",
        {"id": event["id"]},
    )
    assert [(r["op"], r["actor"], r["via"]) for r in row] == [("reopen_session", "person", "web")]
    assert out["undo"] == {"operation": "reverse_event", "event_id": event["id"]}


def test_each_kept_answer_comes_back_as_a_draft_with_its_original_key_and_value(sitting, page):
    originals = keep_centre(sitting)
    assert values(sitting.store) == {}, "Keep consumed the drafts"
    ok(reopen(page))
    back = values(sitting.store)
    must = ["centre|1.2|0", "centre|1.4a|0", "centre|2.1|0", "centre|2.2|0", "centre|2.6|0", "centre|1.9|0"]
    assert set(must) <= set(back), sorted(set(must) - set(back))
    assert set(back) <= set(originals), sorted(set(back) - set(originals))  # nothing the person never answered
    for key in must:
        assert back[key] == originals[key], key
    assert len(back) >= 8


def test_an_edit_made_in_the_grid_after_the_keep_shows_in_the_draft(sitting, page):
    originals = keep_centre(sitting)
    assert originals["centre|1.2|0"] == "2027-08-31"
    from datetime import date

    sitting.store.query(
        "MATCH (g:Goal {centre: true}) SET g.target_date = $d RETURN g.id AS id", {"d": date(2027, 9, 30)}
    )
    ok(reopen(page))
    back = values(sitting.store)
    assert back["centre|1.2|0"] == "2027-09-30", back["centre|1.2|0"]
    assert back["centre|1.4a|0"] == originals["centre|1.4a|0"], "what was not edited is as it was kept"


def test_the_script_and_open_session_serve_the_reopened_drafts(sitting, page):
    keep_centre(sitting)
    ok(reopen(page))
    script = page.get("/api/setup/script?session=centre")
    assert script.status_code == 200, script.text
    keys = {d["key"] for d in script.json()["drafts"]}
    assert {"centre|1.2|0", "centre|1.4a|0"} <= keys, sorted(keys)
    opened = page.post(
        "/api/ops/open_session", json={"session": "centre", "idempotency_key": new_key()}, headers={"Origin": ORIGIN}
    )
    assert opened.status_code == 200, opened.text


# ---------------------------------------------------------------- keeping again edits what is kept
def test_editing_a_draft_and_keeping_again_changes_the_same_node_and_makes_no_new_one(sitting, page):
    keep_centre(sitting)
    centre = centre_id(sitting.store)
    nodes_before = node_count(sitting.store)
    before = counts(sitting.store)
    ok(reopen(page))
    save(sitting.store, body("1.4a", "The log shows the Wren out and back, and I signed it myself."))
    sitting.keep("centre")
    assert "centre" in kept_keys(sitting.store)
    assert node_count(sitting.store) == nodes_before and centre_id(sitting.store) == centre, "keeping again made a node"
    assert goal(sitting.store, centre)["test_of_done"] == "The log shows the Wren out and back, and I signed it myself."
    assert values(sitting.store) == {}, "the drafts were consumed again"
    written = sitting.store.query(
        "MATCH (e:Event)-[:ON]->(:Node {id: $id}) WHERE e.op = 'keep_session' RETURN e.kind AS kind, e.seq AS seq ORDER BY e.seq",
        {"id": centre},
    )
    assert written and {w["kind"] for w in written[-1:]} == {"changed"}, (
        written
    )  # an ordinary edit, written as a change
    assert counts(sitting.store)[0] > before[0]


def test_reopening_and_keeping_again_without_an_edit_leaves_the_kept_goal_as_it_was(sitting, page):
    keep_centre(sitting)
    centre = centre_id(sitting.store)

    def shown():
        return {k: v for k, v in goal(sitting.store, centre).items() if not k.endswith("_at")}

    before, nodes = shown(), node_count(sitting.store)
    ok(reopen(page))
    sitting.keep("centre")
    assert shown() == before and node_count(sitting.store) == nodes


# ---------------------------------------------------------------- the ring: the goals and their links
def ring_goals(store):
    return {
        r["id"]: r["t"]
        for r in store.query("MATCH (g:Goal) WHERE coalesce(g.centre, false) = false RETURN g.id AS id, g.title AS t")
    }


def test_reopening_the_ring_brings_back_every_goal_and_keeping_again_creates_none_but_a_new_answer_creates_one(
    sitting, page
):
    keep_centre(sitting)
    sitting.save("ring")
    sitting.keep("ring")
    goals = ring_goals(sitting.store)
    assert len(goals) == 6
    victim = sorted(goals)[0]
    sitting.store.query(
        "MATCH (g:Goal {id: $id}) SET g.title = $t RETURN g.id AS id",
        {"id": victim, "t": "A title changed in the grid"},
    )
    links_before = sitting.store.query(
        "MATCH (:Node)-[r:SUPPORTS]->(:Node {id: $c}) RETURN count(r) AS n", {"c": centre_id(sitting.store)}
    )[0]["n"]
    ok(reopen(page, "ring"))
    assert "ring" not in kept_keys(sitting.store) and "centre" in kept_keys(sitting.store)
    text = json.dumps(values(sitting.store))
    assert "A title changed in the grid" in text, "an edit made in the grid shows in the reopened drafts"
    for gid, title in goals.items():
        assert (title if gid != victim else "A title changed in the grid") in text, (gid, title)
    sitting.keep("ring")
    assert set(ring_goals(sitting.store)) == set(goals), "keeping again made, or lost, a goal"
    assert ring_goals(sitting.store)[victim] == "A title changed in the grid"
    assert (
        sitting.store.query(
            "MATCH (:Node)-[r:SUPPORTS]->(:Node {id: $c}) RETURN count(r) AS n", {"c": centre_id(sitting.store)}
        )[0]["n"]
        == links_before
    )
    # a new answer in the reopened part still creates, as it always did
    ok(reopen(page, "ring"))
    save(sitting.store, body("4.1", "A goal about the weather", item="9"))
    save(sitting.store, body("4.3", "It decides when I can sail.", item="new:4.1.9"))
    sitting.keep("ring")
    after = ring_goals(sitting.store)
    assert len(after) == 7 and set(goals) <= set(after), after
    assert [t for t in after.values() if t == "A goal about the weather"] == ["A goal about the weather"]


# ---------------------------------------------------------------- the reopen can be undone
def test_reversing_the_reopen_puts_the_part_back_as_kept_and_removes_the_drafts_it_wrote(sitting, page):
    keep_centre(sitting)
    before_kept = kept_keys(sitting.store)
    out = ok(reopen(page))
    assert values(sitting.store) and "centre" not in kept_keys(sitting.store)
    undone = page.post(
        "/api/ops/reverse_event",
        json={"event_id": out["undo"]["event_id"], "idempotency_key": new_key()},
        headers={"Origin": ORIGIN},
    )
    assert undone.status_code == 200, undone.text
    assert kept_keys(sitting.store) == before_kept
    assert values(sitting.store) == {}, "the reopened drafts were removed"
    assert (
        sitting.store.query(
            "MATCH (:Event {kind:'undone'})-[:REVERSES]->(e:Event {id: $id}) RETURN count(e) AS n",
            {"id": out["undo"]["event_id"]},
        )[0]["n"]
        == 1
    )
    refuse(lambda: save(sitting.store, body("1.4a", "x")), "this_session_is_already_kept")  # kept again
