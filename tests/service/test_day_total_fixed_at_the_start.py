"""The day's total is fixed when the day starts: the Step that a Done lets Today suggest is `released` (a key that can be done, not part of the total); a Step dated today, or one the person
puts on the day on purpose, is never released; the next day nothing is released. (The day read is 2026-12-14.)"""

from support_record_and_patch import new_key
from test_day_after_a_walk import TOMORROW
from test_day_first_square import NOW, day_of, opened, step, world_grid  # noqa: F401  (the `opened` fixture)

from conftest import mod


def done(store, node_id, now=NOW):
    mod("ops.record").record_event(
        store, {"kind": "done", "node_id": node_id, "idempotency_key": new_key()}, actor="person", via="web", now=now
    )


def listed(states):
    return sorted(i for i, s in states.items() if s["type"] == "step" and not s.get("held") and not s.get("later"))


def test_the_step_a_done_lets_today_suggest_is_released_and_a_dated_one_is_not(opened):  # noqa: F811
    store = opened(
        world_grid(
            step("s-dated", rank=1, position=4, due="2026-12-14"),
            step("s-b", rank=2, position=5),
            step("s-c", rank=3, position=6),
        )
    )
    start = day_of(store)
    assert listed(start) == ["s-dated"] and not any(s.get("released") for s in start.values())
    done(store, "s-dated")
    after = day_of(store)
    assert "s-b" in listed(after) and after["s-b"].get("released") is True
    assert not after["s-dated"].get("released")


def test_a_day_that_starts_with_an_undated_suggestion_counts_it_and_releases_the_next(opened):  # noqa: F811
    store = opened(world_grid(step("s-b", rank=1, position=5), step("s-c", rank=2, position=6)))
    start = day_of(store)
    assert listed(start) == ["s-b"] and not start["s-b"].get("released")
    done(store, "s-b")
    after = day_of(store)
    assert after["s-c"].get("released") is True and not after["s-b"].get("released")


def test_a_step_dated_today_during_the_day_counts(opened):  # noqa: F811
    store = opened(
        world_grid(
            step("s-a", rank=1, position=4, due="2026-12-14"),
            step("s-b", rank=2, position=5),
        )
    )
    mod("ops.nodes").edit_node(
        store,
        {
            "node_id": "s-b",
            "version": day_of(store)["s-b"]["seq"],
            "fields": {"due_date": "2026-12-14"},
            "idempotency_key": new_key(),
        },
        actor="person",
        via="web",
        now=NOW,
    )
    done(store, "s-a")
    after = day_of(store)
    assert "s-b" in listed(after) and not after["s-b"].get("released")


def test_the_next_day_releases_nothing(opened):  # noqa: F811
    store = opened(world_grid(step("s-b", rank=1, position=5), step("s-c", rank=2, position=6)))
    done(store, "s-b")
    assert not any(s.get("released") for s in day_of(store, TOMORROW).values())


def test_a_released_step_stays_outside_the_total_after_its_own_done(opened):  # noqa: F811
    store = opened(
        world_grid(
            step("s-dated", rank=1, position=4, due="2026-12-14"),
            step("s-b", rank=2, position=5),
            step("s-c", rank=3, position=6),
        )
    )
    done(store, "s-dated")
    done(store, "s-b")
    after = day_of(store)
    assert after["s-b"].get("released") is True and not after["s-dated"].get("released")
