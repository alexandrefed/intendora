"""Slice 2m, review finding 2: a write says which day it belongs to. Written by the tester; the builder never edits tests/.

Contract: every success body of `POST /api/ops/<operation>` (a replay too) carries a top-level `day` ("YYYY-MM-DD") beside `seq`: the day the
write ended on, which is the day of the projection the patch was computed for. A write that is the first of a new day (the roll runs inside
it) reports the NEW day. The patch keeps its four keys, so `good()` of support_record_and_patch still accepts the body.
Chosen by the tester, not by the brief: `day` is at the top level of the body (the patch's key set is fixed by `good()` in 20 older tests).
Not pinned: the `day` of a replay made after the clock moved to another day (the brief says "the same day as the first answer", read here
as the same clock).
"""

import pytest
from support_around_centre import by_id, difference, main_day, wait_on
from support_readiness_and_acknowledge import acknowledge, person_done
from support_record_and_patch import CLOCK_MON, CLOCK_TUE, ORIGIN, good, new_key
from support_two_doors import DAY_FORM, done_with_centre, open_grid, p11_grid


@pytest.fixture
def store(tmp_path):
    s = open_grid(tmp_path / "s", p11_grid())
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def low_capacity(c, on=True):
    return c.post(
        "/api/ops/set_low_capacity", json={"on": on, "idempotency_key": new_key()}, headers={"Origin": ORIGIN}
    )


def test_a_write_carries_the_day_of_the_read_taken_at_the_same_clock(mon):
    read_day = main_day(mon)["day"]
    body = good(person_done(mon, "h-daily"))
    assert DAY_FORM.match(body["day"]), body.get("day")
    assert body["day"] == read_day == "2026-12-07"


def test_every_kind_of_write_carries_the_day(mon):
    ev = wait_on(mon, "s-ag")
    bodies = [
        good(person_done(mon, "s-a")),
        good(low_capacity(mon, True)),
        good(low_capacity(mon, False)),
        good(acknowledge(mon, ev, "accept")),
        good(
            mon.post(
                "/api/ops/reverse_event",
                json={"event_id": ev, "idempotency_key": new_key()},
                headers={"Origin": ORIGIN},
            )
        ),
        good(done_with_centre(mon, "s-shared", "m-p1")),
    ]
    assert [b.get("day") for b in bodies] == ["2026-12-07"] * len(bodies)


def test_a_write_after_the_clock_crossed_the_day_boundary_says_the_new_day_and_the_read_before_it_the_old(mon):
    good(person_done(mon, "h-daily"))
    page = main_day(mon)  # the page as it stands on Monday
    assert page["day"] == "2026-12-07"
    mon.app.state.clock = CLOCK_TUE  # the phone wakes on Tuesday and taps before any read
    body = good(person_done(mon, "s-a"))
    assert body["day"] == "2026-12-08" and body["day"] != page["day"]
    assert body["patch"]["base_seq"] == page["seq"]  # the old page would have applied it: `day` is what tells it not to
    assert main_day(mon)["day"] == "2026-12-08"  # and the new day is the one a re-read gives


def test_a_write_on_the_same_day_says_that_day_and_its_patch_is_still_exact(mon):  # the twin of the day change
    page = main_day(mon)
    body = good(person_done(mon, "s-a"))
    assert body["day"] == page["day"]
    after = main_day(mon)
    assert {n["node_id"]: n for n in body["patch"]["nodes"]} == difference(page, after) and "s-a" in by_id(after)


def test_a_replay_carries_the_day_of_the_first_answer(mon):
    k = new_key()
    first = good(person_done(mon, "s-a", k=k))
    again = good(person_done(mon, "s-a", k=k))
    assert again["result"]["replayed"] is True and first["result"].get("replayed") in (None, False)
    assert DAY_FORM.match(again["day"]) and again["day"] == first["day"] == "2026-12-07"


def test_a_refusal_still_has_the_one_error_shape_and_no_day(mon):  # GUARD: only a success carries `day`
    r = mon.post(
        "/api/ops/record_event",
        json={"kind": "done", "node_id": "no-such-node", "idempotency_key": new_key()},
        headers={"Origin": ORIGIN},
    )
    assert r.status_code == 404 and "day" not in r.json() and r.json()["ok"] is False


def test_a_replay_after_the_day_changed_keeps_the_day_of_the_first_answer(mon, store):  # noqa: ARG001
    """The replayed patch is Monday's, so its `day` is Monday even when the clock is Tuesday: a page already on Tuesday must not apply it.
    How the builder can know it: the first event of the key is stored with its own `day` (`Event.day`, set by `append_event`
    from the clock at the time of the write), and `_replay` already reads that event row by key: `EVENT_BY_KEY` (queries/__init__.py:164) only lacks `e.day AS day` in its RETURN. It is a date; send `.isoformat()`. (Not `ctx.today()`, which is the clock's day.)"""
    k = new_key()
    first = good(person_done(mon, "s-a", k=k))
    assert first["day"] == "2026-12-07"
    mon.app.state.clock = CLOCK_TUE
    again = good(person_done(mon, "s-a", k=k))
    assert again["result"]["replayed"] is True
    assert again["day"] == "2026-12-07" != main_day(mon)["day"]  # Monday, while the clock and a fresh read say Tuesday


def test_two_replays_on_the_same_day_are_identical_and_carry_the_first_day(mon):  # the twin
    k = new_key()
    first = good(person_done(mon, "s-a", k=k))
    one, two = good(person_done(mon, "s-a", k=k)), good(person_done(mon, "s-a", k=k))
    assert one == two and one["day"] == first["day"] == "2026-12-07"
