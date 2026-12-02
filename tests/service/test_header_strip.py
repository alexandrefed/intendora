"""Slice 15a: the morning strip's first line comes with the day. Written by the tester; the builder never edits tests/.

Pinned through the door (GET /api/day), on the invented header grid of `support_header.py`:
  * `header.morning_strip` gains `first_today`: `{node_id, title, minimum}` of the square that carries `suggested_next`
    (Story 10.1: the strip opens on `First today: [Suggested next]. Even just: [its minimum].`), so the page reads it
    from the embedded day and makes no second read.
  * `first_today` is null when no square is suggested next. When the suggested square has no minimum (a Step or a Quest
    carries none) it is still given, with `minimum` null, and the page shows the line without `Even just:`: the story's
    line is the thing that matters most, and its second half only exists when the person wrote one (derived).
  * `first_today` lives only inside the strip: a strip that is not shown (null) has no such field anywhere in the header.
Each must-refuse sits beside a must-allow twin.
"""

from datetime import date

import pytest
from support_header import day_json, header_grid, header_of_door, node_of, set_setting
from support_readiness_and_acknowledge import person_done
from support_record_and_patch import CLOCK_MON, CLOCK_TUE, LOADED_AT, ORIGIN, good

from conftest import mod


def open_grid(path, grid):
    s = mod("store").open_store(str(path))
    mod("loader").load_grid(s, grid, now=LOADED_AT)
    return s


@pytest.fixture
def store(tmp_path):
    s = open_grid(tmp_path / "s", header_grid())
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def suggested(c):
    found = [n for n in day_json(c)["nodes"] if n.get("suggested_next")]
    assert len(found) == 1, found
    return found[0]


def test_the_strip_carries_first_today_for_the_suggested_square_with_its_minimum(mon):
    strip = header_of_door(mon)["morning_strip"]
    assert set(strip) == {"yesterday_open", "morning_sentence", "grid_time_and_place", "first_today", "setup_theme"}
    nxt = suggested(mon)
    assert strip["first_today"] == {"node_id": nxt["node_id"], "title": nxt["title"], "minimum": "One minute."}
    assert nxt["node_id"].startswith("h-"), "the seeded suggested square is a Habit with a stored minimum"


def test_first_today_follows_the_suggested_square_after_a_done(mon):
    before = header_of_door(mon)["morning_strip"]["first_today"]["node_id"]
    good(person_done(mon, before))
    after = header_of_door(mon)["morning_strip"]["first_today"]
    assert after["node_id"] != before
    assert after["node_id"] == suggested(mon)["node_id"]


def test_a_suggested_square_with_no_minimum_is_given_with_a_null_minimum(tmp_path, client):
    grid = header_grid(step=True)
    for node in grid["nodes"]:
        if node["id"] == "s-other":
            node.update(important=True, urgent=True)  # outranks every Habit
    s = open_grid(tmp_path / "step", grid)
    try:
        c = client(s, allowed_origins=[ORIGIN], clock=CLOCK_MON)
        assert suggested(c)["node_id"] == "s-other"
        assert header_of_door(c)["morning_strip"]["first_today"] == {
            "node_id": "s-other",
            "title": "Other step",
            "minimum": None,
        }
    finally:
        s.close()


def test_first_today_is_null_when_nothing_is_suggested_and_the_strip_itself_stays(tmp_path, client):
    s = open_grid(tmp_path / "none", header_grid(daily=False))  # every Habit is Monday-only: Tuesday holds no target
    try:
        c = client(s, allowed_origins=[ORIGIN], clock=CLOCK_TUE)
        assert [n for n in day_json(c)["nodes"] if n.get("suggested_next")] == []
        strip = header_of_door(c)["morning_strip"]
        assert strip is not None and "first_today" in strip and strip["first_today"] is None
    finally:
        s.close()


@pytest.mark.parametrize("as_date", [True, False])
def test_a_strip_that_is_not_shown_has_no_first_today_anywhere_in_the_header(mon, store, as_date):
    assert "first_today" in header_of_door(mon)["morning_strip"]  # the twin: shown, so it is there
    set_setting(store, "morning_strip_shown_day", date(2026, 12, 7) if as_date else "2026-12-07")
    header = header_of_door(mon)
    assert header["morning_strip"] is None
    assert "first_today" not in header, "no first_today may sit beside a strip that is not shown"
    assert node_of(mon, suggested(mon)["node_id"])["suggested_next"] is True  # the day itself still marks it
