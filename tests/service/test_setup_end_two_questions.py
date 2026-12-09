"""Lane A of 0.3.9, A-2: before it calls itself finished, the setup asks its last two questions.

Written by the tester before the build; no builder edits it. The two questions are the guide's own: 4.11 (`Break down another goal now, or go to
your grid?`, offered while a pillar is not broken down) and 8.5 (`When will you look at your grid tomorrow, and where?`, optional). Their words are read
from `content/sessions.json`, never typed here. Every setup is invented and runs through the app's own questions (`support_setup_end.sitting`).

Pinned: the offer comes once nothing required is left and lists every pillar still empty, one key each, and `Go to my grid`; a pick makes that pillar
the one being broken down; with nothing empty or the grid chosen, 8.5 comes next; answering it, in words or `Not yet known`, finishes the setup in that
save with the closing words; a setup with one pillar has no offer; an 8.5 answered earlier is not asked again; the day's header carries the words.
"""

import pytest
from support_g_world import NOT_YET_KNOWN, answer_next
from support_setup_end import TOMORROW_WORDS, sitting

from conftest import mod

ADDRESS = "https://phone.example.org"
OFFER_FIELD, FIRST_DAY_FIELD = "grid_chosen_on", "grid_time_and_place"
GO_TO_GRID = "Go to my grid"


def asked(qid):
    """One question of the guide, as the script holds it."""
    for part in mod("content").load_script()["sessions"]:
        for q in part["questions"]:
            if q["id"] == qid:
                return q
    raise AssertionError(f"the guide has no question {qid}")


def to_the_offer(tmp_path, *, pillars=2, name="graph"):
    """A setup driven until the next question saves `grid_chosen_on`. Fails, saying so, when the setup finishes without asking it."""
    made = sitting(tmp_path, pillars=pillars, name=name, stop_at=OFFER_FIELD, address=ADDRESS)
    needs = made.world.needs()
    assert made.stopped is not None, (
        f"the setup never asked the offer: it ended with finished={needs['finished']} and asked {made.asked}"
    )
    return made


def the_next(world):
    return world.needs("ai")["next"]


def the_pick(nxt, say):
    """The save behind the key whose words are `say`."""
    return next(a["save"] for a in nxt["alternatives"] if a["say"] == say)


def settings_of(world):
    return world.state()["settings"]


def wants_first_day_words(world, nxt):
    q = asked("8.5")
    assert nxt is not None and nxt["save"] == {"id": "settings", "field": FIRST_DAY_FIELD}, nxt
    assert q["why"] in nxt["say"] and q["text"] in nxt["say"], nxt["say"]
    assert nxt["not_yet_known"] is True


# ---------------------------------------------------------------- 10 the offer
def test_the_offer_comes_once_nothing_required_is_left_and_names_the_pillar_not_broken_down(tmp_path):
    made = to_the_offer(tmp_path)
    world, (first, second) = made.world, made.pillars
    needs = world.needs("ai")
    assert needs["finished"] is False and not settings_of(world).get("setup_complete_on")
    nxt, q = needs["next"], asked("4.11")
    assert nxt["save"] == {"id": "settings", "field": OFFER_FIELD}
    assert q["why"] in nxt["say"] and q["text"] in nxt["say"], nxt["say"]
    assert f"Not broken down yet: {second['title']}." in nxt["say"], nxt["say"]
    assert first["title"] not in nxt["say"].split("Not broken down yet:")[1], (
        "the pillar already broken down is not offered"
    )
    day = world.clock.date().isoformat()
    assert [(a["say"], a["save"]) for a in nxt["alternatives"]] == [
        (f"Break down {second['title']}", {"id": "settings", "fields": {"start_goal": second["id"]}}),
        (GO_TO_GRID, {"id": "settings", "fields": {OFFER_FIELD: day}}),
    ]
    assert nxt["ai_note"] == q["ai_note"]
    assert (
        nxt["kind"] == "text"
        and nxt["choices"] == [a["say"] for a in nxt["alternatives"]]
        and nxt["not_yet_known"] is False
    )


def test_with_three_pillars_each_one_not_broken_down_has_its_key(tmp_path):
    made = to_the_offer(tmp_path, pillars=3)
    _first, second, third = made.pillars
    nxt = the_next(made.world)
    assert f"Not broken down yet: {second['title']} and {third['title']}." in nxt["say"], nxt["say"]
    assert [a["say"] for a in nxt["alternatives"]] == [
        f"Break down {second['title']}",
        f"Break down {third['title']}",
        GO_TO_GRID,
    ]


# ---------------------------------------------------------------- 11 and 17 a pick
def test_picking_a_pillar_makes_it_the_one_being_broken_down_and_asks_about_it_not_the_closing_words(tmp_path):
    made = to_the_offer(tmp_path)
    world, (first, second) = made.world, made.pillars
    assert settings_of(world)["start_goal"] == first["id"]
    out = world.ai(the_pick(the_next(world), f"Break down {second['title']}"))
    assert settings_of(world)["start_goal"] == second["id"]
    assert "start" not in out["result"], (
        "a pick is judged on the settings as saved: the setup is not finished, so no closing words"
    )
    nxt = out["result"]["next"]
    block = next(p for p in mod("content").load_script()["sessions"] if p["id"] == "block")
    assert nxt["save"].get("under") == second["id"], nxt["save"]
    assert block["title"] in nxt["say"], nxt["say"]
    assert world.needs()["finished"] is False and not settings_of(world).get("setup_complete_on")


def test_going_to_the_grid_leaves_the_pillar_being_broken_down_as_it_was(tmp_path):
    made = to_the_offer(tmp_path)
    world, (first, _second) = made.world, made.pillars
    world.ai(the_pick(the_next(world), GO_TO_GRID))
    assert settings_of(world)["start_goal"] == first["id"]
    assert settings_of(world)[OFFER_FIELD] == world.clock.date().isoformat()


# ---------------------------------------------------------------- 12 breaking the pillar down to the end
def go_on_until_an_end_question(made, limit=200):
    """Answer `next` until it is the offer or the first-day question; return it."""
    world = made.world
    for _ in range(limit):
        nxt = the_next(world)
        assert nxt is not None, "the setup ended without asking the first-day question"
        if nxt["save"].get("field") in (OFFER_FIELD, FIRST_DAY_FIELD):
            return nxt
        answer_next(world, made.rng, made.person)
    raise AssertionError("the setup never reached an end question")


def test_with_no_pillar_left_empty_after_the_pick_the_offer_does_not_come_again_and_the_first_day_question_does(
    tmp_path,
):
    made = to_the_offer(tmp_path)
    world, (_first, second) = made.world, made.pillars
    world.ai(the_pick(the_next(world), f"Break down {second['title']}"))
    wants_first_day_words(world, go_on_until_an_end_question(made))


def test_with_a_third_pillar_still_empty_the_offer_comes_again_naming_only_it(tmp_path):
    """Derived from the script's note on 4.11: offered again after each goal broken down, until `Go to my grid`."""
    made = to_the_offer(tmp_path, pillars=3)
    world, (_first, second, third) = made.world, made.pillars
    world.ai(the_pick(the_next(world), f"Break down {second['title']}"))
    nxt = go_on_until_an_end_question(made)
    assert nxt["save"] == {"id": "settings", "field": OFFER_FIELD}, nxt["save"]
    assert (
        f"Not broken down yet: {third['title']}." in nxt["say"]
        and second["title"] not in nxt["say"].split("Not broken down yet:")[1]
    )
    assert [a["say"] for a in nxt["alternatives"]] == [f"Break down {third['title']}", GO_TO_GRID]


# ---------------------------------------------------------------- 13 the grid, then the first-day question
@pytest.mark.parametrize("words", [TOMORROW_WORDS, NOT_YET_KNOWN], ids=["in-words", "not-yet-known"])
def test_going_to_the_grid_leads_to_the_first_day_question_and_answering_it_finishes_the_setup_with_the_closing_words(
    tmp_path, words
):
    made = to_the_offer(tmp_path)
    world = made.world
    world.ai(the_pick(the_next(world), GO_TO_GRID))
    assert world.needs()["finished"] is False and not settings_of(world).get("setup_complete_on")
    wants_first_day_words(world, the_next(world))
    out = world.ai({"id": "settings", "fields": {FIRST_DAY_FIELD: words}})
    assert world.needs()["finished"] is True
    assert settings_of(world).get("setup_complete_on") == world.clock.date().isoformat(), "that save finished the setup"
    assert out["result"]["next"] is None
    said = out["result"]["start"]
    assert "Your setup is saved." in said and "Live now:" in said and "Waiting:" in said, said
    if words == NOT_YET_KNOWN:
        assert FIRST_DAY_FIELD in settings_of(world)["not_yet_known"]


# ---------------------------------------------------------------- 14 and 15 no offer, no second ask
def test_a_setup_with_one_pillar_goes_from_its_last_required_answer_to_the_first_day_question_with_no_offer(tmp_path):
    made = sitting(
        tmp_path, pillars=1, address=ADDRESS, stop_at=lambda save: save.get("field") in (OFFER_FIELD, FIRST_DAY_FIELD)
    )
    world = made.world
    assert made.stopped is not None, f"the setup finished without asking the first-day question: {made.asked}"
    assert OFFER_FIELD not in made.asked, "one pillar, broken down: nothing to offer"
    nxt = the_next(world)
    wants_first_day_words(world, nxt)
    needs = world.needs()
    assert needs["finished"] is False and needs["left"] == [] and not settings_of(world).get("setup_complete_on")
    out = world.ai({"id": "settings", "fields": {FIRST_DAY_FIELD: TOMORROW_WORDS}})
    assert settings_of(world).get("setup_complete_on") == world.clock.date().isoformat()
    assert "Your setup is saved." in out["result"]["start"]


def test_the_first_day_words_saved_earlier_on_the_page_are_not_asked_again_at_the_end(tmp_path):
    made = sitting(tmp_path, pillars=1, tomorrow_first=True, address=ADDRESS)
    world = made.world
    assert FIRST_DAY_FIELD not in made.asked, made.asked
    assert world.needs()["finished"] is True
    assert settings_of(world).get("setup_complete_on") == world.clock.date().isoformat()
    assert made.finishing["result"]["next"] is None and "Your setup is saved." in made.finishing["result"]["start"]
    assert settings_of(world)[FIRST_DAY_FIELD] == TOMORROW_WORDS


# ---------------------------------------------------------------- 16 the day's header carries the words
def tomorrow_in_the_header(world):
    return mod("ops.day").read_day(world.store, actor="person", via="web", now=world.clock)["header"]["setup"][
        "tomorrow"
    ]


def test_the_days_header_carries_the_words_saved_for_the_first_day_question(tmp_path):
    made = to_the_offer(tmp_path)
    world = made.world
    world.ai(the_pick(the_next(world), GO_TO_GRID))
    world.ai({"id": "settings", "fields": {FIRST_DAY_FIELD: TOMORROW_WORDS}})
    assert tomorrow_in_the_header(world) == TOMORROW_WORDS


def test_the_days_header_has_no_words_when_the_first_day_question_was_answered_not_yet_known(tmp_path):
    made = to_the_offer(tmp_path)
    world = made.world
    world.ai(the_pick(the_next(world), GO_TO_GRID))
    world.ai({"id": "settings", "fields": {FIRST_DAY_FIELD: NOT_YET_KNOWN}})
    assert tomorrow_in_the_header(world) is None
