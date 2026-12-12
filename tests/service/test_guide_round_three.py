"""Round three of what an AI is told and what a save accepts: the first Done inside the sitting, a short sitting that still leaves mornings,
the time zone, a kind named only after its answer is on the grid, a message that carries what it announces, links on the public address, and
evening and rest days. Every setup is invented, on a known clock.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_guide_round_three.py -q -p no:cacheprovider
"""

from datetime import timedelta
from pathlib import Path

import pytest
from support_g_world import World, leaks_in, refusal_of
from support_setup_end import WEDNESDAY

from conftest import mod

HERE = "http://127.0.0.1:8771"
PUBLIC = "https://quiet-otter-17.example.org"
CONTENT = Path(__file__).resolve().parents[2] / "src" / "intendora" / "content"
CENTRE = {"title": "Row across the lake", "role": "centre", "test_of_done": "The boat touches the far jetty"}


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = WEDNESDAY
    yield made
    made.close()


def addresses(world, **given):
    world.store.addresses = {"app": None, "connector": None, "graph": str(world.store.path), "here": None, **given}


def for_you(world):
    return world.needs("ai")["guide"]["for_you"]


def said(world):
    return " ".join(for_you(world)["reminders"])


def centre(world):
    return world.ai({"type": "Goal", "fields": CENTRE})["result"]["node"]["id"]


def pillar(world, title="Strength"):
    return world.ai(
        {
            "type": "Goal",
            "fields": {"title": title, "role": "pillar", "lasting": True},
            "reason": f"{title} holds the crossing up",
        }
    )["result"]["node"]["id"]


def step(world, under, title="Measure the rowlocks", **fields):
    world.ai({"id": "settings", "fields": {"start_goal": under}})
    return world.ai(
        {"type": "Step", "under": under, "fields": {"title": title, **fields}, "reason": "The oars must fit"}
    )["result"]["node"]["id"]


# ---------------------------------------------------------------- 1: the first Done is asked for in the answer that saves the first Step
def test_the_first_step_makes_the_ai_name_a_two_minute_thing_save_it_and_ask_for_done_in_that_answer(world):
    centre(world)
    addresses(world, here=HERE)
    step(world, pillar(world))
    text = said(world)
    assert "same answer" in text and "two minutes" in text and "now or tonight" in text
    assert "save it for today at once" in text and "last word" in text
    assert "press Done" in text and HERE + "/#see=today" in text
    assert "never ask leave first" in text and "never record that Done for them" in text


def test_a_thing_already_saved_for_today_is_not_named_again_only_the_done_is_asked_for(world):
    centre(world)
    addresses(world, here=HERE)
    step(world, pillar(world), "Put the box on the table", due_date=WEDNESDAY.date().isoformat())
    text = said(world)
    assert "name one thing" not in text and "press Done" in text and HERE + "/#see=today" in text


# ---------------------------------------------------------------- 2: a short sitting leaves mornings
def test_fewer_than_three_steps_and_a_short_sitting_leave_a_queue_before_goodbye(world):
    centre(world)
    made = pillar(world)
    step(world, made)
    text = said(world)
    assert "little time" in text and "two or three short Steps" in text and "before goodbye" in text
    assert "one for each coming day" in text and "read them back in one line" in text and "change them" in text
    step(world, made, "Check the oarlocks")
    step(world, made, "Ask about the jetty")
    assert "little time" not in said(world)


# ---------------------------------------------------------------- 3: the time zone is saved from the person's place
def test_the_settings_save_takes_an_iana_zone_and_the_day_follows_it(world):
    centre(world)
    saved = world.ai({"id": "settings", "fields": {"time_zone": "Europe/Warsaw"}})
    assert "time zone" in saved["result"]["saved"]
    settings = world.state()["settings"]
    assert settings["time_zone"] == "Europe/Warsaw" and "pending_time_zone" not in settings


def test_an_unknown_zone_is_refused_in_a_plain_sentence(world):
    centre(world)
    refused = refusal_of(world.ai, {"id": "settings", "fields": {"time_zone": "Gdansk"}})
    text = str(refused).split(": ", 1)[1]
    assert "time zone" in text.lower() and leaks_in(text) == []
    assert "zoneinfo" not in text.lower() and "iana" not in text.lower()
    assert world.state()["settings"]["time_zone"] == "UTC"


def test_the_ai_is_told_to_save_the_zone_when_the_person_names_their_place_until_it_is_set(world):
    centre(world)
    text = said(world)
    assert "names where they live" in text and "time zone" in text
    world.ai({"id": "settings", "fields": {"time_zone": "Europe/Warsaw"}})
    assert "names where they live" not in said(world)


# ---------------------------------------------------------------- 4 and 5: ask first, name after; a message carries what it announces
def test_a_kind_is_not_defined_before_its_question_but_after_it_is_on_the_grid(world):
    centre(world)
    sentence = {key: s for key, _w, s in mod("ops.setup_needs").TERMS}["pillar"]
    before = world.needs("ai")
    assert sentence not in str(before)
    pillar(world)
    assert sentence in " ".join(world.needs("ai")["guide"]["say"])


def test_the_stance_asks_first_and_ends_a_message_on_its_question_or_what_it_announces():
    text = (CONTENT / "connector.md").read_text(encoding="utf-8")
    assert "Ask one question per message" in text and "never recite" in text
    assert "Name a kind of square only once it is saved and on the grid" in text
    assert "never on a promise" in text
    assert len(text.split()) <= 1700


# ---------------------------------------------------------------- 6: links use the public address
def test_the_apps_public_address_from_the_environment_is_the_base_of_every_link(world):
    centre(world)
    pillar(world, "Strength")
    oars = pillar(world, "Oars")  # the whole board comes with the second pillar
    built = mod("addresses").build(world.store, env={"INTENDORA_APP_URL": PUBLIC})
    addresses(world, app=built["app"], here=HERE)
    got = for_you(world)
    assert got["show_the_app"]["link"].startswith(PUBLIC) and HERE not in got["show_the_app"]["link"]
    assert HERE not in " ".join(got["reminders"])
    step(world, oars)
    assert PUBLIC + "/#see=today" in said(world) and HERE not in said(world)


def test_the_link_after_a_later_dated_step_opens_today_not_an_empty_pillar(world):
    centre(world)
    made = pillar(world, "Strength")
    step(world, made, "Ask about the jetty", due_date=(WEDNESDAY.date() + timedelta(days=3)).isoformat())
    addresses(world, app=PUBLIC)
    shown = for_you(world)["show_the_app"]
    assert shown["key"] == "today_and_done" and shown["link"] == PUBLIC + "/#see=today"
    assert "Coming up" in shown["words"] and "{" not in shown["words"] and "None" not in shown["words"]


# ---------------------------------------------------------------- 7: evenings and rest days
def test_an_evening_thing_and_a_day_of_rest_are_saved_so_once_a_pillar_stands(world):
    centre(world)
    assert "for the evening" not in said(world)
    pillar(world)
    text = said(world)
    assert (
        "for the evening" in text and "evening Habit" in text and "day of rest" in text and "days it belongs to" in text
    )
    assert leaks_in(text, ai_only=True) == []


def test_no_reminder_leaks_a_code_word(world):
    centre(world)
    addresses(world, here=HERE)
    step(world, pillar(world))
    assert leaks_in(said(world), ai_only=True) == []
