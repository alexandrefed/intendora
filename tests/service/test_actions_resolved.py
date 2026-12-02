"""The day offers no action that is already resolved (EXPERIENCE.md line 250 and the actions table: "`Skip` is offered on a Step and on a Quest's next Step: the Step counts as resolved ... `Skip time slot` is offered on a Habit's
current time slot: it resolves that one"; walk-6-7, fault 6; `ops/day.py` `_actions`). Written by the tester; the builder never edits tests/.

The day answer's `actions` of a square are what the panel shows. A Habit with time slots offers `done` (the page words it `Done, <the open slot>`) and `skip_time_slot` while a slot of today is open; once every slot of today is done or skipped there
is no slot left for either: the square offers neither, only the reads (`details`, `why`, `history`) and, where it applies, `undo`. A Step offers `skip` while it is open; once it is done today (or skipped) it offers no Skip.
Each case sits beside its twin: a slot still open is still offered, an open Step still offers Skip. The data are made with the real `record_event`, through the page's door, on the day grid (g-a holds `h-slots` with the slots Morning and
Evening, daily, and the Step `s-placed`).
"""

import pytest
from support_record_and_patch import CLOCK_MON, ORIGIN, good, new_key, open_loaded, post

SLOTS, STEP = "h-slots", "s-placed"
RESOLVING = {"done", "skip_time_slot", "skip"}
READS = {"details", "why", "history"}


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def actions(page, node_id):
    r = page.get("/api/day")
    assert r.status_code == 200, r.text
    return next(n for n in r.json()["nodes"] if n["node_id"] == node_id)["actions"]


def record(page, kind, node_id, **more):
    return good(post(page, "record_event", {"kind": kind, "node_id": node_id, "idempotency_key": new_key(), **more}))


# ---------------------------------------------------------------- a Habit with time slots
def test_a_slot_still_open_still_offers_done_and_skip_time_slot(page):
    assert {"done", "skip_time_slot"} <= set(actions(page, SLOTS)), "the twin: nothing is resolved yet"
    record(page, "done", SLOTS, time_slot="Morning")
    assert {"done", "skip_time_slot"} <= set(actions(page, SLOTS)), "the Evening is still open"


def test_once_every_slot_of_today_is_done_or_skipped_the_square_offers_neither_done_nor_skip_time_slot(page):
    record(page, "done", SLOTS, time_slot="Morning")
    record(page, "skipped", SLOTS, time_slot="Evening")
    offered = actions(page, SLOTS)
    assert not RESOLVING & set(offered), f"an action for a slot already resolved is offered: {offered}"
    assert set(offered) >= READS, "the reads stay"


def test_both_slots_done_offers_no_done_either(page):
    record(page, "done", SLOTS, time_slot="Morning")
    record(page, "done", SLOTS, time_slot="Evening")
    assert not RESOLVING & set(actions(page, SLOTS)), actions(page, SLOTS)


def test_undoing_the_last_resolution_offers_the_slot_again(page):
    record(page, "done", SLOTS, time_slot="Morning")
    last = record(page, "skipped", SLOTS, time_slot="Evening")
    assert not RESOLVING & set(actions(page, SLOTS))
    good(post(page, "reverse_event", {"event_id": last["undo"]["event_id"], "idempotency_key": new_key()}))
    assert {"done", "skip_time_slot"} <= set(actions(page, SLOTS)), "the Evening is open again, so it is offered again"


# ---------------------------------------------------------------- a Step
def test_an_open_step_offers_skip_and_done(page):
    assert {"done", "skip"} <= set(actions(page, STEP))


def test_a_step_done_today_offers_no_skip(page):
    record(page, "done", STEP)
    offered = actions(page, STEP)
    assert "skip" not in offered and "done" not in offered, offered
    assert set(offered) >= READS


def test_a_step_skipped_today_offers_no_skip_and_no_done(page):
    """derived: a skipped Step counts as resolved, as the table says."""
    record(page, "skipped", STEP)
    offered = actions(page, STEP)
    assert "skip" not in offered and "done" not in offered, offered
