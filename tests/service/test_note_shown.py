"""Step 15n: what the app shows once is recorded on the server, so no device asks again. Written by the tester; the builder never edits tests/.

Acceptance check of the node: `note_shown(morning_strip)` sets `morning_strip_shown_day` with one hidden changed event; a second call writes
nothing; an unknown `what` is refused. Architecture AD-21 and 8.2 row `note_shown`; Story 10.1 (the server side; the strip itself is step 15a).

The names (operation, `what`, `targets`) are in the docstring of support_note_shown.py. Each refusal sits beside the allowed twin, and every refusal
and every no-op checks the event count and `Meta.seq` before and after. "derived" marks the tester's own reading.
"""

import pytest
from support_header import header_of_door, set_setting
from support_note_shown import (
    day_text,
    note,
    open_shown,
    props,
    refused_somehow,
    settings,
    stored_event,
)
from support_record_and_patch import CLOCK_MON, CLOCK_TUE, ORIGIN, TZ, FixedClock, counts, good, new_key

AGENT = {"Intendora-Agent": "helper"}


@pytest.fixture
def store(tmp_path):
    s = open_shown(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


# ------------------------------------------------------------------ refusals first, each beside its twin
def test_an_unknown_what_is_refused_beside_the_six_known_ones(mon, store):
    before = counts(store)
    refused_somehow(note(mon, "the_whole_page"), statuses=(422,))
    refused_somehow(note(mon, ""), statuses=(422,))
    assert counts(store) == before
    good(note(mon, "morning_strip"))


def test_a_node_what_without_its_target_or_with_the_wrong_one_is_refused(mon, store):
    """derived: date_question and research_question and review_listing name nodes that carry a date; a Habit carries none."""
    before = counts(store)
    refused_somehow(note(mon, "date_question"))  # no targets
    r = note(mon, "date_question", ["no-such-node"])
    assert r.status_code in (404, 409, 422) and r.json()["error"]["rule"] != "no_such_operation", r.text
    refused_somehow(note(mon, "date_question", ["h-o1"]))  # a Habit has no date to ask about
    refused_somehow(note(mon, "research_question", ["m-late"]))  # a Milestone is not a research Step
    assert counts(store) == before
    good(note(mon, "date_question", ["m-late"]))
    good(note(mon, "research_question", ["s-research"]))


def test_an_agent_cannot_note_that_something_was_shown_but_the_person_can(client, store):
    """derived (8.2: surfaces W only): the page calls it for the person; an agent must not silence what the person is to see."""
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)
    before = counts(store)
    r = c.post("/api/ops/note_shown", json={"what": "morning_strip", "idempotency_key": new_key()}, headers=AGENT)
    refused_somehow(r, statuses=(409,))
    assert counts(store) == before and settings(store).get("morning_strip_shown_day") is None
    good(note(c, "morning_strip"))


# ------------------------------------------------------------------ the morning strip
def test_the_morning_strip_is_recorded_once_with_one_hidden_changed_event(mon, store):
    assert settings(store).get("morning_strip_shown_day") is None and header_of_door(mon)["morning_strip"] is not None
    before = counts(store)
    body = good(note(mon, "morning_strip"))
    assert counts(store) == (before[0] + 1, before[1] + 1)
    assert day_text(settings(store)["morning_strip_shown_day"]) == "2026-12-07"
    (listed,) = body["events"]
    event = stored_event(store, listed["id"])
    assert (event["kind"], event["op"], event["actor"], event["via"]) == ("changed", "note_shown", "person", "web")
    assert "2026-12-07" in event["after_json"]
    assert body["patch"]["header"] == {"morning_strip": None}, (
        "the strip leaves the header: the other devices stop being offered it"
    )
    assert header_of_door(mon)["morning_strip"] is None


def test_a_second_call_the_same_day_writes_nothing_and_a_new_day_offers_the_strip_again(client, store, mon):
    good(note(mon, "morning_strip"))
    before = counts(store)
    again = good(note(mon, "morning_strip"))
    assert again["events"] == [] and counts(store) == before
    assert (
        header_of_door(client(store, allowed_origins=[ORIGIN], clock=CLOCK_TUE))["morning_strip"] is not None
    )  # the twin: tomorrow is a new day


def test_the_same_key_replays_the_first_answer(mon, store):
    key = new_key()
    first = good(note(mon, "morning_strip", key=key))
    before = counts(store)
    again = good(note(mon, "morning_strip", key=key))
    assert again["result"]["replayed"] is True and again["events"] == [first["events"][0]]
    assert counts(store) == before


def test_today_is_the_persons_day_not_the_calendar_date(client, store):
    """02:00 on Monday 7 December is still Sunday 6 December for a day that starts at 04:00 (AD-6)."""
    early = FixedClock(2026, 12, 7, 2, 0, tzinfo=TZ)
    good(note(client(store, label="Test chart", allowed_origins=[ORIGIN], clock=early), "morning_strip"))
    assert day_text(settings(store)["morning_strip_shown_day"]) == "2026-12-06"


# ------------------------------------------------------------------ the other five
def test_the_low_capacity_suggestion_is_recorded_and_stops_being_offered(mon, store):
    assert header_of_door(mon)["low_capacity_suggested"] is True
    body = good(note(mon, "low_capacity_suggestion"))
    assert day_text(settings(store)["low_capacity_suggestion_shown_day"]) == "2026-12-07"
    assert header_of_door(mon)["low_capacity_suggested"] is False
    assert set(body["patch"]["header"]) == {"low_capacity_suggested"}
    before = counts(store)
    assert good(note(mon, "low_capacity_suggestion"))["events"] == [] and counts(store) == before


def test_a_date_question_is_recorded_on_the_node_with_the_date_it_was_asked_for(mon, store):
    before = counts(store)
    body = good(note(mon, "date_question", ["m-late"]))
    assert day_text(props(store, "m-late")["date_question_for"]) == "2026-12-01"
    assert counts(store) == (before[0] + 1, before[1] + 1) and [e["kind"] for e in body["events"]] == ["changed"]
    assert stored_event(store, body["events"][0]["id"])["op"] == "note_shown"
    again = good(note(mon, "date_question", ["m-late"]))
    assert again["events"] == [] and counts(store) == (before[0] + 1, before[1] + 1)
    assert props(store, "m-late2").get("date_question_for") is None, "only the named node is marked"


def test_a_research_question_is_recorded_on_the_step_with_its_due_date(mon, store):
    good(note(mon, "research_question", ["s-research"]))
    assert day_text(props(store, "s-research")["date_question_for"]) == "2026-12-03"
    before = counts(store)
    assert good(note(mon, "research_question", ["s-research"]))["events"] == [] and counts(store) == before


def test_a_review_listing_marks_each_listed_node_in_one_event(mon, store):
    before = counts(store)
    body = good(note(mon, "review_listing", ["m-late", "m-late2", "s-research"]))
    assert counts(store) == (before[0] + 1, before[1] + 1), "one call is one transaction with one event"
    assert len(body["events"]) == 1
    assert day_text(props(store, "m-late")["date_review_listed_for"]) == "2026-12-01"
    assert day_text(props(store, "m-late2")["date_review_listed_for"]) == "2026-12-02"
    assert day_text(props(store, "s-research")["date_review_listed_for"]) == "2026-12-03"
    assert props(store, "g-a").get("date_review_listed_for") is None
    # listing one more later marks only the new one
    good(note(mon, "review_listing", ["m-late", "m-late2", "s-research"]))
    assert counts(store) == (before[0] + 1, before[1] + 1)


def test_a_revisit_question_leaves_the_list_once_and_a_question_not_in_it_writes_nothing(mon, store):
    set_setting(store, "revisit_at_first_monthly", ["6.3", "6.4"])
    before = counts(store)
    body = good(note(mon, "revisit_question", ["6.3"]))
    assert settings(store)["revisit_at_first_monthly"] == ["6.4"]
    assert counts(store) == (before[0] + 1, before[1] + 1) and len(body["events"]) == 1
    assert good(note(mon, "revisit_question", ["6.3"]))["events"] == [] and counts(store) == (
        before[0] + 1,
        before[1] + 1,
    )
    assert settings(store)["revisit_at_first_monthly"] == ["6.4"]
