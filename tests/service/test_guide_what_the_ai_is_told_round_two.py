"""What the packet tells an AI at the right moment: a first Done before leaving, the page link only once something of theirs is on it, save first, titles and
reasons in the person's meaning, and the heart of a goal asked once. Every setup is invented, on a known clock.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_guide_what_the_ai_is_told_round_two.py -q -p no:cacheprovider
"""

import pytest
from support_g_world import World, leaks_in
from support_setup_end import WEDNESDAY

from conftest import mod

HERE = "http://127.0.0.1:8771"
CENTRE = {"title": "Row across the lake", "role": "centre", "test_of_done": "The boat touches the far jetty"}


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = WEDNESDAY
    yield made
    made.close()


def known(world):
    """The computer's own address becomes known (a save before it is known hands no link and writes none as given)."""
    world.store.addresses = {"app": None, "connector": None, "graph": str(world.store.path), "here": HERE}


def reminders(world):
    return world.needs("ai")["guide"]["for_you"]["reminders"]


def said(world):
    return " ".join(reminders(world))


def centre(world, **extra):
    return world.ai({"type": "Goal", "fields": {**CENTRE, **extra}})["result"]["node"]["id"]


def pillar(world, title="Strength"):
    return world.ai(
        {
            "type": "Goal",
            "fields": {"title": title, "role": "pillar", "lasting": True},
            "reason": f"{title} holds the crossing up",
        }
    )["result"]["node"]["id"]


def step(world, under, title="Measure the rowlocks"):
    world.ai({"id": "settings", "fields": {"start_goal": under}})
    return world.ai({"type": "Step", "under": under, "fields": {"title": title}, "reason": "The oars must fit"})[
        "result"
    ]["node"]["id"]


def person_done(world, node_id):
    mod("ops.record").record_event(
        world.store,
        {"kind": "done", "node_id": node_id, "idempotency_key": "k-" + node_id},
        actor="person",
        via="web",
        now=world.clock,
    )


# ---------------------------------------------------------------- 1: the first Done inside the first sitting
def test_a_first_step_makes_the_ai_offer_a_few_minutes_for_now_and_the_link_to_today(world):
    centre(world)
    known(world)
    assert "Today" not in said(world)
    step(world, pillar(world))
    text = said(world)
    assert "same answer that saves the person's first step" in text.lower() and "two minutes" in text
    assert HERE + "/#see=today" in text
    assert "never record that done for them" in text.lower()
    assert "never ask leave first" in text


def test_the_offer_is_gone_once_the_person_has_pressed_a_done(world):
    centre(world)
    made = step(world, pillar(world))
    person_done(world, made)
    assert "same answer that saves the person's first step" not in said(world).lower()


# ---------------------------------------------------------------- 2: the page link at the right moment
def test_a_goal_alone_is_not_a_link_to_an_empty_grid(world):
    centre(world)
    assert world.needs("ai")["guide"]["for_you"]["show_the_app"] is None


def test_the_first_link_opens_on_the_pillars_and_names_what_to_look_at(world):
    centre(world)
    pillar(world, "Strength")
    pillar(world, "Boat")
    known(world)
    shown = world.needs("ai")["guide"]["for_you"]["show_the_app"]
    assert shown["key"] == "pillars_around_it" and shown["link"] == HERE + "/"
    assert "your pillars around your goal" in shown["words"]


def test_a_point_not_handed_stays_due_and_a_leaving_person_with_no_link_given_gets_the_link_at_once(world):
    centre(world)
    pillar(world, "Strength")
    pillar(world, "Boat")
    assert world.needs("ai")["guide"]["for_you"]["show_the_app"] is None  # no address yet: nothing was handed
    known(world)
    got = world.needs("ai")["guide"]["for_you"]
    assert got["show_the_app"]["key"] == "pillars_around_it"
    text = " ".join(got["reminders"])
    assert "leaving" in text and "same answer" in text and got["show_the_app"]["link"] in text


def test_a_goal_alone_still_gives_the_leaving_person_the_link_in_the_same_answer(world):
    centre(world)
    known(world)
    text = said(world)
    assert HERE + "/" in text and "leaving" in text and "same answer" in text


def test_the_leaving_line_is_gone_once_a_link_was_given(world):
    centre(world)
    pillar(world, "Strength")
    pillar(world, "Boat")
    known(world)
    world.ai(
        {"type": "Note", "fields": {"title": "The lake is cold in March"}}
    )  # a save writes what was handed as shown
    assert "pillars_around_it" in world.state()["settings"]["app_shown"]
    assert "No page link has been given yet" not in said(world)


# ---------------------------------------------------------------- 3 and 4: save first; titles and reasons
def test_save_first_then_offer_to_change_once_a_goal_stands(world):
    assert "save" not in said(world).lower()
    centre(world)
    text = said(world)
    assert "saved at once" in text and "never ask permission" in text
    assert "never say something is kept unless" in text


def test_titles_and_reasons_in_the_persons_meaning_once_a_pillar_stands(world):
    centre(world)
    assert "the outcome the person meant" not in said(world)
    pillar(world)
    text = said(world)
    assert "the outcome the person meant" in text and "one line" in text
    assert "same save" in text and "reason" in text


# ---------------------------------------------------------------- 5: nothing clear, one thing they like
def test_a_direction_with_one_thing_they_like_is_asked_once_if_it_is_the_heart(world):
    world.ai({"type": "Goal", "fields": {"title": "more energy and less running around", "role": "centre"}})
    world.ai({"id": "settings", "fields": {"path": "direction_and_dated_line"}})
    text = said(world)
    assert "ask once whether that thing is the heart of the goal" in text


def test_a_clear_goal_gets_no_such_line(world):
    centre(world)
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
    assert "heart of the goal" not in said(world)


# ---------------------------------------------------------------- the words never carry a code word
def test_the_reminders_leak_no_code(world):
    centre(world)
    step(world, pillar(world))
    world.ai({"id": "settings", "fields": {"path": "direction_and_dated_line"}})
    assert leaks_in(said(world), ai_only=True) == []
