"""The reward line chooser of decision 0016 (amends 0010 point 4): one structured file (`config`, `special`, `arcs`, `pool`), read each time.
Written by the lead (no tester could run on 30 Nov).

Rules read from 0016 and the file's own `config`:
    the first Done that matters each day always gets a line; after it a draw below `base_probability_after_first` (0.35) does; never more than
    `daily_max` (3) a day; the special moments (first Done ever, a low-capacity day, late night 22 to 04, early morning 04 to 07, first of the day)
    fire, chance or not, up to that cap; a line is never shown again within `repeat_guard_days` (180) of a kept Done that showed it, an undone
    Done not counting; on a low-capacity day only `safe_on_low_day` lines are drawn; a line or arc with `min_seen` waits until that many lines
    were shown; an arc's steps come in order, one at least `min_days_between` days after the previous; `ai_suggested` is not kept on a node, so an
    arc that requires it waits until five lines were shown (the file's note); a `weekday` line comes only on its weekday.
Derived (the decision leaves it open): the specials are tried in the order first Done ever, low-capacity day, late night, early morning, first of
the day, and a special whose lines are all used gives way to the next; an arc step that is due comes before the pool; each reward also carries
`line_id`, kept in the Done's event, which is how the guard and the arcs remember.
"""

import copy
import datetime
import json
from zoneinfo import ZoneInfo

import pytest
from support_record_and_patch import LOADED_AT, ORIGIN, good, new_key, post, record

from conftest import mini_grid, mod

TZ = ZoneInfo("Europe/Lisbon")


def at(day, hour=10, month=12, year=2026):
    return datetime.datetime(year, month, day, hour, 0, tzinfo=TZ)  # 7 Dec 2026 is a Monday


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def grid():
    data = copy.deepcopy(mini_grid())
    for n in data["nodes"]:
        if n["id"] == "h-a":
            n["important"] = True
    data["settings"]["worst_day"] = ["h-a"]
    return data


def entry(i, **more):
    return {"id": i, "text": f"Line {i}.", **more}


def pool_line(i, **more):
    return {"id": i, "category": "core_dry", "text": f"Line {i}.", "safe_on_low_day": True, "min_seen": 0, **more}


CONFIG = {
    "repeat_guard_days": 180,
    "daily_min_on_mattering_done": 1,
    "daily_max": 3,
    "base_probability_after_first": 0.35,
}


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    mod("loader").load_grid(s, grid(), now=LOADED_AT)
    yield s
    s.close()


@pytest.fixture
def clock():
    return Clock(at(7))


@pytest.fixture
def c(client, store, clock):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=clock)


@pytest.fixture
def rw(monkeypatch, tmp_path):
    """The chooser with its file, chance and pick under the test's hand: `rw.use(special=..., arcs=..., pool=...)`, `rw.lucky(x)`."""
    module = mod("ops.rewards")
    path = tmp_path / "reward_lines.json"
    monkeypatch.setattr(module, "POOL_FILE", path)
    monkeypatch.setattr(module, "pick", lambda entries: entries[0])

    def use(special=None, arcs=None, pool=None, config=None):
        path.write_text(
            json.dumps({"config": config or CONFIG, "special": special or {}, "arcs": arcs or [], "pool": pool or []})
        )

    def lucky(x):
        monkeypatch.setattr(module, "draw", lambda: x)

    module.use, module.lucky = use, lucky
    lucky(0.99)
    return module


def done(c, node_id="h-a"):
    return good(record(c, "done", node_id))["result"]


def line(c):
    return (done(c).get("reward") or {}).get("line_id")


def lines(c, n):
    return [line(c) for _ in range(n)]


# ---------------------------------------------------------------- how often
def test_the_first_done_that_matters_each_day_always_gets_a_line(c, clock, rw):
    rw.use(pool=[pool_line(f"p{i}") for i in range(6)])
    assert lines(c, 2) == ["p0", None]  # chance says no after the first
    clock.now = at(8)
    assert lines(c, 1) == ["p1"]  # must-match: a new day's first Done has its line however unlucky


def test_after_the_first_about_one_in_three(c, rw):
    rw.use(pool=[pool_line(f"p{i}") for i in range(6)])
    line(c)
    rw.lucky(0.36)
    assert line(c) is None
    rw.lucky(0.34)
    assert line(c) == "p1"  # 0.35, and twice running is allowed now


def test_never_more_than_three_a_day(c, clock, rw):
    rw.use(pool=[pool_line(f"p{i}") for i in range(9)])
    rw.lucky(0.0)
    assert lines(c, 5) == ["p0", "p1", "p2", None, None]
    clock.now = at(8)
    assert line(c) == "p3"


# ---------------------------------------------------------------- the special moments
def test_the_first_done_ever_gets_its_own_line_then_the_first_of_the_day(c, clock, rw):
    rw.use(
        special={"first_done": entry("first"), "first_of_day": [entry("fod1"), entry("fod2")]}, pool=[pool_line("p1")]
    )
    assert line(c) == "first"
    clock.now = at(8)
    assert line(c) == "fod1"  # the first of a later day takes the first-of-day line


FIRST_SENTENCE = "The first one. Everything on this grid started as a sentence you wrote."


def test_the_very_first_done_of_a_store_shows_the_owners_sentence_word_for_word(c, clock, monkeypatch):
    """The real file, no stand-in: whatever the chance, the first Done ever shows the sentence he wrote on 30 Nov, once."""
    monkeypatch.setattr(mod("ops.rewards"), "draw", lambda: 0.99)
    first = done(c)["reward"]
    assert first["line"] == FIRST_SENTENCE and first["line_id"] == "spec_first_done"
    clock.now = at(8)
    assert (done(c).get("reward") or {}).get("line") != FIRST_SENTENCE


def test_the_first_done_ever_is_never_shown_again_after_an_undo_and_a_redo(c, clock, rw):
    rw.use(special={"first_done": entry("first")}, pool=[pool_line("p1"), pool_line("p2")])
    r = good(record(c, "done", "h-a"))
    assert r["result"]["reward"]["line_id"] == "first"
    good(post(c, "reverse_event", {"event_id": r["events"][0]["id"], "idempotency_key": new_key()}))
    clock.now = at(8)
    assert line(c) != "first", "an undone first Done does not make the redo the first Done"
    clock.now = at(9)
    assert line(c) != "first"


def test_a_store_whose_first_done_was_undone_before_any_line_still_has_no_second_first(c, clock, rw):
    rw.use(special={"first_done": entry("first")}, pool=[pool_line("p1")])
    first = good(record(c, "done", "h-a"))
    good(post(c, "reverse_event", {"event_id": first["events"][0]["id"], "idempotency_key": new_key()}))
    assert line(c) != "first"


def test_late_night_and_early_morning_fire_whatever_the_chance_up_to_the_cap(c, clock, rw):
    late = [entry(f"late{i}", time_window=[22, 4]) for i in range(5)]
    rw.use(special={"late_night": late, "early_morning": [entry("early1", time_window=[4, 7])]}, pool=[pool_line("p1")])
    clock.now = at(7, hour=23)
    assert lines(c, 4) == [
        "late0",
        "late1",
        "late2",
        None,
    ]  # must-match: chance 0.99, yet each fires; the cap still holds
    clock.now = at(8, hour=10)
    assert line(c) == "p1"  # neither hour: no time line


def test_an_early_done_after_the_first_of_the_day_still_gets_the_early_line(c, clock, rw):
    early = [entry("early1", time_window=[4, 7]), entry("early2", time_window=[4, 7])]
    rw.use(special={"early_morning": early}, pool=[pool_line(f"p{i}") for i in range(3)])
    clock.now = at(7, hour=5)
    assert lines(c, 3) == ["early1", "early2", None]  # must-match: the second early Done has its line too, chance 0.99


def test_on_a_low_capacity_day_the_worst_day_line_and_only_safe_lines(c, rw):
    rw.use(
        special={"worst_day": [entry("worst1", safe_on_low_day=True)]},
        pool=[pool_line("rough", safe_on_low_day=False), pool_line("safe")],
    )
    good(post(c, "set_low_capacity", {"on": True, "idempotency_key": new_key()}))
    rw.lucky(0.0)
    assert lines(c, 3) == ["worst1", "safe", None]  # never the unsafe line on a low day


def test_a_special_whose_lines_are_used_gives_way(c, clock, rw):
    rw.use(special={"first_of_day": [entry("fod1")]}, pool=[pool_line("p1"), pool_line("p2")])
    assert line(c) == "fod1"
    clock.now = at(8)
    assert line(c) == "p1"


# ---------------------------------------------------------------- never twice in 180 days
def test_a_line_is_not_shown_again_within_180_days_and_an_undone_one_gives_it_back(c, store, clock, rw):
    rw.use(pool=[pool_line("p1"), pool_line("p2")])
    r = good(record(c, "done", "h-a"))
    assert r["result"]["reward"]["line_id"] == "p1"
    clock.now = at(8)
    assert line(c) == "p2"
    clock.now = at(9)
    assert line(c) is None  # must-match: both used within 180 days, so none
    good(post(c, "reverse_event", {"event_id": r["events"][0]["id"], "idempotency_key": new_key()}))
    clock.now = at(10)
    assert line(c) == "p1"  # the undone Done's line is free again


def test_after_180_days_a_line_may_come_back(c, clock, rw):
    rw.use(pool=[pool_line("p1")])
    assert line(c) == "p1"
    clock.now = at(5, month=6, year=2027)  # 180 days after 7 Dec 2026
    assert line(c) == "p1"


# ---------------------------------------------------------------- a gentle start
def test_a_line_waits_for_its_min_seen(c, clock, rw):
    rw.use(pool=[pool_line("later", min_seen=2), pool_line("p1"), pool_line("p2"), pool_line("p3")])
    rw.lucky(0.0)
    assert lines(c, 3) == ["p1", "p2", "later"]  # must-match: offered once two lines were shown


# ---------------------------------------------------------------- arcs
ARC = {
    "arc_id": "bev",
    "min_seen": 1,
    "min_days_between": 2,
    "safe_on_low_day": True,
    "steps": [entry("bev1"), entry("bev2")],
}


def test_an_arc_waits_for_min_seen_then_comes_in_order_spaced_by_its_days(c, clock, rw):
    rw.use(arcs=[ARC], pool=[pool_line(f"p{i}") for i in range(9)])
    rw.lucky(0.0)
    assert lines(c, 3) == ["p0", "bev1", "p1"]  # the arc after one line seen; the step before the pool when due
    clock.now = at(8)
    assert line(c) == "p2"  # one day after bev1: not yet
    clock.now = at(9)
    assert line(c) == "bev2"  # two days after: the next step, in order
    clock.now = at(12)
    assert line(c) == "p3"  # the arc is told


AI_ARC = {
    "arc_id": "ai",
    "requires_tag": "ai_suggested",
    "min_seen": 0,
    "min_days_between": 0,
    "safe_on_low_day": True,
    "steps": [entry("ai1")],
}


def tag(store, node_id):
    store.query("MATCH (n:Node {id:$id}) SET n.ai_suggested = true RETURN n.id AS id", {"id": node_id})


def test_the_ai_arc_comes_on_a_done_of_a_node_an_ai_suggested(c, store, rw):
    tag(store, "h-a")
    rw.use(arcs=[AI_ARC], pool=[pool_line(f"p{i}") for i in range(3)])
    rw.lucky(0.0)
    assert lines(c, 2) == ["ai1", "p0"]  # must-match: the arc is due at once (min_seen 0)


def test_the_ai_arc_comes_on_a_done_under_a_goal_an_ai_suggested(c, store, rw):
    tag(store, "g-a")
    rw.use(arcs=[AI_ARC], pool=[pool_line(f"p{i}") for i in range(3)])
    rw.lucky(0.0)
    assert lines(c, 2) == ["ai1", "p0"]


def test_without_the_tag_the_ai_arc_never_comes_even_after_five_lines(c, clock, rw):
    rw.use(arcs=[AI_ARC], pool=[pool_line(f"p{i}") for i in range(9)])
    rw.lucky(0.0)
    got = lines(c, 3)
    clock.now = at(8)
    got += lines(c, 3)
    assert "ai1" not in got, got  # the tag is kept now: the fallback (optional after five lines) is gone


def test_an_unsafe_arc_waits_on_a_low_capacity_day(c, rw):
    rough = {**ARC, "min_seen": 0, "safe_on_low_day": False}
    rw.use(arcs=[rough], pool=[pool_line("p1")])
    good(post(c, "set_low_capacity", {"on": True, "idempotency_key": new_key()}))
    assert line(c) == "p1"


# ---------------------------------------------------------------- weekday lines
def test_a_weekday_line_comes_only_on_its_day(c, clock, rw):
    rw.use(pool=[pool_line("tue", weekday="tue"), pool_line("p1")])
    assert line(c) == "p1"  # Monday 7 Dec
    clock.now = at(8)
    assert line(c) == "tue"


def test_a_special_line_that_names_hours_comes_only_in_them(c, clock, rw):
    rw.use(special={"first_of_day": [entry("f", time_window=[4, 12])]}, pool=[pool_line("p1")])
    assert line(c) == "f"  # 10:00: the first Done of the day, inside the line's hours
    clock.now = at(8, hour=15)
    assert line(c) == "p1", "a line that names the morning came in the afternoon"


# ---------------------------------------------------------------- the real file
def test_the_real_file_is_his_213_lines_with_unique_ids_and_no_exclamation_mark():
    from pathlib import Path

    rewards = mod("ops.rewards")
    data = json.loads(Path(rewards.POOL_FILE).read_text())
    assert set(data) == {"config", "special", "arcs", "pool"}
    special = [data["special"]["first_done"], *[x for k, v in data["special"].items() if k != "first_done" for x in v]]
    steps = [s for a in data["arcs"] for s in a["steps"]]
    every = special + steps + data["pool"]
    assert len(every) == 213
    ids = [x["id"] for x in every]
    assert len(ids) == len(set(ids)), "an id is used twice"
    assert not [x["id"] for x in every if "!" in x["text"]], "a line has an exclamation mark"
    source = Path(rewards.__file__).read_text()
    assert not [x["id"] for x in every if x["text"] in source], "a line is written in the code"
    assert data["config"]["daily_max"] == 3 and data["config"]["base_probability_after_first"] == 0.35


def test_the_first_done_ever_shows_his_sentence_even_on_a_square_nobody_marked_as_what_matters(c, clock, monkeypatch):
    """h-a is the one marked important, so a Done of another Habit does not count as what matters today: it still is the first Done, and the sentence shows."""
    monkeypatch.setattr(mod("ops.rewards"), "draw", lambda: 0.99)
    other = next(n["id"] for n in grid()["nodes"] if n["type"] == "Habit" and n["id"] != "h-a")
    first = good(record(c, "done", other))["result"]["reward"]
    assert first["line"] == FIRST_SENTENCE and first["milestone"] is None
    clock.now = at(8)
    second = (good(record(c, "done", other))["result"].get("reward") or {}).get("line")
    assert second != FIRST_SENTENCE
