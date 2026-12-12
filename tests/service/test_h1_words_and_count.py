"""What the AI is told in a sitting (H1): the time first, how long tonight is and how many sittings are left, what unlocked and may be suggested, the line of where things stand once,
the method's card at its occasion, the batch of reasons, the day-two sentence, the days' choices. Every setup is invented, on a known clock (a Wednesday).

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_h1_words_and_count.py -q -p no:cacheprovider
"""

from datetime import timedelta

import pytest
from support_g_world import World
from support_setup_end import WEDNESDAY
from support_setup_end import sitting as finished_setup
from test_setup_guide_packet import broken_down, centre, pillar

from conftest import mod

TIME_SAVE = {
    "id": "settings",
    "fields": {
        "daily_time": 15,
        "days_a_week": 5,
        "review_weekday": "sunday",
        "weekly_review_title": "Look back on the week",
        "monthly_revision_title": "Look over the month",
    },
}
BARE_CENTRE = {"title": "Row across the lake", "role": "centre"}


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = WEDNESDAY
    yield made
    made.close()


def packet(world, now=None):
    return world.needs("ai", now=now)["guide"]


def reminders(world):
    return packet(world)["for_you"]["reminders"]


def sitting(world, now=None):
    return packet(world, now)["for_you"]["sitting"]


def card_of(world, now=None):
    return packet(world, now)["for_you"]["card"]


def one_save(world):
    """Any save by the AI: what the last packet handed counts as said."""
    world.ai({"type": "Note", "fields": {"title": "The lake is cold in March"}})


# ---------------------------------------------------------------- the time first
def test_the_time_is_not_asked_at_the_start_and_is_the_question_of_the_breakdown_where_the_first_step_is_sized(world):
    assert not any(r.startswith("No time is saved yet") for r in reminders(world))
    centre(world)
    assert not any(
        r.startswith("No time is saved yet") for r in reminders(world)
    )  # no reminder: the question has its place in the script
    assert world.needs("ai")["next"]["save"].get("field") != "daily_time"
    world.ai(TIME_SAVE)
    assert world.state()["settings"].get("daily_time")  # one save keeps the time and the days a week, as before


def test_a_time_said_not_yet_known_takes_the_time_line_away(world):
    centre(world)
    world.ai({"id": "settings", "fields": {"daily_time": "Not yet known"}})
    assert not any(r.startswith("No time is saved yet") for r in reminders(world))


# ---------------------------------------------------------------- the count
def test_a_goal_alone_gives_tonight_its_minutes_and_the_sittings_left(world):
    world.ai({"type": "Goal", "fields": BARE_CENTRE})
    now = sitting(world)
    assert now["tonight"]["covers"][0] == "the main goal's finish line"
    assert isinstance(now["tonight"]["about_minutes"], int) and now["tonight"]["about_minutes"] >= 5 + 10
    assert now["minutes_left"] >= now["tonight"]["about_minutes"]
    assert now["sittings_left"] >= 1
    missing = packet(world)["for_you"]["still_missing"]
    assert set(now["tonight"]["covers"]) <= set(missing)


def test_the_length_of_the_sitting_sets_the_size_of_a_sitting(world):
    centre(world)
    short = sitting(world)
    world.ai({"id": "settings", "fields": {"sitting_length": "about an hour"}})
    hour = sitting(world)
    world.ai({"id": "settings", "fields": {"sitting_length": "as long as it takes"}})
    long = sitting(world)
    assert short["minutes_left"] == hour["minutes_left"] == long["minutes_left"]
    assert short["sittings_left"] >= hour["sittings_left"] >= long["sittings_left"] == 1
    assert long["tonight"]["covers"] == packet(world)["for_you"]["still_missing"]


def test_after_a_short_road_sittings_are_left_and_the_rest_is_listed(world):
    centre(world)
    boat = pillar(world, "The boat")
    world.ai({"type": "Step", "under": boat, "fields": {"title": "Sand the oars"}, "reason": "A smooth oar lasts"})
    got = packet(world)["for_you"]
    assert got["sitting"]["sittings_left"] >= 1 and got["still_missing"]


def test_a_finished_store_has_nothing_missing_and_no_sitting_left(tmp_path):
    made = finished_setup(tmp_path, address="https://phone.example.org")
    made.world.ai({"id": "settings", "fields": {"daily_time": 15}})
    got = made.world.needs("ai")["guide"]["for_you"]
    assert got["still_missing"] == [] and got["sitting"]["sittings_left"] == 0 and got["sitting"]["minutes_left"] == 0
    assert got["sitting"]["tonight"] == {"covers": [], "about_minutes": 0}


def test_sittings_left_is_zero_only_when_nothing_is_missing(world):
    for build in (lambda: None, lambda: centre(world)):
        build()
        got = packet(world)["for_you"]
        assert (got["sitting"]["sittings_left"] == 0) == (not got["still_missing"])


def test_the_sitting_line_asks_for_one_line_before_the_first_question(world):
    assert "what tonight covers" in mod("ops.setup_needs").SITTING_LINE


# ---------------------------------------------------------------- the two-part answer
def test_unlocked_and_may_suggest_are_in_the_packet_and_the_stand_line_is_not_in_for_you(world):
    centre(world)
    boat = pillar(world, "The boat")
    world.ai({"id": "settings", "fields": {"start_goal": boat}})
    got = packet(world)["for_you"]
    assert "where_things_stand" not in got
    assert got["may_suggest"].startswith("Suggest only when asked or when they are stuck")
    assert isinstance(got["unlocked"], list)


def test_the_stand_line_is_said_once_then_not_then_again_after_it_changes(world):
    centre(world)
    pillar(world, "The boat")
    line = "Your pillar has its reason."
    assert line in packet(world)["say"]
    assert line in packet(world)["say"]  # a read records nothing
    one_save(world)
    assert line not in packet(world)["say"]
    pillar(world, "The food")
    changed = [x for x in packet(world)["say"] if "reason" in x and "pillar" in x]
    assert changed and changed != [line]
    one_save(world)
    assert not [x for x in packet(world)["say"] if "reason" in x and "pillar" in x]


# ---------------------------------------------------------------- the cards
def a_goal_reached(world):
    centre(world)
    boat = pillar(world, "The boat")
    broken_down(world, boat)
    mile = next(n["id"] for n in world.state()["nodes"] if n["type"] == "Milestone")
    world.store.query("MATCH (n:Node {id: $id}) SET n.status = 'achieved' RETURN n.id AS id", {"id": mile})


def too_many(world):
    centre(world)
    for title in ("Boat", "Food", "Rest", "Strength"):
        pillar(world, title)


def stuck(world):
    centre(world)
    boat = pillar(world, "The boat")
    world.ai({"id": boat, "fields": {"next_step": "Not yet known"}})


def no_goal(world):
    world.ai({"id": "settings", "fields": {"path": "test_becomes_goal"}})
    world.ai({"type": "Goal", "fields": BARE_CENTRE})


def tired(world):
    centre(world)
    world.ai({"id": "settings", "fields": {"sitting_length": "short start"}})


CARDS = {
    "goal_reached": (a_goal_reached, "A finish line is reached."),
    "too_many_goals": (too_many, "More than three goals are live."),
    "stuck": (stuck, "The next step is not clear."),
    "no_goal_yet": (no_goal, "They have no clear goal yet."),
    "tired": (tired, "They want it shorter."),
}


@pytest.mark.parametrize("key", list(CARDS))
def test_each_card_comes_once_at_its_occasion_and_not_after_the_next_save(world, key):
    build, words = CARDS[key]
    build(world)
    later = WEDNESDAY + timedelta(minutes=31) if key == "tired" else None
    assert (card_of(world, later) or "").startswith(words)
    assert (card_of(world, later) or "").startswith(words)  # a read records nothing
    world.clock = later or world.clock
    one_save(world)
    assert card_of(world, later) is None
    assert key in world.state()["settings"]["cards_given"]


def test_no_card_without_an_occasion(world):
    assert card_of(world) is None
    centre(world)
    pillar(world, "The boat")
    assert card_of(world) is None


# ---------------------------------------------------------------- the batch of reasons, the closing words, the days
def test_two_things_waiting_for_their_reason_under_one_pillar_give_the_batch_line(world):
    centre(world)
    boat = pillar(world, "The boat")
    assert not [r for r in reminders(world) if r.startswith("Several things under")]
    for title in ("Sand the oars", "Buy varnish"):
        world.ai({"type": "Step", "under": boat, "fields": {"title": title}})
    waiting = [r for r in reminders(world) if r.startswith("Several things under")]
    assert waiting == [mod("ops.setup_needs").BATCH_REASONS_LINE.format(pillar="The boat")]


def test_the_batch_line_names_the_pillar_and_asks_for_one_save_with_items():
    line = mod("ops.setup_needs").BATCH_REASONS_LINE.format(pillar="The boat")
    assert line.startswith("Several things under The boat wait for their reason.")
    assert "one save with items" in line and "reason_words" in line


def test_the_handover_holds_the_day_two_sentence(tmp_path):
    made = finished_setup(tmp_path, address="https://phone.example.org")
    start = made.world.needs("ai")["start"]
    assert "Tomorrow morning the page opens with one line: what you did today and the one thing for the day." in start


def test_the_days_choices_include_once_a_week(world):
    row = mod("ops.setup_needs")._row("Habit", "schedule")  # noqa: SLF001
    assert "once a week" in mod("ops.setup_needs")._how_asked(row)["choices"]  # noqa: SLF001
