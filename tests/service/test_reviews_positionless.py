"""Slice 2l, finding 6: `review_due_today` lists the role Habits (weekly review, monthly revision) whether or not they hold a
position (9.3 amended; EXPERIENCE "Children with no position"). The build grid hangs both on `g-released` with no position, which
the 2i fixture hid by giving them positions 6 and 7. Written by the tester; the builder never edits tests/.

The grid is support_header's `header_grid()`, loaded as it is, then `REMOVE r.position` on the two review links by raw Cypher.
2026-12-07 is the first Monday of December (both reviews), 2026-12-14 the second Monday (the weekly one only), 2026-12-08 a Tuesday
(neither). Each must-refuse sits beside a must-allow twin. A test that passes today is a GUARD and says so.
"""

import pytest
from support_around_centre import by_id, cell_map, main_day, remove_positions_by_cypher
from support_header import CLOCK_MON_14, header_of_door, ids_of, open_header
from support_readiness_and_acknowledge import person_done
from support_record_and_patch import CLOCK_MON, CLOCK_TUE, ORIGIN, good


@pytest.fixture
def store(tmp_path):
    s = open_header(tmp_path / "s")
    remove_positions_by_cypher(s)
    yield s
    s.close()


def on(client, store, clock):
    return client(store, allowed_origins=[ORIGIN], clock=clock)


def test_guard_the_reviews_have_no_square_and_no_position_so_the_case_is_the_real_one(
    store, client
):  # GUARD: passes today
    rows = store.query(
        "MATCH (h:Habit)-[r:SUPPORTS]->(:Node) WHERE h.role IS NOT NULL RETURN h.id AS id, r.position AS p ORDER BY h.id"
    )
    assert rows == [{"id": "h-monthly", "p": None}, {"id": "h-weekly", "p": None}]
    body = main_day(on(client, store, CLOCK_MON))
    assert not ({"h-weekly", "h-monthly"} & set(by_id(body))) and not (
        {"h-weekly", "h-monthly"} & set(cell_map(body).values())
    )


def test_on_the_first_monday_both_reviews_are_due_the_monthly_one_first(store, client):
    due = header_of_door(on(client, store, CLOCK_MON))["review_due_today"]
    assert ids_of(due) == ["h-monthly", "h-weekly"]
    assert [e["title"] for e in due] == ["Monthly revision", "Weekly review"]


def test_on_the_tuesday_neither_is_due(store, client):
    assert header_of_door(on(client, store, CLOCK_TUE))["review_due_today"] == []


def test_on_the_second_monday_only_the_weekly_review_is_due(store, client):
    assert ids_of(header_of_door(on(client, store, CLOCK_MON_14))["review_due_today"]) == ["h-weekly"]


def test_a_review_done_by_the_person_leaves_the_list_and_the_other_stays(store, client):
    mon = on(client, store, CLOCK_MON)
    assert ids_of(header_of_door(mon)["review_due_today"]) == [
        "h-monthly",
        "h-weekly",
    ]  # it was due, so the fall is real
    good(person_done(mon, "h-weekly"))
    assert ids_of(header_of_door(mon)["review_due_today"]) == ["h-monthly"]


def test_the_twin_positioned_reviews_are_still_listed_as_before(
    tmp_path, client
):  # GUARD: passes today (test_header's case)
    s = open_header(tmp_path / "positioned")
    mon = on(client, s, CLOCK_MON)
    assert ids_of(header_of_door(mon)["review_due_today"]) == ["h-monthly", "h-weekly"]
    good(person_done(mon, "h-monthly"))
    good(person_done(mon, "h-weekly"))
    assert header_of_door(mon)["review_due_today"] == []
    s.close()


def test_a_parked_branchs_review_habit_is_not_listed(store, client):
    """Derived: only live role Habits are due. A role Habit hung under the parked Goal, with no position, stays out."""
    store.query(
        "MATCH (h:Habit {id:'h-weekly'})-[r:SUPPORTS]->(:Node) SET r.ended_at = $at RETURN count(r) AS n",
        {"at": "2026-12-01T00:00:00+01:00"},
    )
    store.query(
        "MATCH (h:Habit {id:'h-weekly'}), (p:Goal {id:'g-park'}) CREATE (h)-[:SUPPORTS {reason:'x', rank:1}]->(p) RETURN 1 AS n"
    )
    due = header_of_door(on(client, store, CLOCK_MON))["review_due_today"]
    assert ids_of(due) == ["h-monthly"]
