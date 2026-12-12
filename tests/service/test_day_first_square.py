"""The day's first square: a dated step comes before an undated one, and the day says why. Written by the tester; the builder never edits tests/.

Contract (derived from the decisions on the day's first square):
    The square marked `suggested_next` is the open placed square, not waiting behind another, with the lowest `day_order`; the order is
    `(priority, a date due within seven days or already passed (soonest first), picked, any later date, rank, position, id)`: priority still
    comes first; a Step dated within the week comes before the order the person picked; a Step dated further out goes by its pick like an
    undated one and its date only breaks ties (`due` is the date as `YYYY-MM-DD` text, so the earlier date comes first). Only Steps on the grid's squares are judged: a Milestone
    is never "dated" by the steps of its own, and a Milestone's own steps keep their planned order.
    `first_because` is a key of the chosen square's state, present only when true and only on that square:
        {"why": "picked", "order": <its picked>}   when the Step has `picked` and no other open square of its priority holds a lower one
        {"why": "due", "date": "<YYYY-MM-DD>"}     otherwise, when it is a Step with a real due date
    otherwise the key is absent (not None): no square of the day carries it.
Tests 1 to 5 hold with the dated rule alone. Tests whose names say `picked` need the order the person picked (the setup writes `picked` on a Step
when it first gets a real date, 1 first).
A test marked "guard" passes before the change too: it pins what must not move.
"""

import copy
import datetime
from zoneinfo import ZoneInfo

import pytest

from conftest import mini_grid, mod

TZ = ZoneInfo("Europe/Lisbon")
LOADED_AT = datetime.datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
# Read a week on, so the dates these tests pin are today's or past: a Step dated after the day is `later` and never raised (test_today_lists_only_today.py).
NOW = datetime.datetime(2026, 12, 14, 10, 0, tzinfo=TZ)
PRIORITY_ORDER = {"iu": 0, "i": 1, "u": 2, "n": 3}
LATE = 10**9


def step(node_id, *, rank, position, important=False, due=None, under="g-a"):
    """(node, link) of a Step placed on a square of the pillar `under`, with its rank and position."""
    node = {"id": node_id, "type": "Step", "title": node_id, "important": important, "urgent": False, "owner": "person"}
    if due:
        node["due_date"] = due
    link = {
        "type": "SUPPORTS",
        "from": node_id,
        "to": under,
        "reason": f"{node_id} helps",
        "position": position,
        "rank": rank,
    }
    return node, link


def world_grid(*steps, extra_nodes=(), extra_links=()):
    """`mini_grid()` without its two Habits (so the Steps below decide the day), plus the given placed Steps."""
    data = copy.deepcopy(mini_grid())
    data["nodes"] = [n for n in data["nodes"] if n["id"] not in ("h-a", "h-b")]
    data["links"] = [lk for lk in data["links"] if lk.get("from") not in ("h-a", "h-b")]
    data["settings"]["worst_day"] = []
    for node, link in steps:
        data["nodes"].append(node)
        data["links"].append(link)
    data["nodes"] += list(extra_nodes)
    data["links"] += list(extra_links)
    return data


@pytest.fixture
def opened(tmp_path):
    made = []

    def open_it(data, name="s"):
        store = mod("store").open_store(str(tmp_path / name))
        mod("loader").load_grid(store, data, now=LOADED_AT)
        made.append(store)
        return store

    yield open_it
    for store in made:
        store.close()


def on(day):
    """A morning of December 2026. A one-off Step dated before yesterday is off Today, so each test reads on the day its dates are about."""
    return datetime.datetime(2026, 12, day, 10, 0, tzinfo=TZ)


def day_of(store, now=NOW):
    return {n["node_id"]: n for n in mod("ops.day").read_day(store, now=now)["nodes"]}


def next_of(states):
    """The one square marked `suggested_next`."""
    marked = [i for i, s in states.items() if s.get("suggested_next")]
    assert len(marked) == 1, f"exactly one square is next, found {marked}"
    return marked[0]


def because_of(states):
    """Every square that carries `first_because`, with its value."""
    return {i: s["first_because"] for i, s in states.items() if "first_because" in s}


# ---------------------------------------------------------------- 1. a dated step before an undated one
def test_a_dated_step_comes_before_an_undated_one_of_the_same_priority_and_says_why(opened):
    # the undated Step has the better rank, so only its date puts the other one first
    data = world_grid(
        step("s-undated", rank=1, position=4, important=True),
        step("s-dated", rank=2, position=5, important=True, due="2026-12-12"),
    )
    states = day_of(opened(data), on(12))
    assert next_of(states) == "s-dated"
    assert states["s-dated"]["first_because"] == {"why": "due", "date": "2026-12-12"}
    assert "first_because" not in states["s-undated"], "the Step that is not first says why it is first"
    assert not states["s-undated"].get("suggested_next")
    assert because_of(states) == {"s-dated": {"why": "due", "date": "2026-12-12"}}, "another square says why"


def test_with_no_step_dated_the_lower_rank_is_next_and_no_square_says_why(
    opened,
):  # guard, and the must-allow twin of the test above
    data = world_grid(
        step("t-one", rank=1, position=4, important=True),
        step("t-two", rank=2, position=5, important=True),
    )
    states = day_of(opened(data))
    assert next_of(states) == "t-one"
    assert because_of(states) == {}, "a day with no dated step gave a reason for its first square"
    assert all(s.get("first_because") is None for s in states.values())


# ---------------------------------------------------------------- 2. two dated steps
def test_of_two_dated_steps_the_earlier_date_comes_first_in_the_day(opened):
    # both are dated after the day (a Step off Today two mornings after its date, and one dated today, cannot both be listed with two dates)
    data = world_grid(
        step("s-later", rank=1, position=4, important=True, due="2026-12-14"),
        step("s-sooner", rank=2, position=5, important=True, due="2026-12-10"),
    )
    states = day_of(opened(data), on(9))
    assert states["s-sooner"]["day_order"] < states["s-later"]["day_order"]
    assert states["s-sooner"]["later"] is True and states["s-later"]["later"] is True


def test_of_two_dated_steps_with_the_same_date_the_rank_decides(
    opened,
):  # guard, derived: the key goes on to rank after the date
    data = world_grid(
        step("s-second", rank=2, position=4, important=True, due="2026-12-10"),
        step("s-first", rank=1, position=5, important=True, due="2026-12-10"),
    )
    assert next_of(day_of(opened(data), on(11))) == "s-first"


# ---------------------------------------------------------------- 3. priority still wins
def test_priority_still_comes_first_and_the_important_one_has_no_reason_to_give(opened):  # guard
    data = world_grid(
        step("s-dated", rank=1, position=4, due="2026-12-09"),  # neither important nor urgent
        step("s-important", rank=2, position=5, important=True),  # undated
    )
    states = day_of(opened(data), on(10))
    assert states["s-important"]["day_order"] < states["s-dated"]["day_order"], "priority still orders the day"
    assert next_of(states) == "s-dated", "Today lists the Step dated today or earlier; the undated one waits"
    assert states["s-important"]["held"] is True


def test_at_equal_priority_a_date_beats_a_better_rank(opened):  # the twin: a dated one still wins at equal priority
    data = world_grid(
        step("s-undated", rank=1, position=4, important=True),
        step("s-dated", rank=2, position=5, important=True, due="2026-12-09"),
    )
    assert next_of(day_of(opened(data), on(10))) == "s-dated"


# ---------------------------------------------------------------- 4. a Milestone is never dated by its own steps
def test_a_milestone_whose_next_step_is_dated_does_not_count_as_dated(opened):  # guard
    own_step, own_link = step("s-in-milestone", rank=1, position=2, due="2026-12-08", under="m-a")
    data = world_grid(
        step("s-plain", rank=0, position=4),  # undated, of the same priority as the Milestone and better ranked
        extra_nodes=[own_step],
        extra_links=[{**own_link, "rank": 1}],
    )
    states = day_of(opened(data))
    assert next_of(states) == "s-plain", "a Milestone was put first because a step of its own is dated"
    assert because_of(states) == {}, "a square says why it is first: nothing on this day is a dated square"


# ---------------------------------------------------------------- 5. guard: Doug's demo is unchanged
def test_guard_doug_demo_day_keeps_its_first_square_and_no_reason(opened, doug):
    # read from the program as it was before the change: the lowest (priority, rank, position, id) among the open squares
    store = opened(doug, "doug")
    for day in (7, 9):
        states = day_of(store, datetime.datetime(2026, 12, day, 10, 0, tzinfo=ZoneInfo("UTC")))
        assert (
            next_of(states) == "archive-5-dead-projects"
        )  # follows demo/doug-grid.json: the first open square of the demo grid on these days
        assert because_of(states) == {}, (
            "Doug's dated steps sit under a Milestone, not on a square: none of them is judged"
        )


# ---------------------------------------------------------------- 6 to 8. the order the person picked (tests whose names say `picked`)
@pytest.fixture
def setup_world(tmp_path):
    """The setup world: a main goal, one pillar chosen to start with, and three Steps under it, each with its reason and none dated."""
    from support_g_world import World

    world = World.open(tmp_path / "setup")

    def saved(body):
        out = world.ai(body)
        return (out.get("result") or out)["node"]["id"]

    centre = saved({"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre"}})
    pillar = saved(
        {
            "type": "Goal",
            "fields": {"title": "Training", "role": "pillar"},
            "under": centre,
            "reason": "Miles are the race.",
        }
    )
    world.ai({"id": "settings", "fields": {"start_goal": pillar}})
    ids = [
        saved({"type": "Step", "under": pillar, "fields": {"title": t}, "reason": "It gets me to the start line."})
        for t in ("Buy shoes", "Book a physio", "Plan a long run", "Map a route")
    ]
    world.ids = ids
    yield world
    world.close()


def date_it(world, step_id, when):
    world.ai({"id": step_id, "fields": {"due_date": when}})


def picked_of(world, step_id):
    return world.node(step_id).get("picked")


def finish_setup(world):
    world.set_setting("setup_complete_on", "2026-12-07")


def test_the_step_dated_first_at_the_weeks_question_is_picked_first_and_is_the_days_first_square(setup_world, client):
    first, second, third, _fourth = setup_world.ids
    date_it(setup_world, third, "2026-12-13")  # "the third one first, by Sunday"
    date_it(setup_world, first, "2026-12-13")  # "then the first one, the same day"; the second is not this week
    assert picked_of(setup_world, third) == 1
    assert picked_of(setup_world, first) == 2
    assert picked_of(setup_world, second) is None
    finish_setup(setup_world)
    from datetime import timedelta

    from support_g_world import NOW as SETUP_NOW
    from support_record_and_patch import ORIGIN, good, record

    week_on = SETUP_NOW + timedelta(days=6)  # the day both Steps are dated: both are listed
    states = day_of(setup_world.store, week_on)
    assert next_of(states) == third
    assert states[third]["first_because"] == {"why": "picked", "order": 1}
    c = client(setup_world.store, allowed_origins=[ORIGIN], clock=lambda: week_on)
    good(record(c, "done", third))
    states = day_of(setup_world.store, week_on)
    assert next_of(states) == first, "after the first pick is done the next pick is not first"
    assert states[first]["first_because"] == {"why": "picked", "order": 2}
    assert because_of(states) == {first: {"why": "picked", "order": 2}}


def test_a_date_saved_after_the_setup_finished_writes_no_picked(setup_world):
    first, second, *_ = setup_world.ids
    date_it(setup_world, first, "2026-12-11")
    assert picked_of(setup_world, first) == 1, (
        "the date saved during the setup was not picked"
    )  # the twin of the check below
    finish_setup(setup_world)
    date_it(setup_world, second, "2026-12-12")
    assert picked_of(setup_world, second) is None, "a date saved after the setup finished was taken for a pick"


def test_a_not_yet_known_date_writes_no_picked_and_uses_no_number(setup_world):
    first, second, third, _fourth = setup_world.ids
    date_it(setup_world, first, "2026-12-11")
    date_it(setup_world, second, "Not yet known")
    assert picked_of(setup_world, first) == 1
    assert picked_of(setup_world, second) is None, "Not yet known was taken for a pick"
    date_it(setup_world, third, "2026-12-12")
    assert picked_of(setup_world, third) == 2, "Not yet known used up a number"


def test_changing_a_picked_steps_date_keeps_its_picked_and_uses_no_new_number(setup_world):
    first, second, *_ = setup_world.ids
    date_it(setup_world, first, "2026-12-11")
    date_it(setup_world, first, "2026-12-14")
    assert picked_of(setup_world, first) == 1, "a new date changed the pick"
    date_it(setup_world, second, "2026-12-12")
    assert picked_of(setup_world, second) == 2, "changing a date used up a number"


def test_a_date_due_within_the_week_beats_the_pick(opened):
    data = world_grid(
        step("s-wednesday", rank=1, position=4, important=True, due="2026-12-11"),
        step("s-friday", rank=2, position=5, important=True, due="2026-12-13"),
    )
    store = opened(data)
    store.query("MATCH (n:Step {id: 's-friday'}) SET n.picked = 1")
    states = day_of(store, on(10))
    assert states["s-wednesday"]["day_order"] < states["s-friday"]["day_order"], (
        "a pick put a later date before one due sooner this week"
    )


def test_the_earliest_date_this_week_is_first_whatever_the_picks(
    opened,
):  # the twin: dates this week come first, whatever the picks
    data = world_grid(
        step("s-a", rank=1, position=4, important=True, due="2026-12-09"),
        step("s-b", rank=2, position=5, important=True, due="2026-12-10"),
        step("s-c", rank=3, position=6, important=True, due="2026-12-08"),
    )
    store = opened(data)
    store.query("MATCH (n:Step {id: 's-b'}) SET n.picked = 1")
    store.query("MATCH (n:Step {id: 's-c'}) SET n.picked = 2")
    states = day_of(store, on(7))
    order = sorted(("s-a", "s-b", "s-c"), key=lambda i: states[i]["day_order"])
    assert order == ["s-c", "s-a", "s-b"]
