"""`not_today`: the person puts a square off for the day. It is the mirror of `planned_today`: an event of the day, never counted, reversible, and the next morning
the square is back as it was.

Contract (the day is Monday 2026-12-07, the minutes 20, four open Steps of 15, 15, 5 and no minutes):
* the square says `not_today` and `fits: false`, is never the suggested next square, and the next listed square takes its place;
* its `day_order` and its date are unchanged, and the next day it is back as it was;
* the answer carries an undo and undoing it puts the day back at once;
* it is refused twice on the same day, in the words "This square is already off today.";
* nothing counts it: no Done, no reward, no header key, no number in History's words.
"""

import pytest
from support_record_and_patch import ORIGIN, FixedClock, bad, good, record, reverse
from test_day_first_square import day_of, next_of, opened, step, world_grid  # noqa: F401  (the `opened` fixture)
from test_day_fits_and_ready import CLOCK, TOMORROW, body_of, sized_four

from conftest import mini_grid, mod


def without_seq(states):
    return {i: {k: v for k, v in s.items() if k != "seq"} for i, s in states.items()}


@pytest.fixture
def world(opened, client):  # noqa: F811
    store = sized_four(opened)
    return store, client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK)


def test_the_square_leaves_the_first_place_and_the_next_one_takes_it(world):
    store, c = world
    before = day_of(store, CLOCK)
    assert next_of(before) == "s-1" and before["s-1"]["fits"] is True
    result = good(record(c, "not_today", "s-1"))
    assert result["events"][0]["kind"] == "not_today"
    after = day_of(store, CLOCK)
    assert after["s-1"]["not_today"] is True and after["s-1"]["fits"] is False
    assert not after["s-1"].get("suggested_next") and "held" not in after["s-1"]
    assert next_of(after) == "s-2" and after["s-2"]["fits"] is True
    assert after["s-1"]["day_order"] == before["s-1"]["day_order"]
    assert "not_today" not in after["s-2"]
    assert {n["node_id"] for n in result["patch"]["nodes"]} >= {"s-1", "s-2"}


def test_a_square_in_the_middle_of_the_day_is_put_off_too_and_frees_its_minutes(world):
    store, c = world
    good(record(c, "not_today", "s-2"))
    after = day_of(store, CLOCK)
    assert after["s-2"]["not_today"] is True and after["s-2"]["fits"] is False
    assert [after[f"s-{i}"]["fits"] for i in (1, 3, 4)] == [
        True,
        True,
        False,
    ]  # 15 + 5 = 20: its 15 minutes are not spent


def test_with_no_minutes_given_it_still_says_fits_false(opened, client):  # noqa: F811
    store = sized_four(opened, daily_time=None)
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK)
    good(record(c, "not_today", "s-1"))
    states = day_of(store, CLOCK)
    assert states["s-1"]["fits"] is False and all("fits" not in states[f"s-{i}"] for i in (2, 3, 4))


def test_the_next_day_it_is_back_as_it_was(world):
    store, c = world
    tomorrow_before = without_seq(day_of(store, TOMORROW))
    good(record(c, "not_today", "s-1"))
    tomorrow_after = without_seq(day_of(store, TOMORROW))
    assert tomorrow_after == tomorrow_before
    assert "not_today" not in tomorrow_after["s-1"] and next_of(day_of(store, TOMORROW)) == "s-1"


def test_undo_puts_the_day_back_at_once(world):
    store, c = world
    before = without_seq(day_of(store, CLOCK))
    put_off = good(record(c, "not_today", "s-1"))
    assert put_off["undo"]["operation"] == "reverse_event"
    good(reverse(c, put_off["undo"]["event_id"]))
    assert without_seq(day_of(store, CLOCK)) == before
    good(record(c, "not_today", "s-1"))  # once undone, it can be put off again


def test_it_is_refused_twice_on_the_same_day(world):
    store, c = world
    good(record(c, "not_today", "s-1"))
    bad(record(c, "not_today", "s-1"), 409, "it_is_already_off_today", message="This square is already off today.")


def test_a_milestone_and_a_quest_can_be_put_off_too(opened, client):  # noqa: F811
    store = opened(mini_grid())
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK)
    day = day_of(store, CLOCK)
    kinds = {i: s["type"] for i, s in day.items() if s.get("day_order") and s["type"] in ("quest", "milestone")}
    assert kinds, "the mini grid holds a Quest"
    for node_id in kinds:
        good(record(c, "not_today", node_id))
        assert day_of(store, CLOCK)[node_id]["not_today"] is True


def test_nothing_counts_it(world):
    store, c = world
    header_before = body_of(store, now=CLOCK)["header"]
    result = good(record(c, "not_today", "s-1"))
    header = body_of(store, now=CLOCK)["header"]
    # the one thing that follows the day's suggestion is the morning card's "first today"
    assert {k: v for k, v in header.items() if k != "morning_strip"} == {
        k: v for k, v in header_before.items() if k != "morning_strip"
    }
    assert set(result["patch"]["header"]) <= {"morning_strip"}
    assert "reward" not in result["result"]
    assert day_of(store, CLOCK)["s-1"]["done_today"] == 0
    assert result["events"][0]["id"]
    history = c.get("/api/history", params={"day": "2026-12-07"})
    assert history.status_code == 200
    row = next(r for r in history.json()["events"] if r["id"] == result["events"][0]["id"])
    assert "put off for today" in row["wording"] and not any(ch.isdigit() for ch in row["wording"].replace("s-1", ""))


def test_the_record_tool_offers_the_kind():
    tool = next(t for t in mod("mcp.record_tools").TOOLS if t.name == "record_event")
    assert "not_today" in tool.parameters["properties"]["kind"]["enum"]
    assert "not_today" in mod("mcp.record_tools").record_event.__doc__


def test_a_step_with_nothing_else_listed_stays_on_the_list_when_it_is_put_off(opened, client):  # noqa: F811
    store = opened(world_grid(step("s-old", rank=1, position=4, due="2026-12-12")))
    c = client(
        store, label="Test chart", allowed_origins=[ORIGIN], clock=FixedClock(2026, 12, 14, 10, 0, tzinfo=CLOCK.tzinfo)
    )
    good(record(c, "not_today", "s-old"))
    put_off = day_of(store)["s-old"]
    assert put_off["not_today"] is True and "held" not in put_off and "due_date" not in put_off
