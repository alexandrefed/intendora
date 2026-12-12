"""The day's data after a walk: a Step put off for the day, a Step whose day went by, the order of the dated ones, the Milestone's next Step.

Contract (the day read is 2026-12-14):
* An edit that clears a Step's date answers with an undo handle, and undoing it puts the date back. It no longer puts the Step off Today: "Not today" does (`not_today`).
* A one-off Step dated yesterday still shows (`aged`). From the second morning on it is `held`, carries no date and no `aged`, unless no Step is
  listed: then the oldest such Step is the one listed, with no date (test_today_never_empty.py). Nothing says late or missed.
* Of the Steps that Today lists, one dated today comes before one dated earlier, and any dated one before an undated one.
* A Milestone's next Step is the one dated today, then an earlier one, then an undated one, then a later one; ties keep the planned order.
"""

import datetime
from zoneinfo import ZoneInfo

from support_record_and_patch import new_key
from test_day_first_square import NOW, day_of, next_of, opened, step, world_grid  # noqa: F401  (the `opened` fixture)

from conftest import mod

TOMORROW = datetime.datetime(2026, 12, 15, 10, 0, tzinfo=ZoneInfo("Europe/Lisbon"))


def another_day(store, states, node_id, now=NOW):
    body = {
        "node_id": node_id,
        "version": states[node_id]["seq"],
        "fields": {"due_date": ""},
        "idempotency_key": new_key(),
    }
    return mod("ops.nodes").edit_node(store, body, actor="person", via="web", now=now)


# ---------------------------------------------------------------- 1. Another day
def test_clearing_a_date_alone_no_longer_puts_a_step_off_today(opened):  # noqa: F811  # "Not today" is the one key for that (test_h4_not_today.py)
    data = world_grid(
        step("s-old", rank=1, position=4, due="2026-12-13"),
        step("s-other", rank=2, position=5),
    )
    store = opened(data)
    before = day_of(store)
    assert next_of(before) == "s-old" and before["s-old"]["aged"] is True
    answer = another_day(store, before, "s-old")
    assert answer["undo"] and answer["undo"]["operation"] == "reverse_event"
    after = day_of(store)
    assert "due_date" not in after["s-old"] and "not_today" not in after["s-old"]


def test_the_step_put_off_is_a_candidate_again_the_next_day(opened):  # noqa: F811
    data = world_grid(
        step("s-old", rank=1, position=4, due="2026-12-13"),
        step("s-other", rank=2, position=5),
    )
    store = opened(data)
    another_day(store, day_of(store), "s-old")
    assert "held" not in day_of(store, TOMORROW)["s-old"]


def test_undoing_another_day_puts_the_date_back(opened):  # noqa: F811
    data = world_grid(
        step("s-old", rank=1, position=4, due="2026-12-13"),
        step("s-other", rank=2, position=5),
    )
    store = opened(data)
    answer = another_day(store, day_of(store), "s-old")
    body = {"event_id": answer["undo"]["event_id"], "idempotency_key": new_key()}
    mod("ops.record").reverse_event(store, body, actor="person", via="web", now=NOW)
    back = day_of(store)
    assert back["s-old"]["due_date"] == "2026-12-13" and back["s-old"]["aged"] is True
    assert "held" not in back["s-old"] and next_of(back) == "s-old"


def test_clearing_the_date_of_a_step_that_was_not_listed_changes_nothing_else(opened):  # noqa: F811  # the twin: no other Step is held by it
    data = world_grid(
        step("s-old", rank=1, position=4, due="2026-12-13"),
        step("s-due", rank=2, position=5, due="2026-12-14"),
    )
    store = opened(data)
    another_day(store, day_of(store), "s-old")
    states = day_of(store)
    assert "held" not in states["s-due"] and next_of(states) == "s-due"


# ---------------------------------------------------------------- 4. a Step whose day went by
def test_a_step_dated_yesterday_shows_once_and_one_dated_before_that_waits_under_its_pillar(opened):  # noqa: F811
    data = world_grid(
        step("s-yesterday", rank=1, position=4, due="2026-12-13"),
        step("s-before", rank=2, position=5, due="2026-12-12"),
        step("s-undated", rank=3, position=6),
    )
    states = day_of(opened(data))
    assert states["s-yesterday"]["aged"] is True and "held" not in states["s-yesterday"]
    held = states["s-before"]
    assert held["held"] is True and not held.get("suggested_next")
    assert "aged" not in held and "later" not in held and "due_date" not in held
    assert next_of(states) == "s-yesterday"


def test_with_only_a_stale_step_it_is_the_one_suggested_with_no_date_and_the_undated_ones_wait(opened):  # noqa: F811
    data = world_grid(
        step("s-before", rank=1, position=4, due="2026-12-09"),
        step("s-a", rank=2, position=5),
        step("s-b", rank=3, position=6),
    )
    states = day_of(opened(data))
    assert "held" not in states["s-before"] and "due_date" not in states["s-before"]
    assert states["s-a"]["held"] is True and states["s-b"]["held"] is True


def test_a_stale_step_is_listed_again_once_it_has_a_day(opened):  # noqa: F811  # the twin: a Step with a date today or later is never held for its date
    data = world_grid(
        step("s-today", rank=1, position=4, due="2026-12-14"), step("s-soon", rank=2, position=5, due="2026-12-16")
    )
    states = day_of(opened(data))
    assert "held" not in states["s-today"] and "held" not in states["s-soon"]
    assert states["s-soon"]["later"] is True


# ---------------------------------------------------------------- 8. dated today before a leftover
def test_a_step_dated_today_comes_before_a_leftover_dated_yesterday(opened):  # noqa: F811
    data = world_grid(
        step("s-leftover", rank=1, position=4, due="2026-12-13"),
        step("s-today", rank=2, position=5, due="2026-12-14"),
    )
    states = day_of(opened(data))
    assert next_of(states) == "s-today"
    assert states["s-today"]["day_order"] < states["s-leftover"]["day_order"]
    assert states["s-today"]["first_because"] == {"why": "due", "date": "2026-12-14"}


def test_a_step_dated_today_comes_before_an_undated_leftover_and_the_leftover_is_held(opened):  # noqa: F811
    data = world_grid(
        step("s-leftover", rank=1, position=4),
        step("s-today", rank=2, position=5, due="2026-12-14"),
    )
    states = day_of(opened(data))
    assert next_of(states) == "s-today" and states["s-leftover"]["held"] is True


def test_of_two_leftovers_the_earlier_date_still_comes_first(opened):  # noqa: F811  # guard: only today moves ahead
    data = world_grid(
        step("s-latest", rank=1, position=4, due="2026-12-13"),
        step("s-earlier", rank=2, position=5, due="2026-12-13"),
        step("s-today", rank=3, position=6, due="2026-12-14"),
    )
    states = day_of(opened(data))
    assert [
        i for i, _ in sorted(((i, s["day_order"]) for i, s in states.items() if i.startswith("s-")), key=lambda p: p[1])
    ][0] == "s-today"


# ---------------------------------------------------------------- 3. the Milestone's next Step
def _milestone_steps(*dated):
    nodes, links = [], []
    for position, (node_id, due) in enumerate(dated, 2):  # m-a already holds a Milestone at 1
        node, link = step(node_id, rank=position, position=position, due=due, under="m-a")
        nodes.append(node)
        links.append(link)
    return world_grid(extra_nodes=nodes, extra_links=links)


def test_a_milestones_next_step_is_the_one_dated_today_not_the_one_saved_first(opened):  # noqa: F811
    store = opened(_milestone_steps(("s-tomorrow", "2026-12-15"), ("s-today", "2026-12-14")))
    assert day_of(store)["m-a"]["next_step"]["node_id"] == "s-today"


def test_a_milestones_next_step_goes_today_then_earlier_then_undated_then_later(opened):  # noqa: F811
    store = opened(
        _milestone_steps(
            ("s-later", "2026-12-20"), ("s-none", None), ("s-early", "2026-12-12"), ("s-today", "2026-12-14")
        )
    )
    order = []
    for _ in range(4):
        state = day_of(store)["m-a"]
        order.append(state["next_step"]["node_id"])
        store.query(
            "MATCH (n:Step {id: $id}) DETACH DELETE n", {"id": order[-1]}
        )  # takes it out of the way for the next read
    assert order == ["s-today", "s-early", "s-none", "s-later"]


def test_steps_with_no_dates_keep_their_planned_order(opened):  # noqa: F811  # guard
    store = opened(_milestone_steps(("s-first", None), ("s-second", None)))
    assert day_of(store)["m-a"]["next_step"]["node_id"] == "s-first"


# ---------------------------------------------------------------- 2. the count of the key after a Done
def test_after_a_done_on_a_milestone_the_key_shows_the_next_step_with_its_own_count(client, tmp_path):
    from support_readiness_and_acknowledge import person_done
    from support_record_and_patch import CLOCK_MON, LOADED_AT, ORIGIN, good

    store = mod("store").open_store(str(tmp_path / "ms"))
    mod("loader").load_grid(store, _milestone_steps(("s-first", None), ("s-second", None)), now=LOADED_AT)
    try:
        c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
        before = {n["node_id"]: n for n in c.get("/api/day").json()["nodes"]}["m-a"]
        assert before["next_step"]["node_id"] == "s-first" and before["done_today"] == 0
        good(person_done(c, "m-a"))
        after = {n["node_id"]: n for n in c.get("/api/day").json()["nodes"]}["m-a"]
        assert after["next_step"]["node_id"] == "s-second", "the key names the Step after the one just done"
        assert after["done_today"] == 0 and after["target"] == 1, "and counts that Step, not the one done"
        good(person_done(c, "m-a"))
        last = {n["node_id"]: n for n in c.get("/api/day").json()["nodes"]}["m-a"]
        assert last["next_step"] is None and last["done_today"] >= 1, "with no Step left the square is done for the day"
    finally:
        store.close()
