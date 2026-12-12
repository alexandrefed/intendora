"""The saves accept what the AI is told: a reason sent as a field, the person's own sentence on a Habit, "Not yet known" for a Habit's days and for the weekly review day.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_saves_take_what_the_ai_is_told.py -q -p no:cacheprovider

Invented words only. The questions and the saves are read from the served `next`, never typed.
"""

import random
from datetime import datetime

from support_g_checks import Snap
from support_g_world import NOT_YET_KNOWN, TZ, Person, answer_next, refusal_of

from conftest import mod

TUESDAY = datetime(2026, 12, 8, 10, 0, tzinfo=TZ)
THURSDAY = datetime(2026, 12, 10, 10, 0, tzinfo=TZ)
SUNDAY = datetime(2026, 12, 13, 10, 0, tzinfo=TZ)

CENTRE = {
    "type": "Goal",
    "fields": {
        "title": "Row across the lake",
        "role": "centre",
        "target_date": "2027-12-31",
        "test_of_done": "I land on the far shore",
    },
}
PILLAR = {"type": "Goal", "fields": {"title": "Stronger arms", "role": "pillar", "lasting": True}}
WAITING_PILLAR = {"type": "Goal", "fields": {"title": "A sturdy boat", "role": "pillar", "lasting": True}}


def made(out):
    assert out["ok"] is True, out
    return out["result"]["node"]["id"]


def start(world):
    centre = made(world.ai(CENTRE))
    world.ai({"id": centre, "fields": {"told_as": "I want to row across the lake"}})
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
    world.ai({"id": "settings", "fields": {"path_kept_on": world.clock.date().isoformat()}})
    return centre


def live_reason(world, node_id):
    links = [
        k
        for k in Snap.of(world.store).links
        if k["kind"] == "SUPPORTS" and k["from"] == node_id and not k.get("ended_at")
    ]
    assert len(links) == 1, links
    return links[0]["reason"]


def a_pillar_with_a_milestone(world):
    """A pillar with its reason and a Milestone under it, so what sits under it is live."""
    pillar = made(world.ai({**PILLAR, "reason": "Rowing is done with the arms"}))
    world.ai(
        {
            "type": "Milestone",
            "under": pillar,
            "fields": {
                "title": "Pull a heavy oar",
                "target_date": "2027-02-07",
                "test_of_done": "The oar moves a full minute",
            },
            "reason": "A heavy oar is the first test",
        }
    )
    return pillar


def a_habit_asking_its_days(world, pillar):
    """A Habit under the pillar with everything but its days; the served `next` is its days question. Returns the Habit and that `next`."""
    habit = made(
        world.ai(
            {
                "type": "Habit",
                "under": pillar,
                "fields": {
                    "title": "Lift the oar over the head",
                    "minimum": "One lift",
                    "when_where": "In the shed at seven",
                },
                "reason": "It keeps the arms warm",
            }
        )
    )
    rng = random.Random("days")
    person = Person(rng, "one_goal")
    person.kinds = False
    for _ in range(40):  # the questions in front of it are answered as the invented person would
        nxt = world.needs()["next"]
        if nxt["save"] == {"id": habit, "field": "schedule"}:
            break
        answer_next(world, rng, person)
    assert nxt["save"] == {"id": habit, "field": "schedule"}, nxt["save"]
    return habit, nxt


def a_day(world, when, habit):
    states = mod("ops.day").read_day(world.store, actor="person", via="web", day=when.date(), now=when)["nodes"]
    return next(s for s in states if s["node_id"] == habit)


def a_done(world, habit, when, key):
    out = mod("ops.record").record_event(
        world.store,
        {"kind": "done", "node_id": habit, "idempotency_key": key},
        actor="person",
        via="web",
        now=when,
    )
    assert out["ok"] is True, out


# ---------------------------------------------------------------- 1: a reason sent as a field is the reason
def test_a_reason_sent_as_a_field_is_the_reason_of_a_pillar(world):
    centre = start(world)
    pillar = made(world.ai(WAITING_PILLAR))
    asked = world.needs()["next"]
    assert asked["save"] == {"id": pillar, "field": "reason"}, asked["save"]
    out = world.ai({**asked["save"], "value": "A sturdy boat is what carries me across"})
    assert out["ok"] is True, out
    assert live_reason(world, pillar) == "A sturdy boat is what carries me across"
    assert centre


def test_a_reason_sent_as_a_field_is_the_reason_of_an_item(world):
    start(world)
    pillar = a_pillar_with_a_milestone(world)
    item = made(
        world.ai({"type": "Step", "under": pillar, "fields": {"title": "Wax the oar handle"}})
    )  # saved without its reason: it waits for it
    asked = world.needs()["next"]
    assert asked["save"] == {"id": item, "field": "reason"}, asked["save"]
    out = world.ai({**asked["save"], "value": "A waxed handle does not blister"})
    assert out["ok"] is True, out
    assert live_reason(world, item) == "A waxed handle does not blister"


def test_a_body_reason_of_its_own_wins(world):
    start(world)
    pillar = made(world.ai(WAITING_PILLAR))
    out = world.ai({"id": pillar, "reason": "A", "field": "reason", "value": "B"})
    assert out["ok"] is True, out
    assert live_reason(world, pillar) == "A"


# ---------------------------------------------------------------- 2: the person's own sentence is kept on a Habit
def test_the_persons_own_sentence_is_kept_on_a_habit(world):
    start(world)
    pillar = a_pillar_with_a_milestone(world)
    out = world.ai(
        {
            "type": "Habit",
            "under": pillar,
            "fields": {
                "title": "Row on the pond",
                "how_often_said": "a few times, when the weather is kind",
                "days_said": "whichever mornings are calm",
            },
            "reason": "The pond is where the arms learn",
        }
    )
    habit = made(out)
    held = world.node(habit)
    assert held["how_often_said"] == "a few times, when the weather is kind"
    assert held["days_said"] == "whichever mornings are calm"


def test_a_field_called_said_is_still_refused(world):
    start(world)
    pillar = a_pillar_with_a_milestone(world)
    body = {
        "type": "Habit",
        "under": pillar,
        "fields": {"title": "Row on the pond", "said": "a few times"},
        "reason": "The pond is where the arms learn",
    }
    assert refusal_of(world.ai, body).rule == "an_unknown_field_is_refused"


# ---------------------------------------------------------------- 3: "Not yet known" for a Habit's days
def test_days_not_yet_known_counts_once_a_week_any_day(world):
    start(world)
    pillar = a_pillar_with_a_milestone(world)
    habit, asked = a_habit_asking_its_days(world, pillar)
    out = world.ai({**asked["save"], "value": NOT_YET_KNOWN})
    assert out["ok"] is True, out
    assert "schedule" in world.node(habit)["not_yet_known"]
    assert a_day(world, TUESDAY, habit)["target"] > 0
    assert a_day(world, SUNDAY, habit)["target"] > 0
    a_done(world, habit, TUESDAY, "one-done-on-tuesday")
    assert a_day(world, THURSDAY, habit)["target"] == 0


def test_no_days_and_no_unknown_still_rests(world):
    start(world)
    pillar = a_pillar_with_a_milestone(world)
    habit, _asked = a_habit_asking_its_days(world, pillar)
    assert a_day(world, TUESDAY, habit)["target"] == 0
    assert a_day(world, SUNDAY, habit)["target"] == 0


def test_real_weekdays_unchanged(world):
    start(world)
    pillar = a_pillar_with_a_milestone(world)
    habit, asked = a_habit_asking_its_days(world, pillar)
    out = world.ai({**asked["save"], "value": ["tuesday", "friday"]})
    assert out["ok"] is True, out
    assert a_day(world, TUESDAY, habit)["target"] > 0
    assert a_day(world, THURSDAY, habit)["target"] == 0
    assert a_day(world, SUNDAY, habit)["target"] == 0


# ---------------------------------------------------------------- 4: "Not yet known" for the weekly review day
def review_habits(world):
    return [
        n
        for n in world.state()["nodes"]
        if n["type"] == "Habit" and n.get("role") in ("weekly_review", "monthly_revision")
    ]


def test_review_day_not_yet_known_is_accepted_and_makes_no_review_habit(world):
    start(world)
    a_pillar_with_a_milestone(world)
    out = world.ai({"id": "settings", "field": "review_weekday", "value": "Not yet known"})
    assert out["ok"] is True, out
    assert "review_weekday" in world.state()["settings"]["not_yet_known"]
    assert review_habits(world) == []
    out = world.ai({"id": "settings", "field": "review_weekday", "value": "sunday"})
    assert out["ok"] is True, out
    assert "review_weekday" not in (world.state()["settings"].get("not_yet_known") or [])
    weekly = [h for h in review_habits(world) if h["role"] == "weekly_review"]
    assert len(weekly) == 1
    assert weekly[0]["schedule_weekdays"] == ["sunday"]


def test_review_day_words_still_refused(world):
    start(world)
    refused = refusal_of(world.ai, {"id": "settings", "field": "review_weekday", "value": "someday"})
    assert (
        "review_weekday" in (refused.detail if isinstance(refused.detail, str) else str(refused.detail))
        or "review_weekday" in refused.message
    )
