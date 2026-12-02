"""Walk-15 findings 1 and 2, the server side: the day says WHICH review is due, and each question left to revisit carries its words filled and the part and scope it belongs to.
Written by the tester; the builder never edits tests/. (Evidence: the walk of 29 Nov.)

Finding 1. `finish_review` records one `done` on each review Habit that is due today and refuses with `no_review_is_due_today` when none is. The page offers the monthly revision, and its Done, only when
that same rule says a monthly review is due. The header's `review_due_today` already lists the due review Habits, but an entry is only `{node_id, title}`: nothing says which review it is, so the page
cannot tell the monthly revision from the weekly review without guessing from the title. Name (derived): each entry also carries `role`, the Habit's own role, `monthly_revision` or `weekly_review`.
Pinned: the roles on the first Monday (both), on a second Monday (the weekly only), on a Tuesday (neither); that "a monthly review is due" in the header and "the monthly revision's Habit gets a done from
`finish_review`" are the same fact on each of those days; that after the Done neither is listed.

Finding 2. The header's `revisit` items hold `{question, text, session}`. The text is the script's own, unfilled (`By [date], ...`). Derived: the text is the question's words filled for the goal it is about
(no `[placeholder]` left: `[centre goal]` is the centre Goal's title, `[target date]` its date), and the item names the scope with the part: `{question, text, session, scope}` (`scope` is the part's own,
`centre` for every question the Keep leaves to revisit today). A text with no placeholder is the script's words, unchanged. The fill itself is `setup_read.fill_placeholders` (on `fix/paste-prompt`, not yet
on main: the builder brings it in); these tests do not import it, they read what the header serves.
Each must-refuse is beside its allowed twin.
"""

import re

import pytest
from support_backup_restore_export import demo_store
from support_header import CLOCK_MON_14, header_of_door
from support_note_shown import open_shown
from support_record_and_patch import CLOCK_MON, CLOCK_TUE, ORIGIN, good, new_key
from support_setup_position import OWNER, QUESTION

ROLES = {"h-monthly": "monthly_revision", "h-weekly": "weekly_review"}


@pytest.fixture
def store(tmp_path):
    s = open_shown(tmp_path / "s")
    yield s
    s.close()


def due(c):
    return header_of_door(c)["review_due_today"]


def roles_of(c):
    """`{node_id: role}` of the entries, a missing role read as None so a missing field is a red of its own."""
    return {e["node_id"]: e.get("role") for e in due(c)}


def finish(c):
    return c.post("/api/ops/finish_review", json={"idempotency_key": new_key()}, headers={"Origin": ORIGIN})


def done_on(store):
    return {r["node"] for r in store.query("MATCH (e:Event {kind:'done'})-[:ON]->(n:Node) RETURN n.id AS node")}


@pytest.fixture
def tue(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_TUE)


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


@pytest.fixture
def mon14(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON_14)


# ---------------------------------------------------------------- finding 1: which review is due
def test_a_day_with_no_review_lists_none_and_the_first_monday_says_which_is_which(tue, mon):
    assert due(tue) == []  # must-refuse: nothing to say a review is due on a Tuesday
    assert roles_of(mon) == ROLES, roles_of(mon)  # twin: both are due, each named by its own role


def test_a_second_monday_names_the_weekly_review_alone_and_no_monthly_revision(mon14, mon):
    assert roles_of(mon14) == {"h-weekly": "weekly_review"}, roles_of(
        mon14
    )  # no monthly entry, and the weekly one is named
    assert "monthly_revision" in roles_of(mon).values()  # twin: the first Monday does list it


def test_the_header_and_finish_review_agree_on_whether_the_monthly_revision_is_due(mon14, mon, store):  # noqa: ARG001
    # the second Monday: the header names no monthly review, and the finish records none
    named = roles_of(mon14)
    assert "monthly_revision" not in named.values() and "weekly_review" in named.values(), named
    good(finish(mon14))
    assert done_on(store) == {"h-weekly"}, done_on(store)  # the finish recorded no monthly revision either


# the first Monday on a store of its own, so the weekly done above does not stand in for it
def test_the_first_monday_header_names_the_monthly_revision_and_the_finish_records_it(tmp_path, client):
    s = open_shown(tmp_path / "fresh")
    try:
        c = client(s, allowed_origins=[ORIGIN], clock=CLOCK_MON)
        assert "monthly_revision" in roles_of(c).values(), roles_of(c)
        good(finish(c))
        assert done_on(s) >= {"h-monthly", "h-weekly"}
        assert due(c) == []  # once done, neither is listed
    finally:
        s.close()


def test_once_the_reviews_are_done_a_second_finish_is_refused_and_the_header_names_none(mon):
    good(finish(mon))
    again = finish(mon)
    assert again.status_code in (409, 422) and again.json()["error"]["rule"] == "no_review_is_due_today", again.text
    assert due(mon) == []
    assert not [e for e in due(mon) if e.get("role") == "monthly_revision"]


# ---------------------------------------------------------------- finding 2: the revisit items
LEFT_SPOKEN = [
    "1.2",
    "2.7b",
    "3.6",
    "4.3",
]  # By when? / the price / a story with [target date] / How does this help [centre goal]?
CENTRE_TITLE = "A kitchen I cook in every day"  # the demo grid's centre Goal
TARGET_DATE = "2027-03-31"  # its date, as the store keeps it
LONG_DATE = "31 March 2027"  # as the setup screens say a date


@pytest.fixture
def demo(tmp_path):
    s = demo_store(tmp_path)
    s.query(
        "MATCH (s:Settings {key: 'settings'}) SET s.revisit_at_first_monthly = $l RETURN s.key AS k",
        {"l": LEFT_SPOKEN},
    )
    yield s
    s.close()


@pytest.fixture
def demo_page(client, demo):
    return client(demo, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def items(c):
    got = c.get("/api/day")
    assert got.status_code == 200, got.text
    return {r["question"]: r for r in got.json()["header"]["revisit"]}


def test_the_script_has_the_placeholders_the_filled_text_is_pinned_against():
    assert (
        "[target date]" in QUESTION["3.6"]["text"] and "[centre goal]" in QUESTION["4.3"]["text"]
    )  # guard: passes today


def test_a_text_with_no_placeholder_is_the_scripts_own_words_beside_the_ones_filled(demo_page):
    got = items(demo_page)
    assert list(got) == LEFT_SPOKEN, list(got)
    for qid in ("1.2", "2.7b"):  # must-allow: nothing to fill, so the words are the script's, unchanged
        assert got[qid]["text"] == QUESTION[qid]["text"], qid
    for qid in ("3.6", "4.3"):  # must-refuse: a `[placeholder]` shown to the person
        assert not re.search(r"\[[a-z ]+\]", got[qid]["text"]), got[qid]["text"]


def test_a_question_about_the_goal_names_the_goal_and_one_about_the_date_says_the_date(demo_page):
    got = items(demo_page)
    assert CENTRE_TITLE in got["4.3"]["text"] and got["4.3"]["text"].startswith("How does this help"), got["4.3"]
    assert TARGET_DATE in got["3.6"]["text"] or LONG_DATE in got["3.6"]["text"], got["3.6"]
    assert got["3.6"]["text"].startswith("Imagine it is "), got["3.6"]


def test_each_item_carries_its_part_and_the_scope_of_that_part(demo_page):
    got = items(demo_page)
    for qid, r in got.items():
        assert r["session"] == OWNER[qid], (qid, r)  # the part: already served, stays
        assert r.get("scope") == "centre", (
            qid,
            r,
        )  # the scope: the part's own (every question left to revisit today is the centre's)


def test_the_items_keep_their_order_and_the_note_still_empties_the_list(demo_page, demo):
    before = list(items(demo_page))
    assert before == LEFT_SPOKEN
    from support_record_and_patch import NOW_MON

    from conftest import mod

    out = mod("ops.shown").note_shown(
        demo,
        {"what": "revisit_question", "targets": ["1.2"], "idempotency_key": "n-1"},
        actor="person",
        via="web",
        now=NOW_MON,
    )
    assert out["ok"], out
    assert list(items(demo_page)) == ["2.7b", "3.6", "4.3"]  # guard: passes today
