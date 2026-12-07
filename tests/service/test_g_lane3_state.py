"""Lane 3: `GET /api/setup/state`, `setup_needs.read` and the Home card's setup line read the same stored nodes."""

import pytest
from support_record_and_patch import CLOCK_MON, ORIGIN

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    mod("schema").ensure(s)  # the guide is in the store
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def path_chosen(store, path="kept_as_it_is"):
    store.query(
        "MERGE (s:Settings {key: 'settings'}) SET s.path = $p, s.path_kept_on = '2026-11-28' RETURN s.key AS key",
        {"p": path},
    )


def draft(store, label, props, parent=None, **link):
    store.query(f"CREATE (n:{label}) SET n = $props", {"props": {"status": "draft", **props}})
    if parent:
        store.query(
            "MATCH (a {id: $a}), (b {id: $b}) CREATE (a)-[r:SUPPORTS]->(b) SET r = $link",
            {"a": props["id"], "b": parent, "link": {"status": "draft", "reason": "", **link}},
        )


def test_a_store_with_nothing_asks_for_the_centre_goal(page):
    state = page.get("/api/setup/state").json()
    assert state["next"]["save"] == {"type": "Goal", "fields": {"role": "centre"}}
    assert state["finished"] is False


def test_drafts_are_read_with_their_links_and_the_home_line_is_the_same_next(page, store):
    path_chosen(store)
    draft(
        store,
        "Goal",
        {
            "id": "bar",
            "title": "Pass the bar",
            "role": "centre",
            "told_as": "I want to pass",
            "target_date": "2027-07-31",
        },
    )
    draft(
        store,
        "Goal",
        {"id": "study", "title": "Study", "role": "pillar", "lasting": True},
        "bar",
        reason="it builds knowledge",
    )
    state = page.get("/api/setup/state").json()
    assert state["next"]["save"] == {"id": "bar", "field": "test_of_done"}
    assert {n["id"]: n["needs"] for n in state["nodes"]}["study"] == []
    header = page.get("/api/day").json()["header"]
    assert header["setup"]["next"] == state["next"]


def test_a_draft_changes_nothing_in_the_day(page, store):
    before = page.get("/api/day").json()
    draft(
        store,
        "Goal",
        {"id": "bar", "title": "Pass the bar", "role": "centre", "told_as": "I want to pass"},
    )
    draft(store, "Habit", {"id": "read", "title": "Read", "minimum": "a page", "schedule_kind": "daily"}, "bar")
    after = page.get("/api/day").json()
    assert after["nodes"] == before["nodes"] and after["cells"] == before["cells"]


def test_the_start_sentence_tells_the_ai_not_to_stop_while_something_is_left(page, store):
    path_chosen(store)
    draft(
        store,
        "Goal",
        {"id": "bar", "title": "Pass the bar", "role": "centre", "told_as": "I want to pass"},
    )
    start = page.get("/api/setup/state").json()["start"]
    assert "Not finished yet. Still to do: " in start
    assert "Ask the next question now; do not end or pause the setup unless the person asks to stop." in start


def test_not_yet_known_answers_the_first_days_optional_question(page, store):
    draft(
        store,
        "Goal",
        {"id": "bar", "title": "Pass", "role": "centre", "told_as": "I want to pass"},
    )
    store.query("MERGE (s:Settings {key:'settings'}) SET s.setup_complete_on = '2026-12-01' RETURN s.key AS key")
    ops = mod("ops.setup_save")
    caller = {"actor": "person", "via": "web"}
    ops.save(store, {"id": "settings", "field": "grid_time_and_place", "value": "Not yet known"}, **caller)
    held = store.query("MATCH (s:Settings {key:'settings'}) RETURN s.not_yet_known AS n, s.grid_time_and_place AS g")[0]
    assert held["n"] == ["grid_time_and_place"] and held["g"] is None
    ops.save(store, {"id": "settings", "field": "grid_time_and_place", "value": "Morning, at the desk"}, **caller)
    held = store.query("MATCH (s:Settings {key:'settings'}) RETURN s.not_yet_known AS n, s.grid_time_and_place AS g")[0]
    assert held["n"] == [] and held["g"] == "Morning, at the desk"


def test_read_setup_lists_every_note_not_let_go_and_carries_the_one_line_about_notes(page, store):
    store.query("CREATE (n:Note {id: 'n1', title: 'my daughter calls it a hobby'}) RETURN n.id AS id")
    store.query("CREATE (n:Note {id: 'n2', title: 'let go', let_go_at: '2026-12-05'}) RETURN n.id AS id")
    out = page.get("/api/setup/state").json()
    assert out["notes"] == [{"id": "n1", "words": "my daughter calls it a hobby"}]
    assert "Words that answer no question are saved as a note" in out["notes_line"]
