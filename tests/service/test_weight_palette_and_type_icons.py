"""Two small server halves of the night plan of 30 Nov. Written by the lead.

D: the Weight Lifts palette (`weight`) is a third palette the person may choose; the header carries it, and the Settings screen offers it by name.
B: a node's icon is its own when the person chose one; otherwise the type's mark the page paints (a Quest's `list-numbers`, a Habit's `repeat`; 1 Dec, Alexandre: no exclamation marks,
the yellow and blue `!`), never `route`, which no icon set has.
"""

import pytest
from support_record_and_patch import CLOCK_MON, ORIGIN, day_body, good, nodes_of, open_loaded, post

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def test_weight_lifts_is_a_palette_the_person_may_choose(page):
    good(post(page, "set_settings", {"palette": "weight", "idempotency_key": "w-1"}))  # must-match
    assert page.get("/api/day").json()["header"]["palette"] == "weight"
    assert mod("ops.settings").PALETTES["weight"] == "Weight Lifts"


def test_a_palette_not_offered_is_still_refused(page):
    answer = post(page, "set_settings", {"palette": "neon", "idempotency_key": "w-2"})
    assert answer.status_code >= 400  # twin


def test_a_quest_and_a_habit_carry_the_type_mark_the_page_paints(store):
    nodes = nodes_of(day_body(store)).values()
    by_type = {}
    for n in nodes:
        by_type.setdefault(n["type"], []).append(n)
    assert all(n["icon"] != "route" for n in nodes), "a Quest names an icon no set has"
    for n in by_type.get("habit", []):
        own = store.query("MATCH (h:Node {id:$id}) RETURN h.icon AS i", {"id": n["node_id"]})[0]["i"]
        assert n["icon"] == (own or "repeat"), n  # must-match: the routine icon
    for n in by_type.get("quest", []):
        own = store.query("MATCH (h:Node {id:$id}) RETURN h.icon AS i", {"id": n["node_id"]})[0]["i"]
        assert n["icon"] == (own or "list-numbers"), n  # a series of steps, in order
    assert by_type.get("habit") and by_type.get("quest"), "the loaded grid has no Habit: the check could not fail"
