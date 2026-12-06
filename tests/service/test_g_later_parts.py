"""Graph setup, lanes 3 and 5: the 16 later parts on the same `save` and the same next step. Written by the tester (g-tester); the builder never edits it.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_g_later_parts.py

A store whose setup finished on Saturday 28 November 2026 (`support_g_after_setup.finished_world`). For each of the 16 later parts of the served guide, at its moment:
  * `next` reaches the part (read from the field or node `next` asks for, through the guide's own `entity` and `stores`; no code is in `next`);
  * answering `next` through `save` alone runs the moment to its end, and every answer is stored as a field or a node;
  * the part is absent from `next` the day before its moment, never listed as missing;
  * the three effects happen: a successor takes its predecessor, obstacle plans are written, "start with fewer" asks a goal's Habits again.
Every must-offer has its must-not-offer beside it (the same store the day before). See `support_g_after_setup.py` for the moment rules, which are derived from the guide (`suggested_from`) and the brief (1.5, "All 23 parts").
"""

import datetime
import json

import pytest
from support_g_after_setup import (
    D0,
    LATER,
    MOMENT_OF,
    at,
    finished_world,
    moment_dates,
    parts_of,
    run_moment,
    the_guide_agrees_with_the_table_above,
)
from support_g_checks import Snap, strings_in
from support_g_world import NOT_YET_KNOWN, body_for

from conftest import mod

MOMENTS = sorted(set(MOMENT_OF.values()))


@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    """One finished store per moment, run to the end of that moment once; `before` is the same store the day before."""
    cache = {}

    def get(moment):
        if moment not in cache:
            tmp = tmp_path_factory.mktemp(moment)
            world = finished_world(tmp)
            day = moment_dates(world)[moment]
            before = []
            for back in (1,):
                world.clock = at(day - datetime.timedelta(days=back))
                nxt = world.needs("ai")["next"]
                before.append(parts_of(nxt, world) if nxt else [])
            done = run_moment(world, day)
            cache[moment] = (world, done, before[0], day)
        return cache[moment]

    yield get
    for world, *_ in cache.values():
        world.close()


def test_the_table_of_moments_agrees_with_the_guide():
    assert len(LATER) == 16, f"the guide has {len(LATER)} later parts, not 16"
    assert set(MOMENT_OF) == set(LATER)
    assert the_guide_agrees_with_the_table_above() == []


# ---------------------------------------------------------------- each part: offered at its moment, runs to its end, stored, absent before
@pytest.mark.parametrize("part", sorted(LATER))
def test_a_later_part_is_next_at_its_moment_and_not_the_day_before(runs, part):
    world, done, before, day = runs(MOMENT_OF[part])
    assert part in done.parts, f"on {day} `next` never reached {part!r}; it reached {done.parts}"
    assert part not in before, f"{part!r} is offered the day before its moment ({day - datetime.timedelta(days=1)})"


@pytest.mark.parametrize("part", sorted(LATER))
def test_a_later_parts_answers_are_stored_as_a_field_or_a_node(runs, part):
    world, done, before, day = runs(MOMENT_OF[part])
    mine = [(body, owners) for body, owners in done.answers if part in owners]
    assert mine, f"no answer of {part!r} was asked on {day}"
    snap = Snap.of(world.store)
    held = list(snap.strings()) + list(strings_in(world.state()["settings"]))
    for body, _ in mine:
        for name, value in (body.get("fields") or {}).items():
            if isinstance(value, str) and value != NOT_YET_KNOWN and len(value.split()) >= 3:
                assert any(value.strip() in s for s in held), (
                    f"the answer {value!r} ({name}) of {part!r} is stored nowhere"
                )
        if "type" in body:
            titles = [n.get("title") or n.get("text") for n in snap.nodes]
            assert (body["fields"].get("title") or body["fields"].get("text")) in titles, (
                f"the node {body} made for {part!r} is not stored"
            )


def test_after_the_whole_moment_nothing_is_left_to_answer(runs):
    for moment in MOMENTS:
        world, done, _, day = runs(moment)
        assert done.steps[-1]["next"] is None, f"on {day} the moment did not end"
        assert world.needs("ai")["finished"] is True


def test_no_answer_of_a_later_part_is_refused_and_no_code_is_in_what_next_says(runs):
    from support_g_world import QUESTION_ID

    for moment in MOMENTS:
        world, done, _, day = runs(moment)
        assert not QUESTION_ID.search(json.dumps(done.steps, default=str)), (
            moment,
            QUESTION_ID.search(json.dumps(done.steps, default=str)),
        )


# ---------------------------------------------------------------- the three effects
def test_effect_1_a_successor_goal_is_made_with_its_predecessor_and_a_reason(runs):
    world, done, _, day = runs(MOMENT_OF["after-this-goal"])
    goals = [n for n in Snap.of(world.store).nodes if n["type"] == "Goal"]
    successors = [g for g in goals if g.get("predecessor_id")]
    assert successors, f"on {day} 'after this goal' made no Goal with a `predecessor_id`"
    ids = {g["id"] for g in goals}
    assert all(g["predecessor_id"] in ids and g["predecessor_id"] != g["id"] for g in successors)
    assert all(g.get("role") != "centre" for g in successors), "a successor is never the centre"


def test_effect_1_beside_it_no_successor_exists_before_the_part(runs):
    world, done, _, day = runs(MOMENT_OF["morning-1"])
    assert not [n for n in Snap.of(world.store).nodes if n.get("predecessor_id")], (
        "a store at the first morning already holds a successor"
    )


def test_effect_2_obstacle_plans_are_written_and_shown_by_the_day(runs):
    world, done, _, day = runs(MOMENT_OF["cost-and-obstacles"])
    body = mod("ops.day").read_day(world.store, actor="person", via="web", day=day, now=at(day))
    assert body["header"]["obstacle_plans"], (
        "the obstacle plans answered in the first weekly review are not in the day's header"
    )


def test_effect_2_beside_it_the_day_before_has_no_plans_from_this_part(tmp_path):
    world = finished_world(tmp_path, name="plain")
    try:
        before = mod("ops.day").read_day(world.store, actor="person", via="web", day=D0, now=at(D0))["header"][
            "obstacle_plans"
        ]
        run_moment(world, moment_dates(world)["weekly_review_1"])
        after = mod("ops.day").read_day(world.store, actor="person", via="web", day=D0, now=at(D0))["header"][
            "obstacle_plans"
        ]
        assert len(after) > len(before), "the part wrote no obstacle plan: the effect cannot be told from nothing"
    finally:
        world.close()


def until_the_choice(world, day, max_calls=60):
    """Answer `next` through the first weekly review until the question that offers `start with fewer`; returns that NEEDS (nothing is answered on it)."""
    world.clock = at(day)
    for _ in range(max_calls):
        needs = world.needs("ai")
        nxt = needs["next"]
        assert nxt is not None, "the moment ended without offering `start with fewer`"
        if nxt.get("choices") and any("fewer" in str(c).lower() for c in nxt["choices"]):
            return needs
        world.ai(body_for(world, world.person, nxt["save"]))
    raise AssertionError("`start with fewer` was never offered")


def answer_the_choice(world, needs, wanted):
    choice = next(c for c in needs["next"]["choices"] if wanted(str(c).lower()))
    body = body_for(world, world.person, needs["next"]["save"])
    for name in body.get("fields", {}):
        body["fields"][name] = choice
    world.ai(body)
    return world.needs("ai")


def asks_a_habits_fields(needs):
    nxt = needs["next"]
    return bool(nxt) and (
        nxt["save"].get("type") == "Habit"
        or "Habit" in str(nxt["save"].get("under_type", ""))
        or nxt["save"].get("field") in habit_fields()
    )


def habit_fields():
    row = mod("model").SCHEMA["Habit"]
    return {f.name for f in row.fields} - {"title", "month_result"}


def test_effect_3_start_with_fewer_asks_a_goals_habits_again_and_keep_all_does_not(tmp_path):
    """6.7b's choice `start with fewer` clears the Habits part's answered mark for that goal, so `next` asks the Habits' own fields again; `keep all of these` leaves them answered."""
    results = {}
    for name, wanted in (("fewer", lambda c: "fewer" in c), ("all", lambda c: "fewer" not in c)):
        world = finished_world(tmp_path, name=name)
        try:
            needs = until_the_choice(world, moment_dates(world)["weekly_review_1"])
            results[name] = asks_a_habits_fields(answer_the_choice(world, needs, wanted))
        finally:
            world.close()
    assert results["fewer"] is True, "after `start with fewer` the goal's Habits questions are not asked again"
    assert results["all"] is False, (
        "after `keep all of these` the Habits questions came back: the effect cannot be told from nothing"
    )


# ---------------------------------------------------------------- G3 (his answer, 4 Dec): the advice line of rule 10 shows at the goals choice only
ADVICE = "Few at a time works better"


def advice_shown(tmp_path, rings, chosen_on=None):
    """Whether the first weekly review's `next` steps carry the advice line, with `rings` goals around the centre."""
    world = finished_world(tmp_path, name=f"advice-{rings}-{chosen_on}")
    try:
        state = world.state()["nodes"]
        centre = next(n["id"] for n in state if n["type"] == "Goal" and n.get("role") == "centre")
        for _ in range(rings - sum(1 for n in state if n["type"] == "Goal" and n.get("role") in ("ring", "basic"))):
            body = body_for(world, world.person, {"type": "Goal", "role": "ring"}, role="ring")
            body["reason"] = world.person.unique("it helps")
            world.ai(body)
        if chosen_on:
            world.page({"id": centre, "fields": {"goals_chosen_on": chosen_on}})
        done = run_moment(world, moment_dates(world)["weekly_review_1"])
        return ADVICE in json.dumps(done.steps, default=str)
    finally:
        world.close()


def test_g3_the_advice_line_shows_with_four_ring_goals_and_not_with_three_or_once_chosen(tmp_path):
    assert advice_shown(tmp_path, 4) is True, "four goals around the centre and the line is never shown"
    assert advice_shown(tmp_path, 3) is False, "the line shows with three goals"
    assert advice_shown(tmp_path, 4, chosen_on=D0.isoformat()) is False, "the line shows after the goals were chosen"
