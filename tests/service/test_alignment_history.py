"""Setup rebuild T1, test A (decision 0019 point 15, priority 1): every change to a node is recorded and everyone stays aligned. Written by the tester; the builder never edits tests/.

The point: the person's edits in the app, the AI's and any agent's each leave a History entry that says WHO, WHEN and WHY, and the page, the AI and an agent read the same current state
and the same history.

What exists today (checked on forgejo/main 3d6f16a3): an edit through any door is one `changed` event with `actor`, `via` (`ai:<connection id>` for an AI) and `at`, and every reader already sees the new title.
What is missing, and what these tests fail on: the WHY. Names the builder implements (derived from point 15):
    edit_node and edit_link take an optional `reason` (text, the one line of why; a blank one is refused `a_reason_cannot_be_empty`, as edit_link's already is), stored on the event;
    every History entry (`ops.history.read_history`, so `GET /api/history`, the connector's `read_history` and the page's History panel) carries `why`: the reason text, or null when none was given;
    an entry's `who` stays what it is: `actor`, `via` and the sentence's name (`You`, or the connection's name).
Each refusal sits beside its allowed twin: an edit with no reason is still accepted and shows `why: null` (so the reason is optional, never forced).
"""

import pytest
from support_connector_reads import close_world, make_world
from support_edit_node_link import version_of
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, bad, good, new_key, open_loaded
from support_store import connect_who

from conftest import mod
from intendora.ops import Invalid

NEW_TITLE = "Renamed with a reason"
WHY = "The old name described the plan, not the goal."


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


def ai_edit(store, who, node_id, fields, reason=None):
    body = {"node_id": node_id, "version": version_of(store, node_id), "fields": fields, "idempotency_key": new_key()}
    if reason is not None:
        body["reason"] = reason
    return mod("ops.nodes").edit_node(store, body, **who.kw, now=NOW_MON)


def page_edit(page, store, node_id, fields, reason=None):
    body = {"node_id": node_id, "version": version_of(store, node_id), "fields": fields, "idempotency_key": new_key()}
    if reason is not None:
        body["reason"] = reason
    return page.post("/api/ops/edit_node", json=body, headers={"Origin": ORIGIN})


def newest(history_body, node_id):
    rows = [e for e in history_body["events"] if e["node_id"] == node_id and e["op"] == "edit_node"]
    assert rows, f"no edit_node entry for {node_id}: {history_body['events'][:3]}"
    return rows[0]


def caller_of(who):
    return {"actor": who.kw["actor"], "via": who.kw["via"], "connection": who.kw["connection"]}


# ---------------------------------------------------------------- the person's edit in the app is seen by the AI, with who, when and why
def test_a_person_edit_in_the_app_is_read_by_the_ai_with_who_when_and_why(page, store):
    who = connect_who(store)
    good(page_edit(page, store, "g-a", {"title": NEW_TITLE}, reason=WHY))
    from intendora.mcp import history_tools, node_tools

    seen = node_tools.read_node(store, caller_of(who), "g-a")
    assert NEW_TITLE in str(seen), "the AI's next read of the node does not show the page's edit"
    assert NEW_TITLE in str(node_tools.read_grid(store, caller_of(who), "g-a"))
    entry = newest(history_tools.read_history(store, caller_of(who), node_id="g-a"), "g-a")
    assert (entry["actor"], entry["via"]) == ("person", "web")
    assert entry["at"].startswith("2026-12-07T10:00")
    assert entry["why"] == WHY


def test_an_edit_with_no_reason_is_accepted_and_its_entry_says_why_is_empty(page, store):
    """The allowed twin: the reason is optional. The key `why` is there and null (fails today only because the key is missing)."""
    good(page_edit(page, store, "g-a", {"title": "No reason given"}))
    entry = newest(mod("ops.history").read_history(store, node_id="g-a"), "g-a")
    assert "why" in entry and entry["why"] is None


def test_a_blank_reason_is_refused_and_nothing_is_written(page, store):
    before = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    bad(page_edit(page, store, "g-a", {"title": "Blank reason"}, reason="   "), 422, "a_reason_cannot_be_empty")
    assert store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"] == before
    good(page_edit(page, store, "g-a", {"title": "A real reason"}, reason="Because."))


# ---------------------------------------------------------------- the AI's edit is seen by the page, naming the AI connection
def test_an_ai_edit_is_seen_by_the_pages_api_with_the_connection_and_its_why(page, store):
    who = connect_who(store, "Claude Desktop")
    ai_edit(store, who, "g-a", {"title": NEW_TITLE}, reason=WHY)
    assert NEW_TITLE in page.get("/api/node/g-a").text, "the page's node API does not show the AI's edit"
    entry = newest(page.get("/api/history", params={"node_id": "g-a"}).json(), "g-a")
    assert entry["actor"] == who.kw["actor"] and entry["via"] == who.kw["via"]
    assert entry["via"].startswith("ai:") and entry["actor"].startswith("agent:")
    assert ["Claude", "Desktop"][0].lower() in entry["wording"].lower()
    assert entry["at"].startswith("2026-12-07T10:00")
    assert entry["why"] == WHY


def test_an_ai_edit_with_a_blank_reason_is_refused_whoever_makes_it(store):
    who = connect_who(store)
    with pytest.raises(Invalid) as caught:
        ai_edit(store, who, "g-a", {"title": "X"}, reason="  ")
    assert caught.value.rule == "a_reason_cannot_be_empty"
    ai_edit(store, who, "g-a", {"title": "Fine"}, reason="Said by the person in the chat.")


# ---------------------------------------------------------------- an agent's edit the same
def test_an_agents_edit_is_seen_by_the_page_and_the_ai_with_who_when_and_why(page, store):
    agent = page.post(
        "/api/ops/edit_node",
        json={
            "node_id": "g-a",
            "version": version_of(store, "g-a"),
            "fields": {"title": NEW_TITLE},
            "reason": WHY,
            "idempotency_key": new_key(),
        },
        headers={"Intendora-Agent": "helper"},
    )
    good(agent)
    assert NEW_TITLE in page.get("/api/node/g-a").text
    entry = newest(page.get("/api/history", params={"node_id": "g-a"}).json(), "g-a")
    assert entry["actor"].startswith("agent:") and "helper" in entry["actor"]
    assert entry["at"].startswith("2026-12-07T10:00") and entry["why"] == WHY
    who = connect_who(store)
    from intendora.mcp import history_tools

    same = newest(history_tools.read_history(store, caller_of(who), node_id="g-a"), "g-a")
    assert same == entry, "the AI and the page read different histories for the same change"


# ---------------------------------------------------------------- the same through the real connector (both doors in one app)
def test_through_the_connector_an_edit_made_in_the_app_shows_in_read_history_with_why(tmp_path, client):
    w = make_world(tmp_path)
    try:
        page = client(w.store, label="t", allowed_origins=[ORIGIN], clock=CLOCK_MON)
        good(page_edit(page, w.store, "g-a", {"title": NEW_TITLE}, reason=WHY))
        events = w.call("read_history", {"node_id": "g-a"})["events"]
        assert events[0]["why"] == WHY and events[0]["actor"] == "person"
        assert NEW_TITLE in str(w.call("read_node", {"node_id": "g-a"}))
    finally:
        close_world(w)
