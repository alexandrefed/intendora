"""Slice 15b1: one Done finishes the reviews due today, and the weekly review lists passed dates, passed Steps and unopened Milestones once
(Story 10.2; architecture 8.2 row `finish_review`, AD-21, header `review_due_today`). Written by the tester; the builder never edits tests/.

Spec wording tested:
    8.2 `finish_review`: "the review Habits due today" -> "one `done` on each, in one transaction"; refused when "none due today"; surface W (the app) only.
    Story 10.2: "`finish_review` records one `done` on the weekly review Habit"; "`note_shown(review_listing)` sets `date_review_listed_for` on each node listed";
    "an item listed in this week's review ... is not listed again unless its date changed"; an agent "never answers the review's questions".
    9.3 `review_due_today`: "the role Habits scheduled today and not yet done, monthly revision first, then weekly review; both together run as one sequence".

Names the builder implements (derived from 8.2; the tests use only these):
    POST /api/ops/finish_review   body `{idempotency_key}` and nothing else; the person in the app (Origin header). The write result of 8.1 (support_record_and_patch.good): `events` holds one
                                  `done` per review Habit that was due, monthly revision first, all in one transaction (consecutive `seq`, one `at`), the patch's header
                                  no longer lists them. Refused when none is due (rule id not given in the spec: the tests pin status 409 or 422 and an empty write).
    An agent (`Intendora-Agent` header) is refused: derived from 8.2 (surface W only) and Story 10.2 (an agent never answers the review).
    The connector gets no `finish_review` tool (8.2: no M column; section 11's tool table has none).

The grid is `shown_grid()` of support_note_shown: `header_grid()` (the weekly review Habit `h-weekly` on Mondays, the monthly revision `h-monthly` on the first Monday, Habits `h-o1` and
`h-o2` daily) plus two passed Milestones and a passed research Step. Monday 2026-12-07 is the first Monday (both reviews due); 2026-12-14 the second (the weekly only); the
Tuesday has none. Each must-refuse sits beside its allowed twin. "derived" marks the tester's own reading.
"""

from datetime import date

import pytest
from support_connector_serve import connect, live_app, make_store, run_client
from support_header import CLOCK_MON_14, header_of_door, ids_of
from support_note_shown import day_text, note, open_shown, props, refused_somehow
from support_readiness_and_acknowledge import AGENT, reverse_by_person
from support_record_and_patch import CLOCK_MON, CLOCK_TUE, ORIGIN, counts, good, new_key, stored

LISTED = ["m-late", "m-late2", "s-research"]


@pytest.fixture
def store(tmp_path):
    s = open_shown(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


@pytest.fixture
def mon14(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON_14)


@pytest.fixture
def tue(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_TUE)


def finish(c, key=None, headers=None, origin=ORIGIN):
    sent = {} if origin is None else {"Origin": origin}
    sent.update(headers or {})
    return c.post("/api/ops/finish_review", json={"idempotency_key": key or new_key()}, headers=sent)


def done_events(store):
    return store.query(
        "MATCH (e:Event {kind:'done'})-[:ON]->(n:Node) RETURN e.id AS id, e.seq AS seq, n.id AS node ORDER BY e.seq"
    )


# ---------------------------------------------------------------- refusals first, each beside its twin
def test_finishing_when_no_review_is_due_is_refused_beside_the_day_when_one_is(tue, mon, store):
    before = counts(store)
    refused_somehow(finish(tue))  # Tuesday: neither review is scheduled
    assert counts(store) == before and done_events(store) == []
    good(finish(mon))  # twin: Monday


def test_finishing_again_once_both_are_done_is_refused_and_writes_nothing(mon, store):
    good(finish(mon))
    before = counts(store)
    refused_somehow(finish(mon))  # a new key: nothing is due any more
    assert counts(store) == before and len(done_events(store)) == 2


def test_an_agent_cannot_finish_the_review_but_the_person_can(mon, store):
    """derived (8.2 surface W only; Story 10.2: an agent never answers the review's questions)."""
    before = counts(store)
    refused_somehow(finish(mon, headers=AGENT, origin=None), statuses=(409,))
    assert counts(store) == before and done_events(store) == []
    assert header_of_door(mon)["review_due_today"], "the refusal must leave both reviews due"
    good(finish(mon))


def test_an_extra_field_is_refused_as_for_every_other_operation(mon, store):
    """derived (the shared body check): a caller names no actor and no Habit; the service decides which Habits are due."""
    before = counts(store)
    r = mon.post(
        "/api/ops/finish_review",
        json={"idempotency_key": new_key(), "node_id": "h-o1"},
        headers={"Origin": ORIGIN},
    )
    refused_somehow(r, statuses=(422,))
    assert counts(store) == before and done_events(store) == []
    good(finish(mon))


def test_the_connector_has_no_finish_review_tool(tmp_path):
    """guard, green today and to stay green: 8.2 gives `finish_review` the app only (no M column), so no AI can finish a review."""
    store = make_store(tmp_path / "c")
    token, _ = connect(store)
    live = live_app(store)
    try:
        names = [t.name for t in run_client(live, token, lambda c: c.list_tools())]
    finally:
        live.stop()
        store.close()
    assert "read_day" in names and "finish_review" not in names, names


# ---------------------------------------------------------------- one Done finishes what is due
def test_on_the_first_monday_one_done_finishes_the_monthly_revision_and_the_weekly_review(mon, store):
    assert ids_of(header_of_door(mon)["review_due_today"]) == ["h-monthly", "h-weekly"]
    before = counts(store)
    body = good(finish(mon))
    assert counts(store) == (before[0] + 2, before[1] + 2), "two Dones, two sequence numbers, nothing else"
    assert [e["kind"] for e in body["events"]] == ["done", "done"]
    first, second = (stored(store, e["id"]) for e in body["events"])
    assert [first["node_id"], second["node_id"]] == ["h-monthly", "h-weekly"]  # the monthly revision first (9.3)
    for e in (first, second):
        assert (e["kind"], e["actor"], e["via"]) == ("done", "person", "web")
    assert second["seq"] == first["seq"] + 1 and first["at"] == second["at"], (
        "one transaction: one moment, consecutive numbers"
    )
    assert body["patch"]["header"]["review_due_today"] == [] and header_of_door(mon)["review_due_today"] == []


def test_on_a_second_monday_one_done_finishes_the_weekly_review_alone(mon14, store):
    assert ids_of(header_of_door(mon14)["review_due_today"]) == ["h-weekly"]
    body = good(finish(mon14))
    assert [stored(store, e["id"])["node_id"] for e in body["events"]] == ["h-weekly"]
    assert [d["node"] for d in done_events(store)] == ["h-weekly"], (
        "the monthly revision is not due, so it gets no Done"
    )


def test_finishing_the_review_touches_no_other_square_and_marks_no_listing(mon, store):
    good(finish(mon))
    assert {d["node"] for d in done_events(store)} == {"h-monthly", "h-weekly"}  # not h-o1, not h-w1
    for node_id in LISTED + ["g-a"]:
        assert props(store, node_id).get("date_review_listed_for") is None, node_id
        assert props(store, node_id).get("date_question_for") is None, node_id


def test_a_retry_with_the_same_key_writes_nothing_more(mon, store):
    key = new_key()
    good(finish(mon, key=key))
    before = counts(store)
    again = finish(mon, key=key)
    assert again.status_code == 200, again.text
    assert counts(store) == before and len(done_events(store)) == 2


def test_each_review_done_can_be_undone_and_the_review_is_due_again(mon, store):
    body = good(finish(mon))
    weekly = next(e["id"] for e in body["events"] if stored(store, e["id"])["node_id"] == "h-weekly")
    good(reverse_by_person(mon, weekly))
    assert ids_of(header_of_door(mon)["review_due_today"]) == ["h-weekly"]
    good(finish(mon))  # the twin: it finishes what is due again, the monthly revision stays done
    assert [d["node"] for d in done_events(store)].count("h-monthly") == 1
    assert [d["node"] for d in done_events(store)].count("h-weekly") == 2


# ---------------------------------------------------------------- the sitting: list once, then Done
def test_a_review_sitting_lists_the_passed_items_once_then_finishes(mon14, store):
    """Story 10.2: the page lists the passed dates, the passed Step and the Milestones, notes them with `note_shown(review_listing)`, and `Done` calls `finish_review`."""
    good(finish(mon14))  # the sitting's last tap
    good(note(mon14, "review_listing", LISTED))
    assert day_text(props(store, "m-late")["date_review_listed_for"]) == "2026-12-01"
    assert day_text(props(store, "s-research")["date_review_listed_for"]) == "2026-12-03"
    before = counts(store)
    assert good(note(mon14, "review_listing", LISTED))["events"] == []  # listed once: nothing more is written
    assert counts(store) == before
    # its date changed
    store.query("MATCH (n:Node {id:'m-late'}) SET n.target_date = $d RETURN n.id AS id", {"d": date(2026, 12, 10)})
    again = good(note(mon14, "review_listing", LISTED))
    assert len(again["events"]) == 1 and counts(store) == (
        before[0] + 1,
        before[1] + 1,
    )  # listed again, and only because the date moved
    assert day_text(props(store, "m-late")["date_review_listed_for"]) == "2026-12-10"
    assert day_text(props(store, "m-late2")["date_review_listed_for"]) == "2026-12-02"
