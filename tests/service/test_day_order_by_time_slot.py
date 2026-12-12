"""Today's order follows the person's day: within a priority, Habits with a time slot come slot by slot (morning, midday, evening), then the day's order."""

import datetime
from zoneinfo import ZoneInfo

from test_day_first_square import step, world_grid

from conftest import mod

TZ = ZoneInfo("Europe/Lisbon")
NOW = datetime.datetime(2026, 12, 14, 10, 0, tzinfo=TZ)


def habit(node_id, slots, position):
    node = {
        "id": node_id, "type": "Habit", "title": node_id, "minimum": "One minute.", "daily_target": 1,
        "mode": "time_slots", "time_slots": slots, "schedule": {"kind": "daily"},
        "important": False, "urgent": False, "owner": "person",
    }  # fmt: skip
    link = {
        "type": "SUPPORTS",
        "from": node_id,
        "to": "g-a",
        "reason": f"{node_id} helps",
        "position": position,
        "rank": 1,
    }
    return node, link


def orders(tmp_path):
    first, first_link = step("s-first", rank=1, position=4, due="2026-12-14")
    late, late_link = habit("h-evening", ["evening"], 5)
    mid, mid_link = habit("h-midday", ["midday"], 6)
    early, early_link = habit("h-morning", ["morning"], 7)
    data = world_grid(
        (first, first_link),
        extra_nodes=[late, mid, early],
        extra_links=[late_link, mid_link, early_link],
    )
    store = mod("store").open_store(str(tmp_path / "s"))
    mod("loader").load_grid(store, data, now=NOW)
    try:
        states = {n["node_id"]: n for n in mod("ops.day").read_day(store, now=NOW)["nodes"]}
    finally:
        store.close()
    return sorted((s for s in states.values() if "day_order" in s), key=lambda s: s["day_order"])


def test_slot_habits_come_slot_by_slot_before_the_rest_of_the_day(tmp_path):
    ids = [s["node_id"] for s in orders(tmp_path) if s["node_id"] != "q-a"]
    assert ids == ["h-morning", "h-midday", "h-evening", "s-first"], ids


def test_the_raised_square_is_the_morning_one(tmp_path):
    marked = [s["node_id"] for s in orders(tmp_path) if s.get("suggested_next")]
    assert marked == ["h-morning"], marked
