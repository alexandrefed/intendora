"""GR35 to GR37 (release 0.3.3, part B): the pillar's kind, each item saved as its kind, the path as a question, and the w58 fixes."""

import json
import random

import pytest
from support_g_world import Person, World, answer_next, refusal_of
from test_k032_guide import CENTRE, at_the_start_question

from conftest import mod

LASTING = "lasting pillar"
FINISHING = "finishing pillar"


@pytest.fixture
def world(tmp_path):
    w = World.open(tmp_path / "setup")
    yield w
    w.close()


def a_pillar(world, title, **fields):
    out = world.ai(
        {"type": "Goal", "fields": {"title": title, "role": "pillar", **fields}, "reason": f"{title} helps the 50K"}
    )
    return out["result"]["node"]["id"]


def no_other_goals(world):
    none = next(a for a in world.needs("ai")["next"]["alternatives"] if a["say"] == "No other goals")
    world.ai(none["save"])


def centre_with_path(world):
    centre = world.ai({"type": "Goal", "fields": CENTRE})["result"]["node"]["id"]
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
    world.ai({"id": centre, "fields": {"told_as": "My own words"}})
    return centre


# ---------------------------------------------------------------- pillar kind (GR35, GR37)
def test_a_pillar_is_saved_lasting_or_finishing_and_the_words_say_which(world):
    centre_with_path(world)
    lasting = a_pillar(world, "Endurance base", lasting=True)
    finishing = a_pillar(world, "Validate the product", lasting=False)
    assert world.node(lasting)["lasting"] is True and world.node(finishing)["lasting"] is False
    saved = world.ai({"id": lasting, "fields": {"title": "Endurance base"}})["result"]["saved"]
    assert LASTING in saved and FINISHING not in saved


def test_the_pillar_kind_can_be_said_in_the_plain_words(world):
    centre_with_path(world)
    pillar = a_pillar(world, "Validate the product")
    world.ai({"id": pillar, "fields": {"lasting": FINISHING}})
    assert world.node(pillar)["lasting"] is False
    world.ai({"id": pillar, "fields": {"lasting": LASTING}})
    assert world.node(pillar)["lasting"] is True


def test_the_kind_of_a_pillar_is_asked_when_it_is_missing_and_the_page_shows_the_two_names(world):
    centre_with_path(world)
    world.ai({"id": "settings", "fields": {"path_kept_on": "2026-12-07"}})
    pillar = a_pillar(world, "Endurance base")
    no_other_goals(world)
    nxt = world.needs("ai")["next"]
    assert nxt["save"] == {"id": pillar, "field": "lasting"}, nxt
    assert nxt["choices"] == [LASTING, FINISHING]
    assert world.needs("page")["next"] == nxt


def test_a_finishing_pillar_is_asked_its_test_of_done_and_a_lasting_one_never(world):
    centre_with_path(world)
    world.ai({"id": "settings", "fields": {"path_kept_on": "2026-12-07"}})
    lasting = a_pillar(world, "Endurance base", lasting=True)
    finishing = a_pillar(world, "Validate the product", lasting=False)
    no_other_goals(world)
    nxt = world.needs("ai")["next"]
    assert nxt["save"] == {"id": finishing, "field": "test_of_done"}, nxt
    world.ai({"id": finishing, "fields": {"test_of_done": "Ten testers pay for it"}})
    assert world.node(finishing)["test_of_done"] == "Ten testers pay for it"
    asked = [world.needs("ai")["next"]["save"]]
    assert lasting not in [s.get("id") for s in asked if s.get("field") == "test_of_done"]


def test_a_lasting_pillar_refuses_a_test_of_done_and_a_date_and_a_finishing_one_may_hold_them(world):
    centre_with_path(world)
    lasting = a_pillar(world, "Endurance base", lasting=True)
    finishing = a_pillar(world, "Validate the product", lasting=False)
    refused = refusal_of(world.ai, {"id": lasting, "fields": {"test_of_done": "I am strong"}})
    assert "finishing pillar" in refused.message + str(refused.detail)
    refusal_of(world.ai, {"id": lasting, "fields": {"target_date": "2027-05"}})
    world.ai(
        {"id": finishing, "fields": {"target_date": "2027-05"}}
    )  # merged rule: only a lasting pillar refuses a date
    refusal_of(world.ai, {"id": finishing, "fields": {"lasting": True, "test_of_done": "x"}})


def test_only_a_pillar_has_a_kind_and_the_refusal_is_in_plain_words(world):
    centre = centre_with_path(world)
    refused = refusal_of(world.ai, {"id": centre, "fields": {"lasting": True}})
    words = refused.message + str(refused.detail)
    assert "Only a pillar" in words
    assert not any(w in words.lower() for w in (" field", "tool", "stuck"))


def test_a_finishing_pillar_made_with_its_test_keeps_the_test(world):
    centre_with_path(world)
    pillar = a_pillar(world, "Validate the product", lasting=False, test_of_done="Ten testers pay for it")
    assert world.node(pillar)["test_of_done"] == "Ten testers pay for it"


# ---------------------------------------------------------------- a milestone's daily number
def test_a_milestone_takes_a_daily_number_of_one_or_more(world):
    centre_with_path(world)
    pillar = a_pillar(world, "Endurance base", lasting=True)
    world.ai({"id": "settings", "fields": {"start_goal": pillar}})
    out = world.ai(
        {
            "type": "Milestone",
            "under": pillar,
            "fields": {
                "title": "Ship the beta",
                "target_date": "2027-03",
                "test_of_done": "20 testers",
                "daily_target": 2,
            },
        }
    )
    assert world.node(out["result"]["node"]["id"])["daily_target"] == 2
    refusal_of(
        world.ai,
        {
            "type": "Milestone",
            "under": pillar,
            "fields": {"title": "Zero", "target_date": "2027-04", "test_of_done": "x", "daily_target": 0},
        },
    )


# ---------------------------------------------------------------- the path as a question (GR37)
def test_the_path_is_a_question_asked_once_to_keep_or_change(world):
    centre_with_path(world)
    needs = world.needs("ai")
    nxt = needs["next"]
    assert nxt["save"] == {"id": "settings", "field": "path_kept_on"}
    assert "The setup took this path because you named one clear goal" in nxt["say"]
    assert nxt["say"].endswith("keep it or change it?")
    says = [a["say"] for a in nxt["alternatives"]]
    assert says[0] == "Keep it" and len(says) == 4 and all(s.startswith("Change it: ") for s in says[1:])
    assert world.needs("page")["next"]["say"] == nxt["say"]  # the page and the AI read the same words
    world.ai(nxt["alternatives"][0]["save"])
    assert "The setup took this path" not in world.needs("ai")["next"]["say"]
    assert "path" not in world.needs("ai")["next"]["save"].get("field", "")


def test_changing_the_path_asks_the_question_again_for_the_new_path(world):
    centre_with_path(world)
    change = next(a for a in world.needs("ai")["next"]["alternatives"] if a["say"].startswith("Change it"))
    world.ai(change["save"])
    nxt = world.needs("ai")["next"]
    assert nxt["save"]["field"] == "path_kept_on" and "The setup took this path because" in nxt["say"]


def test_the_path_line_no_longer_leads_the_next_question(world):
    centre_with_path(world)
    world.ai(world.needs("ai")["next"]["alternatives"][0]["save"])
    assert not world.needs("ai")["next"]["say"].startswith("You have a goal")
    assert not world.state()["settings"].get("path_said_on")


# ---------------------------------------------------------------- each item as its kind, with its reason (GR35, GR36)
def test_each_listed_thing_is_saved_as_its_kind_with_its_reason(world):
    pillars = at_the_start_question(world)
    first = next(iter(pillars))
    world.ai({"id": "settings", "fields": {"start_goal": first}})
    habit = world.ai(
        {"type": "Habit", "under": first, "fields": {"title": "Run three times a week"}, "reason": "It keeps me fit"}
    )
    mile = world.ai(
        {
            "type": "Milestone",
            "under": first,
            "fields": {"title": "Ship the beta", "target_date": "2027-03", "test_of_done": "20 testers"},
            "reason": "Testers show it works",
        }
    )["result"]["node"]["id"]
    step = world.ai(
        {
            "type": "Step",
            "under": mile,
            "fields": {"title": "Make a list of 20 people", "due_date": "Not yet known"},
            "reason": "It starts the beta",
        }
    )
    quest = world.ai(
        {
            "type": "Quest",
            "under": first,
            "fields": {"title": "Three weeks of mornings", "result": "A habit of mornings"},
            "reason": "It builds the habit",
        }
    )
    assert [o["result"]["node"]["type"] for o in (habit, step, quest)] == ["Habit", "Step", "Quest"]
    assert "Not yet known" not in json.dumps(world.node(step["result"]["node"]["id"]).get("due_date"))


# ---------------------------------------------------------------- w58
def test_an_answer_is_never_saved_with_a_label_in_front(world):
    centre_with_path(world)
    refused = refusal_of(world.ai, {"type": "Note", "fields": {"title": "Not yet known (date for a landing page)"}})
    assert "no label" in refused.message
    world.ai({"type": "Note", "fields": {"title": "Not yet known."}})


@pytest.mark.parametrize(
    ("address", "phone"),
    [("https://intendora.example.org", True), ("http://localhost:8858", False), ("http://127.0.0.1:8858", False)],
)
def test_a_local_address_is_said_to_open_only_on_this_computer(address, phone):
    words = " ".join(mod("ops.setup_needs")._closing({}, "2026-12-07", address, {}))
    assert (f"Open {address} on your phone" in words) is phone
    assert ("opens only on this computer, not on a phone" in words) is not phone


def test_no_refusal_speaks_of_how_intendora_works_inside(world):
    centre_with_path(world)
    refused = refusal_of(world.ai, {"type": "Habit", "under": "g-1", "fields": {"stray": "x"}})
    words = (refused.message + " " + str(getattr(refused, "detail", ""))).lower()
    assert "has no field" not in words and "tool" not in words and "stuck" not in words


@pytest.mark.parametrize("path", ["no_goal", "many_goals", "one_goal", "direction"])
def test_the_walk_asks_every_pillar_its_kind_and_a_finishing_one_its_test(tmp_path, path):
    w = World.open(tmp_path / f"walk-{path}")
    rng, person = random.Random(f"k033b-{path}"), Person(random.Random(f"k033b-{path}"), path)
    asked = []
    try:
        for _ in range(300):
            needs = w.needs("ai")
            if needs["finished"] or needs["next"] is None:
                break
            asked.append(needs["next"]["save"])
            answer_next(w, rng, person)
        nodes = w.state()["nodes"]
    finally:
        w.close()
    pillars = [n for n in nodes if n["type"] == "Goal" and n.get("role") == "pillar"]
    assert pillars and all("lasting" in n for n in pillars)
    for n in pillars:
        if n["lasting"] is False:
            assert n.get("test_of_done"), n
        else:
            assert "test_of_done" not in n, n
    assert not [s for s in asked if s.get("field") == "target_date" and s.get("id") in {n["id"] for n in pillars}]


def test_a_note_saying_not_yet_known_answers_a_later_steps_date_and_closes_the_question(world):
    first = next(iter(at_the_start_question(world)))
    world.ai({"id": "settings", "fields": {"start_goal": first}})
    milestone = world.ai(
        {
            "type": "Milestone",
            "under": first,
            "fields": {"title": "Ship the beta", "target_date": "2027-03", "test_of_done": "20 testers"},
            "reason": "It shows it works",
        }
    )["result"]["node"]["id"]
    step = world.ai(
        {"type": "Step", "under": milestone, "fields": {"title": "Make a list"}, "reason": "It starts the beta"}
    )["result"]["node"]["id"]
    assert world.needs("ai")["next"]["save"] == {
        "id": "settings",
        "field": "daily_time",
    }  # the time a day can give is asked where the steps are sized
    world.ai({"id": "settings", "fields": {"daily_time": "Not yet known"}})
    assert world.needs("ai")["next"]["save"] == {"id": step, "field": "due_date"}
    world.ai({"type": "Note", "fields": {"title": "Not yet known."}})
    assert world.node(step)["not_yet_known"] == ["due_date"]
    assert world.needs("ai")["next"]["save"] != {"id": step, "field": "due_date"}
