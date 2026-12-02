"""Step 10f: the day's header carries the palette, so the page paints it at load with no second read (Story 9.6; 6a3's rule: no request at load beyond the day read). Written by the tester; the builder never edits tests/.

Name (derived): `header.palette`, always present, the Settings `palette` value (`ember`, the default, or `sunrise`); a stored value that is not one of the two offered reads as `ember`, as `settings_screen` shows it.
Both pinned header key sets (`support_header.HEADER_KEYS`, `test_read_day.HEADER_KEYS`) are widened by exactly this key. The palette is the person's choice (`the_palette_is_the_persons`): the header only carries it.
"""

import pytest
from support_record_and_patch import CLOCK_MON, ORIGIN, good, open_loaded, post


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def header(page, **headers):
    answer = page.get("/api/day", headers=headers)
    assert answer.status_code == 200, answer.text
    return answer.json()["header"]


def test_the_header_names_ember_by_default_and_the_chosen_palette_after_the_person_changes_it(page):
    assert header(page).get("palette") == "ember"  # the default, with nothing stored
    good(post(page, "set_settings", {"palette": "sunrise", "idempotency_key": "p-1"}))
    assert header(page).get("palette") == "sunrise"
    good(post(page, "set_settings", {"palette": "ember", "idempotency_key": "p-2"}))  # the twin: back to the first
    assert header(page).get("palette") == "ember"


def test_a_stored_value_that_is_not_one_of_the_two_reads_as_ember(page, store):
    store.query("MATCH (s:Settings {key: 'settings'}) SET s.palette = 'chartreuse' RETURN s.key AS k")
    assert header(page).get("palette") == "ember"
    store.query("MATCH (s:Settings {key: 'settings'}) SET s.palette = 'sunrise' RETURN s.key AS k")
    assert header(page).get("palette") == "sunrise"


def test_an_agent_reads_the_palette_in_the_header_too_and_cannot_change_it(page, store):  # noqa: ARG001
    from support_readiness_and_acknowledge import AGENT

    good(post(page, "set_settings", {"palette": "sunrise", "idempotency_key": "p-3"}))
    assert header(page, **AGENT).get("palette") == "sunrise"  # a look, not a purpose: the page door's filter leaves it
    refused = page.post("/api/ops/set_settings", json={"palette": "ember", "idempotency_key": "p-4"}, headers=AGENT)
    assert refused.status_code in (403, 409) and refused.json()["error"]["rule"] == "the_palette_is_the_persons"
    assert header(page).get("palette") == "sunrise"  # nothing changed
