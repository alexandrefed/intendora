"""Step 7e, the server half: rewards and the day's three lines (decision 0010 points 3 and 4; the step 7 review, finding 12; Story 5.3). Written by the tester; the builder never edits tests/.

Spec lines read:
    0010 point 3  "Only what matters most earns a reward; every Done still rises and turns green. On a low-capacity day the reward comes from the worst-day list; with nothing marked important, from each live goal's first-ranked thing."
    0010 point 4  "The random line comes inside `Recorded. Undo`, on about one in four Dones that matter, never twice in a row, at most two a day; the first Done after setup always gets one; forty lines or more so none repeats within a month."
    0010 point 5  "`First today: [Suggested next]. Even just: [its minimum].`"
    review 12     `Recorded. Moves [Milestone] forward. Undo` once a day; `Even just: [minimum]`; `That was what mattered today. The rest is extra.` once a day; "a `what_mattered_done` header field, the Milestone named in the first Done's answer, and a pool of lines" as data.
The node's check (7e): eligibility, the one-in-four rate with never twice running and at most two a day, the first Done always, the Milestone named once a day, a `what_mattered_done` header field and its line once a day, the pool read as data.

The contract (derived; the spec gives the behaviour, not the names):
    a Done that earns a reward answers with `result.reward = {"line": <a friendly line or None>, "milestone": <the Milestone's title or None>, "day_line": <the sentence or None>}`; a Done that does not earn one, and any other kind of write, has no `reward` in its result.
    `intendora.ops.rewards` (a module the test patches, as the clock is): `draw()` returns a number in [0, 1) and a Done that matters is lucky when it is below 0.25 (about one in four); `pick(lines)` returns one line of the pool; `POOL_FILE` is the path of the pool, a JSON file
    `{"lines": [..]}` read every time it is needed (so a change of the file is a change of the lines). The real pool waits for his strike list; these tests use placeholder lines only.
    The line rules, in order: the first Done that matters ever recorded always gets a line; then a Done that matters is lucky by `draw()`; a lucky Done gets no line when the Done that matters before it got one (never twice running) or when two lines were given today (at most two a day).
    `milestone`: the title of the nearest Milestone the Done's node supports (up its chain), given in the answer of the first Done that matters of the day that has one; later Dones of that day get None; the next day again.
    `day_line`: the sentence `That was what mattered today. The rest is extra.` in the answer of the first Done that matters of the day, and None after; the day's header has `what_mattered_done`, false until a Done that matters is recorded that day and true after (an undone one does not count).
    `even_just`: the state of the square that carries `suggested_next` has `even_just` = the Habit's `minimum`; every other square's is None (or absent).
The grid is `mini_grid()` with `h-a` important (under g-a; the suggested-next square), `h-b` not important (worst-day list: `h-b`), and a Milestone `m-sail` under g-a with the important Step `h-m` under it (GR24: a Habit hangs under a Goal only).
"""

import copy
import datetime
import json
from zoneinfo import ZoneInfo

import pytest
from support_record_and_patch import LOADED_AT, ORIGIN, day_body, good, new_key, nodes_of, post, record

from conftest import mini_grid, mod

LINE = "That was what mattered today. The rest is extra."
TZ = ZoneInfo("Europe/Lisbon")
POOL = [f"Placeholder line {n}." for n in ("one", "two", "three", "four", "five", "six")]


def pool_file_of(lines):
    """The structured file of decision 0016 holding only placeholder pool lines (no special moment, no arc)."""
    pool = [
        {"id": f"p{i}", "category": "core_dry", "text": x, "safe_on_low_day": True, "min_seen": 0}
        for i, x in enumerate(lines)
    ]
    return json.dumps({"config": {}, "special": {}, "arcs": [], "pool": pool})


def at(day, hour=10):
    return datetime.datetime(2026, 12, day, hour, 0, tzinfo=TZ)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def reward_grid():
    data = copy.deepcopy(mini_grid())
    base = {"important": False, "urgent": False, "owner": "person"}
    for n in data["nodes"]:
        if n["id"] == "h-a":
            n["important"] = True
    data["settings"]["worst_day"] = ["h-b"]
    data["nodes"] += [
        {
            "id": "m-sail",
            "type": "Milestone",
            "title": "The boat floats",
            "test_of_done": "She floats.",
            "target_date": "2027-03-01",
            **base,
        },
        *[
            {"id": step, "type": "Step", "title": "Sand the hull", **{**base, "important": True}}
            for step in ("h-m", "h-m2", "h-m3")
        ],  # GR24: a Habit never hangs under a Milestone, so the thing done under it is a Step
    ]
    data["links"] += [
        {
            "type": "SUPPORTS",
            "from": "m-sail",
            "to": "g-a",
            "reason": "She has to float first.",
            "position": 4,
            "rank": 4,
        },
        *[
            {
                "type": "SUPPORTS",
                "from": step,
                "to": "m-sail",
                "reason": "Sanding is how she floats.",
                "position": at_,
                "rank": at_,
            }
            for at_, step in enumerate(("h-m", "h-m2", "h-m3"), 1)
        ],
    ]
    return data


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    mod("loader").load_grid(s, reward_grid(), now=LOADED_AT)
    yield s
    s.close()


@pytest.fixture
def clock():
    return Clock(at(7))


@pytest.fixture
def mon(client, store, clock):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=clock)


@pytest.fixture
def rewards(monkeypatch, tmp_path):
    """The reward module with its chance and its pool under the test's hand: `rewards.lucky(x)` makes every draw `x`."""
    module = mod("ops.rewards")
    pool = tmp_path / "reward_lines.json"
    pool.write_text(pool_file_of(POOL))
    monkeypatch.setattr(module, "POOL_FILE", pool)
    monkeypatch.setattr(module, "pick", lambda lines: lines[0])

    def lucky(x):
        monkeypatch.setattr(module, "draw", lambda: x)

    module.lucky, module.pool_file = lucky, pool
    lucky(0.0)
    return module


def done(c, node_id):
    return good(record(c, "done", node_id))["result"]


def lines_of(c, nodes):
    return [(done(c, n).get("reward") or {}).get("line") for n in nodes]


def an_earlier_done(store):
    """The store's very first Done earns a sentence whatever it is; these tests are about the Dones after it."""
    store.query(
        "CREATE (e:Event {id: 'e-earlier', kind: 'done', actor: 'person', day: date('2026-11-01')}) RETURN e.id AS id"
    )


# ---------------------------------------------------------------- eligibility: only a Done of what matters earns
def test_only_a_done_of_what_matters_earns_a_reward_beside_one_that_does_not(mon, store, rewards):
    an_earlier_done(store)
    plain = done(mon, "h-b")  # not important, not on the worst-day list today
    assert "reward" not in plain, plain
    earned = done(mon, "h-a")
    assert set(earned["reward"]) >= {"line", "milestone", "day_line"}, earned


def test_a_skip_a_plan_or_an_undo_earns_nothing_and_a_done_that_does_not_matter_uses_up_nothing(mon, rewards):
    for kind, node in (("skipped", "h-a"), ("planned_today", "h-b")):
        r = record(mon, kind, node)
        assert "reward" not in (r.json().get("result") or {}), (kind, r.text[:200])
    done(mon, "h-b")
    first = done(mon, "h-a")
    assert first["reward"]["line"] in POOL, (
        "the first Done that matters was not the first, a Done that does not matter was counted"
    )


def test_on_a_low_capacity_day_the_reward_comes_from_the_worst_day_list_and_not_from_what_is_important(
    mon,
    store,
    rewards,
):
    good(post(mon, "set_low_capacity", {"on": True, "idempotency_key": new_key()}))
    assert nodes_of(day_body(store, now=at(7)))["h-b"]["target"] == 1
    assert "reward" in done(mon, "h-b"), "a worst-day Habit earns on a low-capacity day"


def test_the_same_worst_day_habit_earns_nothing_on_an_ordinary_day(mon, store, rewards):
    an_earlier_done(store)
    assert "reward" not in done(mon, "h-b")


def test_with_nothing_marked_important_a_live_goals_first_ranked_thing_earns(mon, store, rewards):
    an_earlier_done(store)
    store.query("MATCH (n:Node) SET n.important = false RETURN count(n) AS n")
    store.query("MATCH (:Node {id: 'h-a'})-[r:SUPPORTS]->(:Node {id: 'g-a'}) SET r.rank = 1 RETURN count(r) AS n")
    store.query("MATCH (:Node {id: 'h-b'})-[r:SUPPORTS]->(:Node {id: 'g-a'}) SET r.rank = 2 RETURN count(r) AS n")
    assert "reward" not in done(mon, "h-b"), "the second-ranked thing earned"
    assert "reward" in done(mon, "h-a"), "the first-ranked thing of a live goal did not earn"


# ---------------------------------------------------------------- the friendly line
def test_the_first_done_that_matters_always_gets_a_line_even_when_the_chance_says_no(mon, rewards):
    rewards.lucky(0.99)
    got = lines_of(mon, ["h-a", "h-a", "h-a"])
    assert got[0] in POOL and got[1:] == [None, None], got


def test_about_one_in_four_a_lucky_draw_gets_a_line_and_an_unlucky_one_does_not(mon, rewards):
    rewards.lucky(0.99)
    done(mon, "h-a")  # the first one always has one
    rewards.lucky(0.9)
    assert lines_of(mon, ["h-a"]) == [None]
    rewards.lucky(0.1)  # the Done before had none, so a lucky one may
    assert lines_of(mon, ["h-a"])[0] in POOL


def test_twice_running_is_allowed_and_at_most_three_a_day(mon, rewards):  # decision 0016 amends 0010 point 4
    rewards.lucky(0.0)
    got = lines_of(mon, ["h-a"] * 6)
    given = [bool(x) for x in got]
    assert given == [True, True, True, False, False, False], got  # lucky every time: three, then none however lucky


def test_the_next_day_counts_again(mon, clock, rewards):
    rewards.lucky(0.0)
    lines_of(mon, ["h-a"] * 4)  # three lines, then the cap
    clock.now = at(8)
    assert lines_of(mon, ["h-a"])[0] in POOL, "a new day gives its first Done a line again"


def test_a_done_that_does_not_matter_never_gets_a_line_however_lucky_and_does_not_break_the_run(mon, rewards):
    rewards.lucky(0.0)
    assert lines_of(mon, ["h-a"])[0] in POOL
    assert "reward" not in done(mon, "h-b")
    assert lines_of(mon, ["h-a"])[0] in POOL, "the Done between was counted against the day's three"


# ---------------------------------------------------------------- the pool is data
def test_the_lines_come_from_the_pool_file_read_each_time_and_pick_is_given_the_pool(mon, rewards, monkeypatch):
    seen = []
    monkeypatch.setattr(rewards, "pick", lambda lines: seen.append(list(lines)) or lines[-1])
    assert done(mon, "h-a")["reward"]["line"] == POOL[-1] and [[e["text"] for e in x] for x in seen] == [POOL]
    rewards.pool_file.write_text(pool_file_of(["Another placeholder."]))
    rewards.lucky(0.0)
    assert lines_of(mon, ["h-a"]) == ["Another placeholder."], "a change of the file did not change the lines"


# the real file and its rules: test_rewards_lines_v2.py (decision 0016)


# ---------------------------------------------------------------- the Milestone, named once a day
def test_the_first_done_that_matters_with_a_milestone_names_it_once_a_day(mon, clock, rewards):
    assert done(mon, "h-a")["reward"]["milestone"] is None, "g-a is a Goal, not a Milestone"
    first = done(mon, "h-m")["reward"]["milestone"]
    assert first == "The boat floats", "the Milestone the Habit moves forward is not named"
    assert done(mon, "h-m2")["reward"]["milestone"] is None, "named twice in a day"
    clock.now = at(8)
    assert done(mon, "h-m3")["reward"]["milestone"] == "The boat floats", "the next day names it again"


# ---------------------------------------------------------------- what mattered today
def test_the_header_says_what_mattered_is_done_and_its_line_comes_once_a_day(mon, store, clock, rewards):
    def header():
        return day_body(store, now=clock.now)["header"]["what_mattered_done"]

    def first_square():
        marked = [
            i
            for i, n in nodes_of(day_body(store, day=clock.now.date(), now=clock.now)).items()
            if n.get("suggested_next")
        ]
        assert len(marked) == 1, marked
        return marked[0]

    an_earlier_done(store)
    assert header() is False
    done(mon, "h-b")
    assert header() is False, "a Done that does not matter made it true"
    first_id = first_square()
    assert first_id == "h-a", "the setup of this test has no first square that matters"
    other = done(mon, "h-m")["reward"]  # another square that matters, not the day's first one
    assert other["day_line"] is None, "the day's line came on a Done that was not on the day's first square"
    first = done(mon, first_id)["reward"]["day_line"]
    assert first == LINE and header() is True
    assert done(mon, first_id)["reward"]["day_line"] is None
    clock.now = at(8)
    assert header() is False, "a new day starts without it"
    assert done(mon, first_square())["reward"]["day_line"] == LINE


def test_an_undone_done_that_mattered_does_not_make_the_header_true(mon, store, clock):
    out = good(record(mon, "done", "h-a"))
    good(post(mon, "reverse_event", {"event_id": out["events"][0]["id"], "idempotency_key": new_key()}))
    assert day_body(store, now=clock.now)["header"]["what_mattered_done"] is False


# ---------------------------------------------------------------- Even just
def test_the_suggested_next_square_carries_its_minimum_and_no_other_square_does(store, clock):
    nodes = nodes_of(day_body(store, now=clock.now))
    suggested = [n for n in nodes.values() if n.get("suggested_next")]
    assert [n["node_id"] for n in suggested] == ["h-a"], "the setup of this test has no single suggested square"
    assert suggested[0]["even_just"] == "One minute."
    assert not [n["node_id"] for n in nodes.values() if n["node_id"] != "h-a" and n.get("even_just")], (
        "another square carries a minimum"
    )
