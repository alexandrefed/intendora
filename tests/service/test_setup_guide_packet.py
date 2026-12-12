"""The two-part packet an AI is handed by `read_setup` and by every save: `guide` = `{for_you, say}`.

`for_you` is for the AI (where the sitting stands, what is missing, what the open question is for, which kinds the person has met, the links);
`say` is for the person (lines said as they are, once). The page's own answers do not change. Every setup is invented, on a known clock (a Wednesday).

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_setup_guide_packet.py -q -p no:cacheprovider
"""

import importlib.util
from datetime import timedelta

import pytest
from support_g_world import World, refusal_of
from support_setup_end import WEDNESDAY, said_day, sitting

from conftest import mod

FOR_YOU_KEYS = {
    "sitting",
    "where_we_are",
    "still_missing",
    "unlocked",
    "may_suggest",
    "notes_handed_over",
    "kept_for_later",
    "kept_to_bring_back",
    "questions",
    "card",
    "first_review_on",
    "open",
    "path",
    "met",
    "kinds_met",
    "kinds_not_yet",
    "show_the_app",
    "reminders",
    "links",
}
CENTRE = {"title": "Row across the lake", "role": "centre", "test_of_done": "The boat touches the far jetty"}
SAY_NEXT = "Say this next, in these words:"
HAS_MEETING_POINTS = importlib.util.find_spec("intendora.ops.meeting_points") is not None


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = WEDNESDAY
    yield made
    made.close()


def needs():
    return mod("ops.setup_needs")


def guide_of(out):
    return out["guide"] if "guide" in out else out["result"]["guide"]


def question(world, question_id):
    guide = mod("ops.guide_graph").load_current(world.store.query)
    for part in guide["sessions"]:
        for q in [*part["questions"], *(y for b in part.get("branches") or [] for y in b["questions"])]:
            if q["id"] == question_id:
                return q
    raise AssertionError(question_id)


def centre(world):
    return world.ai({"type": "Goal", "fields": CENTRE})["result"]["node"]["id"]


def pillar(world, title):
    return world.ai(
        {
            "type": "Goal",
            "fields": {"title": title, "role": "pillar", "lasting": True},
            "reason": f"{title} holds the crossing up",
        }
    )["result"]["node"]["id"]


def broken_down(world, pillar_id):
    mile = world.ai(
        {
            "type": "Milestone",
            "under": pillar_id,
            "fields": {
                "title": "Oars chosen",
                "target_date": "2027-02-07",
                "test_of_done": "Two oars stand in the shed",
            },
            "reason": "Oars come before the boat",
        }
    )["result"]["node"]["id"]
    world.ai(
        {"type": "Step", "under": mile, "fields": {"title": "Measure the rowlocks"}, "reason": "The oars must fit"}
    )
    world.ai(
        {
            "type": "Habit",
            "under": pillar_id,
            "fields": {
                "title": "Pull on the rowing machine",
                "minimum": "Two minutes",
                "schedule": ["monday", "wednesday"],
                "when_where": "After coffee, in the shed",
            },
            "reason": "Strength for the crossing",
        }
    )


# ---------------------------------------------------------------- 1, 2: the packet and the page
def test_an_empty_store_read_by_an_ai_carries_the_packet_and_no_script_to_recite(world):
    read = world.needs("ai")
    guide = read["guide"]
    assert set(guide) == {"for_you", "say"}
    assert set(guide["for_you"]) == FOR_YOU_KEYS
    assert guide["say"][0] == needs().NINE_BY_NINE
    assert SAY_NEXT not in read["start"]
    for line in (needs().FREE_LINE, needs().PICTURE_LINE, needs().DONT_KNOW_LINE, needs().LISTEN_LINE):
        assert line in read["start"]
    first = question(world, "1.1")
    assert guide["for_you"]["open"]["reference"] == first["text"]
    assert guide["for_you"]["open"]["purpose"] == first["why"]


def test_the_page_reads_what_it_always_read(world):
    read = world.needs("page")
    assert "guide" not in read
    assert SAY_NEXT in read["start"]
    assert needs().FREE_LINE not in read["start"]
    assert "guide" not in world.page({"type": "Goal", "fields": CENTRE})["result"]


# ---------------------------------------------------------------- 3: what is missing, and the first review
def test_still_missing_on_an_empty_store(world):
    assert world.needs("ai")["guide"]["for_you"]["still_missing"] == [
        "the main goal",
        "at least one pillar with its reason",
        "the day's first square",
        "how much time this gets on an ordinary day",
    ]


def test_still_missing_after_one_pillar_is_broken_down_and_the_review_day_is_saved(world):
    centre(world)
    first, second = pillar(world, "The boat"), pillar(world, "The body")
    world.ai({"id": "settings", "fields": {"start_goal": first}})
    broken_down(world, first)
    missing = world.needs("ai")["guide"]["for_you"]["still_missing"]
    assert missing == [
        "a first step with its date for The body",
        "how much time this gets on an ordinary day",
        "the worst-day list",
        "whether to add the weekly review and the monthly revision",
    ]
    assert second
    world.ai({"id": "settings", "fields": {"reviews_offered": "yes"}})
    assert "the weekly review day" in world.needs("ai")["guide"]["for_you"]["still_missing"]
    world.ai({"id": "settings", "fields": {"review_weekday": "monday"}})
    after = world.needs("ai")["guide"]["for_you"]
    assert "the weekly review day" not in after["still_missing"]
    monday = WEDNESDAY.date() + timedelta(days=5)
    monday += timedelta(days=(0 - monday.weekday()) % 7)
    assert after["first_review_on"] == said_day(monday)


# ---------------------------------------------------------------- 4, 5: the sitting
def test_the_length_of_the_sitting_is_saved_and_holds_for_the_day_only(world):
    world.ai({"id": "settings", "fields": {"sitting_length": "about an hour"}})
    today = world.needs("ai")["guide"]["for_you"]["sitting"]
    assert today["length"] == "about an hour"
    assert today["when_to_offer_a_stop"].endswith(
        "They asked for about an hour: offer to stop once one pillar is broken down or its Habits are set."
    )
    later = world.needs("ai", now=WEDNESDAY + timedelta(days=1))["guide"]["for_you"]["sitting"]
    assert later["length"] is None
    assert "Ask once, early, how long they would like this sitting" in later["when_to_offer_a_stop"]
    assert refusal_of(world.ai, {"id": "settings", "fields": {"sitting_length": "two hours"}})


def test_the_stops_reached_follow_the_graph_and_the_minutes_the_clock(world):
    centre(world)
    sitting_now = world.needs("ai", now=WEDNESDAY + timedelta(minutes=30))["guide"]["for_you"]["sitting"]
    assert sitting_now["stops_reached"] == ["the main goal"]
    assert sitting_now["next_stop"] == "a first thing for tomorrow"
    assert sitting_now["minutes_so_far"] == 30
    boat = pillar(world, "The boat")
    world.ai({"id": "settings", "fields": {"start_goal": boat}})
    world.ai({"type": "Step", "under": boat, "fields": {"title": "Sand the oars"}, "reason": "A smooth oar lasts"})
    stops = world.needs("ai")["guide"]["for_you"]["sitting"]["stops_reached"]
    assert stops == ["the main goal", "a first thing for tomorrow"]


# ---------------------------------------------------------------- 6, 7: lines said once
def test_a_kind_met_is_said_in_the_packet_and_counts_as_said_on_the_next_save_of_any_kind(world):
    centre(world)
    boat = pillar(world, "The boat")
    world.ai({"id": "settings", "fields": {"start_goal": boat}})
    saved = world.ai(
        {
            "type": "Milestone",
            "under": boat,
            "fields": {"title": "Hull painted", "target_date": "2027-03-01", "test_of_done": "A dry coat is on"},
            "reason": "A painted hull floats longer",
        }
    )
    sentence = {key: said for key, _where, said in needs().TERMS}["milestone"]
    assert sentence in guide_of(saved["result"])["say"]
    assert sentence not in saved["result"]["next"]["say"]
    assert "milestone" not in (world.state()["settings"].get("terms_said") or [])
    world.ai({"type": "Note", "fields": {"title": "The lake is cold in March"}})
    assert "milestone" in world.state()["settings"]["terms_said"]
    again = world.needs("ai")
    assert sentence not in again["guide"]["say"]
    assert sentence not in (again["next"] or {"say": ""})["say"]


def test_a_note_kept_for_later_is_said_once_in_the_packet(world):
    centre(world)
    saved = world.ai({"type": "Note", "fields": {"title": "Ask the club about a spare boat"}})
    assert needs().KEPT_FOR_LATER in guide_of(saved["result"])["say"]
    world.ai({"id": "settings", "fields": {"sitting_length": "short start"}})  # a save that keeps nothing for later
    assert needs().KEPT_FOR_LATER not in world.needs("ai")["guide"]["say"]


# ---------------------------------------------------------------- 8: the detour
def test_the_four_detour_questions_are_handed_to_the_ai_on_the_no_goal_path(world):
    world.ai({"id": "settings", "fields": {"path": "test_becomes_goal"}})
    path = world.needs("ai")["guide"]["for_you"]["path"]
    assert [d["reference"] for d in path["detour"]] == [question(world, f"1.d{i}")["text"] for i in (1, 2, 3, 4)]
    assert path["name"]


# ---------------------------------------------------------------- 9: the closing words
@pytest.mark.parametrize(
    "address, wanted",
    [
        ("https://phone.example.org", "press Show a code on my computer"),
        ("http://127.0.0.1:8771", "choose an AI on the web"),
    ],
)
def test_the_closing_words_say_how_the_phone_gets_in(tmp_path, address, wanted):
    made = sitting(tmp_path, address=address)
    words = made.world.needs("ai")["start"]
    assert wanted in words
    assert address in words


# ---------------------------------------------------------------- 10: the save
def test_a_save_by_an_ai_carries_the_same_packet_and_a_save_by_the_page_none(world):
    read = world.needs("ai")["guide"]
    saved = world.ai({"type": "Goal", "fields": CENTRE})
    guide = guide_of(saved["result"])
    assert set(guide) == set(read)
    assert set(guide["for_you"]) == FOR_YOU_KEYS
    assert "guide" not in world.page({"type": "Note", "fields": {"title": "A thought of the person"}})["result"]
    settings = world.ai({"id": "settings", "fields": {"sitting_length": "short start"}})
    assert set(guide_of(settings["result"])["for_you"]) == FOR_YOU_KEYS


# ---------------------------------------------------------------- 11: the meeting point (after the meeting-points branch is merged)
@pytest.mark.skipif(not HAS_MEETING_POINTS, reason="the meeting points are not merged yet")
def test_the_first_meeting_point_is_handed_and_then_counts_as_shown(world):
    world.store.addresses = {
        "app": None,
        "connector": None,
        "graph": str(world.store.path),
        "here": "http://127.0.0.1:8771",
    }
    centre(world)
    pillar(world, "Boat")  # the whole board waits for the second pillar
    saved = world.ai(
        {
            "type": "Goal",
            "fields": {"title": "Body", "role": "pillar", "lasting": True},
            "reason": "The body holds the crossing up",
        }
    )
    assert guide_of(saved["result"])["for_you"]["show_the_app"]["key"] == "pillars_around_it"
    world.ai({"type": "Note", "fields": {"title": "The lake is cold in March"}})
    assert "pillars_around_it" in world.state()["settings"]["app_shown"]


@pytest.mark.skipif(not HAS_MEETING_POINTS, reason="the meeting points are not merged yet")
def test_a_point_with_no_address_to_give_is_not_handed_and_is_offered_later(world):
    centre(world)
    pillar(world, "Boat")  # the whole board waits for the second pillar
    saved = world.ai(
        {
            "type": "Goal",
            "fields": {"title": "Body", "role": "pillar", "lasting": True},
            "reason": "The body holds the crossing up",
        }
    )
    assert guide_of(saved["result"])["for_you"]["show_the_app"] is None
    world.ai({"type": "Note", "fields": {"title": "The lake is cold in March"}})
    assert "pillars_around_it" not in (world.state()["settings"].get("app_shown") or [])
    world.store.addresses = {
        "app": None,
        "connector": None,
        "graph": str(world.store.path),
        "here": "http://127.0.0.1:8771",
    }
    assert world.needs("ai")["guide"]["for_you"]["show_the_app"]["key"] == "pillars_around_it"


def test_a_pillar_or_item_placed_but_owing_its_reason_is_listed_as_missing_its_reason(world):
    centre(world)
    first = pillar(world, "The boat")
    world.ai({"id": "settings", "fields": {"start_goal": first}})
    owing = world.ai({"type": "Goal", "fields": {"title": "The body", "role": "pillar", "lasting": True}})["result"][
        "node"
    ]["id"]
    assert world.node(owing)["waits_for_id"]
    item = world.ai({"type": "Step", "under": first, "fields": {"title": "Sand the oars"}})["result"]["node"]["id"]
    assert world.node(item)["waits_for_id"]
    missing = world.needs("ai")["guide"]["for_you"]["still_missing"]
    assert "the reason for The body and Sand the oars" in missing
    assert not [m for m in missing if m.startswith("a first step with its date for The body")]
