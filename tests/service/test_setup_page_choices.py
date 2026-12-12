"""A person on the page answers the worst-day question by picking among their own Habits and the days of a Habit by picking days, and every refusal the page shows is written for a person.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_setup_page_choices.py -q -p no:cacheprovider
"""

import pytest
from support_g_world import refusal_of
from support_setup_end import sitting


def next_of(world, who="page"):
    return world.needs(who)["next"]


@pytest.fixture
def at_worst_day(tmp_path):
    made = sitting(tmp_path, pillars=1, name="worst", stop_at="worst_day")
    assert made.stopped is not None, made.asked
    yield made.world
    made.world.close()


def test_the_worst_day_question_offers_the_persons_habits_by_their_words_and_not_yet_known(at_worst_day):
    nxt = next_of(at_worst_day)
    habits = [n["title"] for n in at_worst_day.state()["nodes"] if n["type"] == "Habit" and not n.get("role")]
    assert nxt["kind"] == "list" and nxt["choices"] == habits and nxt["not_yet_known"] is True


def test_the_words_the_page_sends_become_the_habits_of_the_list(at_worst_day):
    habits = [n for n in at_worst_day.state()["nodes"] if n["type"] == "Habit" and not n.get("role")]
    at_worst_day.page({"id": "settings", "fields": {"worst_day": [habits[0]["title"]]}})
    assert at_worst_day.state()["settings"]["worst_day"] == [habits[0]["id"]]


def test_a_wrong_answer_is_refused_in_a_persons_words_on_the_page_and_in_the_ais_words_for_an_ai(at_worst_day):
    page = refusal_of(at_worst_day.page, {"id": "settings", "fields": {"worst_day": "everything"}})
    text = page.message
    assert "by id" not in text and "the person" not in text and text.startswith("That does not fit")
    ai = refusal_of(at_worst_day.ai, {"id": "settings", "fields": {"worst_day": "everything"}})
    assert "Ask for" in ai.message


@pytest.fixture
def at_days(tmp_path):
    made = sitting(tmp_path, pillars=1, name="days", stop_at="schedule")
    assert made.stopped is not None, made.asked
    yield made
    made.world.close()


def test_the_days_of_a_habit_are_picked_on_the_day_tiles(at_days):
    nxt = next_of(at_days.world)
    assert nxt["kind"] == "weekdays" and "monday" in nxt["choices"] and "daily" in nxt["choices"]
    assert "once a week" in nxt["choices"] and nxt["not_yet_known"] is True


def test_picked_days_and_the_daily_tile_are_saved(at_days):
    nxt = at_days.stopped
    at_days.world.page({"id": nxt["save"]["id"], "fields": {"schedule": ["monday", "thursday"]}})
    assert at_days.world.node(nxt["save"]["id"])["schedule_weekdays"] == ["monday", "thursday"]
    at_days.world.page({"id": nxt["save"]["id"], "fields": {"schedule": ["tuesday", "daily"]}})
    assert at_days.world.node(nxt["save"]["id"])["schedule_kind"] == "daily"


def test_a_refusal_worded_for_an_ai_has_a_persons_sentence_on_the_page():
    from conftest import mod

    save = mod("ops.setup_save")
    refused = mod("ops").Refused(
        "a_title_is_a_few_whole_words", "A title is a few whole words ... fields.title_original.", "fields.title"
    )
    assert save._for_the_person(refused) == save.PERSON_SENTENCES["a_title_is_a_few_whole_words"]
    assert "fields." not in save._for_the_person(refused) and "the person" not in " ".join(
        save.PERSON_SENTENCES.values()
    )
    unlisted = mod("ops").Refused("some_other_rule", "Its own words.", "x")
    assert save._for_the_person(unlisted) == "Its own words."


def test_the_once_a_week_tile_is_saved_as_one_a_week(at_days):
    nxt = at_days.stopped
    at_days.world.page({"id": nxt["save"]["id"], "fields": {"schedule": ["once a week"]}})
    assert at_days.world.node(nxt["save"]["id"])["schedule_kind"] == "weekly"
