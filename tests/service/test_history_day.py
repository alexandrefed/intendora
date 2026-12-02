"""Step 10e2, the server half: History for a day, and what each row tells the page (Story 9.5; architecture 8.2 `read_history`, 8.4 "What each reversal does"). Written by the tester; the builder never edits tests/.

What the page needs and the server does not give today (the server half of 10e2 is the orchestrator's):
    * `GET /api/history?day=YYYY-MM-DD` (today the route takes only `node_id` and `page`; `ops.history.read_history` already takes `day`): the events of that person's day, newest first, `note_shown` bookkeeping left out unless
      `include_note_shown=true` is given; `node_id` and `day` together narrow both; a day that is not a date is refused with the operation's own words (422);
    * on each event of the answer two fields (derived names): `reversed_by`, the id of the event that reversed it or null, and `cannot_reverse`, the server's own sentence for why `reverse_event` would refuse it now, or null when it
      can be reversed: `This was already undone.` for an event already reversed, `Record it again instead.` for an `undone` event, `This was changed again since. Reverse the later change first.` for a `changed` event whose
      property changed again since. They are the words `reverse_event` itself gives (ops/record.py, ops/history.py), computed by the same rules, so the page offers Reverse only where the server would accept it.
The data are made with the real operations on the demo grid (Europe/Lisbon).
"""

import pytest
from support_backup_restore_export import demo_store
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, good, new_key, post

from conftest import mod

DAY = "2026-12-07"
AGAIN = "This was changed again since. Reverse the later change first."


@pytest.fixture
def store(tmp_path):
    s = demo_store(tmp_path)
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def at(day, hour, minute=0):
    from datetime import datetime

    return datetime(2026, 12, day, hour, minute, tzinfo=NOW_MON.tzinfo)


def done(store, node, when, key, actor="person", via="web"):
    out = mod("ops.record").record_event(
        store, {"kind": "done", "node_id": node, "idempotency_key": key}, actor=actor, via=via, now=when
    )
    return out["result"]["event_id"]


def history(page, **params):
    r = page.get("/api/history", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def edit_title(store, node, title, when, key):
    version = next(n["seq"] for n in mod("ops.day").read_day(store, now=when)["nodes"] if n["node_id"] == node)
    out = mod("ops.nodes").edit_node(
        store,
        {"node_id": node, "version": version, "fields": {"title": title}, "idempotency_key": key},
        actor="person",
        via="web",
        now=when,
    )
    return out["events"][0]["id"] if "events" in out else out["result"]["event_id"]


# ---------------------------------------------------------------- the day
def test_a_day_lists_its_events_newest_first_with_their_sentences_and_nothing_of_another_day_or_the_bookkeeping(
    page, store
):
    first = done(store, "s-clean-out", at(7, 9, 5), "h-1")
    second = done(store, "h-cook-supper", at(7, 9, 40), "h-2", via="ai:c-test")
    other = done(store, "h-cook-supper", at(6, 18), "h-3")
    mod("ops.shown").note_shown(
        store, {"what": "morning_strip", "idempotency_key": "h-note"}, actor="person", via="web", now=at(7, 9, 50)
    )
    rows = history(page, day=DAY)["events"]
    ids = [r["id"] for r in rows]
    assert first in ids and second in ids and other not in ids
    assert ids.index(second) < ids.index(first), "newest first"
    assert all(r["wording"] and r["day"] == DAY for r in rows) and not [r for r in rows if r["op"] == "note_shown"]
    assert [r["id"] for r in rows] == [r["id"] for r in sorted(rows, key=lambda r: r["seq"], reverse=True)]
    noted = history(page, day=DAY, include_note_shown="true")["events"]
    assert [r for r in noted if r["op"] == "note_shown"], "asked for, the bookkeeping is listed"


def test_a_day_and_a_node_narrow_each_other_and_a_bad_day_is_refused_in_the_servers_words(page, store):
    done(store, "s-clean-out", at(7, 9, 5), "h-4")
    done(store, "h-cook-supper", at(7, 9, 6), "h-5")
    only = history(page, day=DAY, node_id="s-clean-out")["events"]
    assert only and {r["node_id"] for r in only} == {"s-clean-out"}
    bad = page.get("/api/history", params={"day": "yesterday"})
    assert bad.status_code == 422 and bad.json()["error"]["rule"] != "no_such_route", bad.text
    assert page.get("/api/history", params={"day": DAY}).status_code == 200  # the twin


# ---------------------------------------------------------------- what each row says it can do
def test_an_ordinary_event_can_be_reversed_and_once_reversed_its_row_says_by_which_event_and_why_not_again(page, store):
    event = done(store, "h-cook-supper", at(7, 9, 6), "h-6")
    row = next(r for r in history(page, day=DAY)["events"] if r["id"] == event)
    assert row["reversed_by"] is None and row["cannot_reverse"] is None, row
    out = good(post(page, "reverse_event", {"event_id": event, "idempotency_key": new_key()}))
    rows = {r["id"]: r for r in history(page, day=DAY)["events"]}
    assert (
        rows[event]["reversed_by"] == out["events"][0]["id"]
        and rows[event]["cannot_reverse"] == "This was already undone."
    )
    assert rows[out["events"][0]["id"]]["cannot_reverse"] == "Record it again instead.", "an undo is not undone"


def test_a_change_that_changed_again_says_to_reverse_the_later_one_first_and_the_later_one_can_be_reversed(page, store):
    first = edit_title(store, "m-cook-three", "Three suppers, one week", at(7, 9, 7), "h-e1")
    second = edit_title(store, "m-cook-three", "Three suppers in a week", at(7, 9, 8), "h-e2")
    rows = {r["id"]: r for r in history(page, day=DAY)["events"]}
    assert rows[first]["cannot_reverse"] == AGAIN and rows[first]["reversed_by"] is None, rows[first]
    assert rows[second]["cannot_reverse"] is None, rows[second]
    r = post(page, "reverse_event", {"event_id": first, "idempotency_key": new_key()})
    assert r.status_code == 409 and AGAIN in r.text, "the page's row says what the operation says"
