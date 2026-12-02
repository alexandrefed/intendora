"""Slice 2m, review finding 1 (service side): a Milestone with a second, unpositioned link to the centre Goal. Written by the tester;
the builder never edits tests/.

The page needs `?centre=<that Milestone>` on its read and its writes (it decides by what grid it shows, not by the breadcrumb's length).
These tests pin what the service gives it; GUARDS that must pass today and keep passing are marked. The page itself is pinned in
test_page_static_2m.py and tests/browser/test_nested_centre_browser_2m.py.
"""

import pytest
from support_around_centre import around, by_id, difference, main_day
from support_record_and_patch import CLOCK_MON, ORIGIN, good
from support_two_doors import browser_grid, done_with_centre, open_grid, p11_grid


@pytest.fixture
def store(tmp_path):
    s = open_grid(tmp_path / "s", p11_grid())
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def test_the_milestone_has_a_two_crumb_breadcrumb_and_is_still_a_grid_of_its_own(
    mon,
):  # GUARD: the premise of the finding
    crumbs = mon.get("/api/grid/m-p1").json()["breadcrumb"]
    assert crumbs == ["g-centre", "m-p1"], crumbs


def test_the_read_around_the_milestone_holds_its_step_with_full_state_and_the_plain_read_does_not(mon):  # GUARD
    plain = by_id(main_day(mon))
    assert "s-shared" not in plain, "the twin: the plain read does not hold the Step, so the page must name the grid"
    step = by_id(around(mon, "m-p1"))["s-shared"]
    assert step["target"] == 1 and step["done_today"] == 0 and "done" in step["actions"], step


def test_a_done_with_the_centre_patches_the_step_exactly_as_the_read_around_it(mon):  # GUARD
    before = around(mon, "m-p1")
    body = good(done_with_centre(mon, "s-shared", "m-p1"))
    after = around(mon, "m-p1")
    got = {n["node_id"]: n for n in body["patch"]["nodes"]}
    assert (
        got == difference(before, after) and got["s-shared"]["done_today"] == 1 and "undo" in got["s-shared"]["actions"]
    )


def test_a_done_without_the_centre_patches_nothing_about_the_step(mon):  # GUARD: why the page must send the centre
    body = good(done_with_centre(mon, "s-shared"))
    assert "s-shared" not in {n["node_id"] for n in body["patch"]["nodes"]}


def test_the_browser_grid_loads_and_holds_a_done_button_on_the_top_sheet(
    tmp_path, client
):  # GUARD: the grid the browser tests use
    s = open_grid(tmp_path / "b", browser_grid())
    try:
        c = client(s, allowed_origins=[ORIGIN], clock=CLOCK_MON)
        top = by_id(main_day(c))
        assert "done" in top["h-top"]["actions"] and "s-ai" not in top
        assert c.get("/api/grid/m-p1").json()["breadcrumb"] == ["g-centre", "m-p1"]
        assert "done" in by_id(around(c, "m-p1"))["s-shared"]["actions"]
    finally:
        s.close()
