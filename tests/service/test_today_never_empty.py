"""Today is never empty while an open Step is not dated later (the day read is 2026-12-14).

* With no Step listed (none dated today or yesterday, still open), exactly one open Step is suggested: the oldest Step whose day has passed, else the
  first undated one in the day's order; one put off today with "Another day" is skipped. It is an ordinary key: no `held`, no `later`, no `due_date`.
* Every other waiting Step (passed or undated) says `held: true` and names its pillar in `pillar`, so the page can list it under "Waiting, no day yet".
* A Done on the last listed Step brings the next suggestion in the same patch.
"""

from support_readiness_and_acknowledge import person_done
from support_record_and_patch import CLOCK_MON, LOADED_AT, ORIGIN, good
from test_day_after_a_walk import another_day
from test_day_first_square import NOW, day_of, opened, step, world_grid  # noqa: F401  (the `opened` fixture)

from conftest import mod


def test_with_only_passed_steps_the_oldest_is_suggested_with_no_date_and_the_rest_wait(opened):  # noqa: F811
    data = world_grid(
        step("s-newer", rank=1, position=4, due="2026-12-10"),
        step("s-oldest", rank=2, position=5, due="2026-12-08"),
        step("s-undated", rank=3, position=6),
    )
    states = day_of(opened(data))
    for name in ("held", "later", "due_date"):
        assert name not in states["s-oldest"], name
    assert states["s-newer"]["held"] is True and states["s-undated"]["held"] is True
    assert sum(1 for s in states.values() if s["type"] == "step" and "held" not in s and "later" not in s) == 1


def test_a_passed_step_comes_before_an_undated_one(opened):  # noqa: F811
    data = world_grid(step("s-undated", rank=1, position=4), step("s-passed", rank=2, position=5, due="2026-12-09"))
    states = day_of(opened(data))
    assert "held" not in states["s-passed"] and states["s-undated"]["held"] is True


def test_with_only_undated_steps_the_first_in_the_days_order_is_listed(opened):  # noqa: F811
    states = day_of(opened(world_grid(step("s-a", rank=1, position=4), step("s-b", rank=2, position=5))))
    assert "held" not in states["s-a"] and states["s-b"]["held"] is True


def test_a_step_dated_today_or_yesterday_listed_means_no_second_suggestion(opened):  # noqa: F811
    data = world_grid(
        step("s-yesterday", rank=1, position=4, due="2026-12-13"),
        step("s-old", rank=2, position=5, due="2026-12-08"),
        step("s-undated", rank=3, position=6),
    )
    states = day_of(opened(data))
    assert "held" not in states["s-yesterday"]
    assert states["s-old"]["held"] is True and states["s-undated"]["held"] is True


def test_another_day_on_the_suggested_passed_step_suggests_the_next_candidate(opened):  # noqa: F811
    data = world_grid(
        step("s-oldest", rank=1, position=4, due="2026-12-08"),
        step("s-newer", rank=2, position=5, due="2026-12-10"),
        step("s-undated", rank=3, position=6),
    )
    store = opened(data)
    before = day_of(store)
    assert "held" not in before["s-oldest"] and before["s-oldest"].get("aged") is True, (
        "the key keeps its Another day choice"
    )
    another_day(store, before, "s-oldest")
    after = day_of(store)
    assert "held" not in after["s-newer"] and "due_date" not in after["s-newer"]
    assert after["s-oldest"]["held"] is True and after["s-undated"]["held"] is True


def test_a_held_step_names_its_pillar(opened):  # noqa: F811
    data = world_grid(step("s-a", rank=1, position=4), step("s-b", rank=2, position=5))
    pillar = next(n for n in data["nodes"] if n["id"] == "g-a")
    pillar.update(role="pillar", title="Cooking suppers")
    pillar.pop("test_of_done", None)
    store = opened(data)
    title = "Cooking suppers"
    states = day_of(store)
    assert states["s-b"]["pillar"] == title
    assert "pillar" not in states["s-a"]


def test_a_done_on_the_last_listed_step_brings_the_next_one_in_the_same_patch(client, tmp_path):
    store = mod("store").open_store(str(tmp_path / "n"))
    mod("loader").load_grid(
        store, world_grid(step("s-a", rank=1, position=4), step("s-b", rank=2, position=5)), now=LOADED_AT
    )
    try:
        c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
        body = good(person_done(c, "s-a"))
        nodes = {n["node_id"]: n for n in body["patch"]["nodes"]}
        assert "s-b" in nodes and "held" not in nodes["s-b"]
        day = {n["node_id"]: n for n in c.get("/api/day").json()["nodes"]}
        assert "held" not in day["s-b"]
    finally:
        store.close()
