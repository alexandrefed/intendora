"""A pillar with nothing under it carries the date it opens: the first weekly review, the same date the setup's closing words name. Nothing is stored; the day answer works it out.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_waiting_pillar_opens_on.py -q -p no:cacheprovider
"""

import datetime

from support_g_after_setup import D0, at, finished_world, moment_dates
from support_setup_end import add_pillar

from conftest import mod

KEY = "opens_on"
DAY = datetime.timedelta(days=1)
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def state_of(world, node_id, day):
    body = mod("ops.day").read_day(world.store, actor="person", via="web", day=day, now=at(day))
    found = [n for n in body["nodes"] if n["node_id"] == node_id]
    assert len(found) == 1, f"{node_id} is in {len(found)} states on {day}"
    return found[0]


def review_habit(world):
    rows = world.store.query("MATCH (h:Node:Habit {role: 'weekly_review'}) RETURN h.id AS id, properties(h) AS props")
    assert len(rows) == 1, rows
    return rows[0]


def test_a_waiting_pillar_says_its_opening_day(tmp_path):
    world = finished_world(tmp_path)
    waiting = add_pillar(world, "Garden")
    state = state_of(world, waiting, D0 + DAY)
    assert state["not_broken_down"] is True
    assert state[KEY] == moment_dates(world)["weekly_review_1"].isoformat()


def test_on_the_day_and_after(tmp_path):
    world = finished_world(tmp_path)
    waiting = add_pillar(world, "Garden")
    opens = moment_dates(world)["weekly_review_1"]
    on_the_day = state_of(world, waiting, opens)
    assert on_the_day[KEY] == opens.isoformat()
    after = state_of(world, waiting, opens + DAY)
    assert KEY not in after
    assert after["not_broken_down"] is True


def test_must_allow_twins(tmp_path):
    world = finished_world(tmp_path)
    start = world.state()["settings"]["start_goal"]
    assert KEY not in state_of(world, start, D0 + DAY)
    # a pillar with a Milestone under it is no longer waiting
    started = add_pillar(world, "Reading", broken=True)
    assert KEY not in state_of(world, started, D0 + DAY)
    waiting = add_pillar(world, "Garden")
    assert KEY in state_of(world, waiting, D0 + DAY)
    # no store without the day the setup finished
    world.store.query("MATCH (s:Settings {key:'settings'}) REMOVE s.setup_complete_on RETURN count(s) AS c")
    assert KEY not in state_of(world, waiting, D0 + DAY)


def test_without_a_weekly_review_habit_there_is_no_date(tmp_path):
    world = finished_world(tmp_path)
    waiting = add_pillar(world, "Garden")
    habit = review_habit(world)
    world.store.query("MATCH (h:Node {id: $id}) DETACH DELETE h RETURN count(h) AS c", {"id": habit["id"]})
    assert KEY not in state_of(world, waiting, D0 + DAY)


def test_same_day_as_the_closing_words(tmp_path):
    world = finished_world(tmp_path)
    waiting = add_pillar(world, "Garden")
    habit = review_habit(world)
    for weekday in WEEKDAYS:
        world.store.query(
            "MATCH (h:Node {id: $id}) SET h.schedule_weekdays = $w RETURN count(h) AS c",
            {"id": habit["id"], "w": [weekday]},
        )
        props = review_habit(world)["props"]
        wanted = mod("ops.setup_needs").first_review_on(
            props, D0 + datetime.timedelta(days=mod("ops.setup_needs").DAYS_ON["first_weekly_review"])
        )
        assert state_of(world, waiting, D0 + DAY)[KEY] == wanted.isoformat(), weekday


def test_the_ai_reads_it(tmp_path):
    world = finished_world(tmp_path)
    waiting = add_pillar(world, "Garden")
    opens = moment_dates(world)["weekly_review_1"]
    day = D0 + DAY
    body = mod("mcp.day_tools").read_day(world.store, world.caller("ai"), date=day.isoformat(), now=at(day))
    state = next(n for n in body["nodes"] if n["node_id"] == waiting)
    assert state[KEY] == opens.isoformat()
