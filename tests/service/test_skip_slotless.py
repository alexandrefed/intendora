"""The day offers only keys that make sense: a Habit with no time slots today is not offered `skip`, a Habit with slots is offered `skip_time_slot`. Written by the tester; the builder never edits tests/.

Source: the step 7 review, finding 3, as the coordinator settled it: a Habit is skipped one time slot at a time (`test_record.py::test_a_habit_cannot_be_skipped_without_a_time_slot` pins the refusal, which stays as it is; EXPERIENCE.md: a pending slot offers `Done` or
`Skip time slot`, and skipping a slot never lowers N). So the bug is `ops/day.py` offering `skip` to a Habit with no slots, not `record_event`'s refusal.
Pinned (the day grid of support_record_and_patch, Monday 7 Dec 2026):
  * a Habit with NO time slots today (`h-daily`, `h-weekdays`, `h-monthly`): `skip` is not offered (nor `skip_time_slot`), `done` still is and is accepted;
  * a Habit that HAS slots today (`h-slots`, `h-count2`): `skip_time_slot` is offered and `skip` is not; each pending slot can be skipped by name (accepted);
  * a Step (`s-placed`) still offers `skip` and takes it (the twin: only the Habit changes);
  * the refusal of a Habit skip with no slot is unchanged: `a_habit_skips_a_time_slot`, nothing written (a twin of the test in test_record.py, so a fix that removes the refusal fails here too).
"""

import pytest
from support_record_and_patch import CLOCK_MON, ORIGIN, bad, counts, day_body, good, nodes_of, open_loaded, record

SLOTLESS = ["h-daily", "h-weekdays", "h-monthly"]
SLOTTED = ["h-slots", "h-count2"]
WORDS = "A Habit is skipped one time slot at a time. Name the slot."


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


def state(store, node_id):
    return nodes_of(day_body(store))[node_id]


@pytest.mark.parametrize("node_id", SLOTLESS)
def test_a_habit_with_no_slots_today_is_not_offered_skip_but_still_done(mon, store, node_id):
    s = state(store, node_id)
    assert s["time_slots"] == [], s["time_slots"]
    assert "skip" not in s["actions"] and "skip_time_slot" not in s["actions"], s["actions"]
    assert "done" in s["actions"], s["actions"]
    out = good(record(mon, "done", node_id))  # the twin: what it is offered works
    assert [e["kind"] for e in out["events"]] == ["done"]


@pytest.mark.parametrize("node_id", SLOTTED)
def test_a_habit_with_slots_today_is_offered_skip_time_slot_and_not_skip_and_each_pending_slot_can_be_skipped(
    tmp_path, client, node_id
):
    store = open_loaded(tmp_path / f"s-{node_id}")
    try:
        mon = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)
        s = state(store, node_id)
        pending = [t["name"] for t in s["time_slots"] if t["status"] == "pending"]
        assert pending and "skip_time_slot" in s["actions"] and "skip" not in s["actions"], s["actions"]
        assert "done" in s["actions"]
        for name in pending:
            good(record(mon, "skipped", node_id, time_slot=name))
        after = state(store, node_id)
        assert [t["status"] for t in after["time_slots"] if t["name"] in pending] == ["skipped"] * len(pending)
        assert after["done_today"] == 0
    finally:
        store.close()


def test_a_step_is_still_offered_skip_and_takes_it(mon, store):
    s = state(store, "s-placed")
    assert "skip" in s["actions"], s["actions"]
    good(record(mon, "skipped", "s-placed"))


@pytest.mark.parametrize("node_id", [*SLOTLESS, *SLOTTED])
def test_the_refusal_of_a_habit_skip_with_no_slot_is_unchanged(mon, store, node_id):
    before = counts(store)
    bad(record(mon, "skipped", node_id), 422, "a_habit_skips_a_time_slot", field="time_slot", message=WORDS)
    assert counts(store) == before
