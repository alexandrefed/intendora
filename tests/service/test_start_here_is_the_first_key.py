"""The closing words' "Start here" names the key the page raises first on Today, by one rule (`day.first_key`, which follows the tray's own order).

The owner's-path walk: a Milestone whose next Step is dated tomorrow stood first on the page ("Order the new laptop", with its Done next step key) while the closing words named an undated Step that comes after it.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_start_here_is_the_first_key.py -q -p no:cacheprovider
"""

from datetime import datetime

from support_g_world import TZ, World
from support_header import day_json
from support_record_and_patch import ORIGIN

from conftest import mod

NOW = datetime(2026, 12, 11, 10, 0, tzinfo=TZ)


def finished_world(tmp_path):
    world = World.open(tmp_path / "s")
    world.clock = NOW
    ai = world.ai
    ai(
        {
            "type": "Goal",
            "fields": {
                "title": "Publish my first novel",
                "role": "centre",
                "told_as": "I want to.",
                "test_of_done": "A stranger can buy it.",
                "target_date": "2027-04",
            },
        }
    )
    ai({"id": "settings", "fields": {"path": "kept_as_it_is", "path_kept_on": "2026-12-11"}})
    for title, why in (
        ("Writing every morning", "No pages, no book."),
        ("Honest readers", "I cannot see my mistakes."),
    ):
        ai({"type": "Goal", "fields": {"title": title, "role": "pillar", "lasting": True}, "reason": why})
    ai({"type": "Note", "fields": {"title": "Nothing else, I think."}})  # the question after the pillars
    ai({"id": "settings", "fields": {"start_goal": "writing-every-morning"}})
    ai(
        {
            "type": "Step",
            "under": "honest-readers",
            "fields": {"title": "Answer the accountant"},
            "reason": "The open letter.",
        }
    )
    ai(
        {
            "type": "Milestone",
            "under": "writing-every-morning",
            "fields": {"title": "A laptop that lasts"},
            "reason": "I write on the train.",
        }
    )
    ai(
        {
            "id": "a-laptop-that-lasts",
            "fields": {"test_of_done": "The new laptop is on my desk.", "target_date": "2026-12-22"},
        }
    )
    ai(
        {
            "type": "Step",
            "under": "a-laptop-that-lasts",
            "fields": {"title": "Order the new laptop"},
            "reason": "The old one will not last.",
        }
    )
    ai({"id": "order-the-new-laptop", "fields": {"due_date": "2026-12-12"}})
    ai(
        {
            "type": "Habit",
            "under": "writing-every-morning",
            "fields": {"title": "Write a few pages", "minimum": "One sentence.", "when_where": "Before work."},
            "reason": "Pages make the book.",
        }
    )
    ai({"id": "write-a-few-pages", "fields": {"schedule": ["daily"]}})
    return world


def finish(world):
    for fields in (
        {"daily_time": "about an hour on a weekday"},
        {"worst_day": ["write-a-few-pages"]},
        {"reviews_offered": "yes"},
        {"review_weekday": "sunday"},
        {"grid_chosen_on": "Go to my grid"},
        {"grid_time_and_place": "At 7, at the kitchen table."},
    ):
        world.ai({"id": "settings", "fields": fields})
    return str(world.needs("ai").get("start") or "")  # the finished setup's closing words


def test_start_here_names_the_first_key_of_the_page(tmp_path, client):
    world = finished_world(tmp_path)
    try:
        said = finish(world)
        nodes = day_json(client(world.store, allowed_origins=[ORIGIN], clock=lambda: NOW))["nodes"]
        order = sorted((n for n in nodes if isinstance(n.get("day_order"), int)), key=lambda n: n["day_order"])
        first = order[0]  # what the page raises: the lowest number, a Milestone with its next Step first
        assert first["title"] == "A laptop that lasts" and first["next_step"]["title"] == "Order the new laptop"
        assert "Start here: Order the new laptop, the first key under Today" in said, said
        assert mod("ops.day").first_key(nodes) is first
    finally:
        world.close()


def test_a_square_put_off_or_waiting_is_not_the_first_key(tmp_path):
    first_key = mod("ops.day").first_key
    nodes = [
        {
            "type": "step",
            "title": "A",
            "state": "active",
            "target": 1,
            "done_today": 0,
            "day_order": 1,
            "not_today": True,
        },
        {
            "type": "step",
            "title": "B",
            "state": "active",
            "target": 1,
            "done_today": 0,
            "day_order": 2,
            "waits_behind": "x",
        },
        {"type": "step", "title": "C", "state": "active", "target": 1, "done_today": 1, "day_order": 3},
        {"type": "habit", "title": "D", "state": "active", "target": 1, "done_today": 0, "evening": True},
        {"type": "habit", "title": "E", "state": "active", "target": 1, "done_today": 0},
        {"type": "step", "title": "F", "state": "active", "target": 1, "done_today": 0, "day_order": 9},
    ]
    assert first_key(nodes)["title"] == "F"  # numbered before unnumbered before evening
    assert first_key(nodes[:3]) is None
