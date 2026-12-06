"""`set_settings` moves the weekly review Habit with the review weekday (architecture 8.2, the `set_settings` row: "the review weekday edits the weekly review Habit's schedule"). Written by the tester; the builder never edits tests/.

Today `set_settings` takes `day_start`, `time_zone` and `ai_reads_why` only. Pinned, on a real first sitting (so the weekly review Habit, role `weekly_review`, exists with the weekday 6.9 gave it, Sunday):
    * the person changing `review_weekday` to `friday` moves that SAME Habit's `schedule_weekdays` to `["friday"]`, writes ONE `changed` event on it (op `set_settings`), makes no second review Habit, leaves the monthly
      revision alone, and the settings hold `review_weekday: friday`;
    * the weekday the Habit already has writes nothing at all (no event, no step of the sequence);
    * an agent, or any call through an AI, changing it is refused like `ai_reads_why` is (`ops/settings.py`: `actor` starting `agent:` or `via` starting `ai:`), with the rule `the_review_weekday_is_the_persons` (derived name), and nothing is written;
      the person's own call is the twin of each refusal.
"""

import pytest
from support_header import open_header
from support_record_and_patch import NOW_MON, counts, new_key

from conftest import mod
from intendora.ops import OpError

RULE = "the_review_weekday_is_the_persons"


class Held:
    """A store with the two review Habits (the weekly one on Monday, the monthly one on the first Monday): what the setup leaves once the routine is kept."""

    def __init__(self, store):
        self.store = store


@pytest.fixture
def s(tmp_path):
    held = Held(open_header(tmp_path / "held"))
    yield held
    held.store.close()


def weekday(store, who="person", via="web", value="friday"):
    return mod("ops.settings").set_settings(
        store, {"review_weekday": value, "idempotency_key": new_key()}, actor=who, via=via, now=NOW_MON
    )


def weekly(store):
    return store.query("MATCH (h:Habit {role: 'weekly_review'}) RETURN h.id AS id, h.schedule_weekdays AS days")


def on_the_habit(store):
    return store.query(
        "MATCH (e:Event)-[:ON]->(h:Habit) WHERE e.op = 'set_settings' RETURN h.role AS role, e.kind AS kind, e.actor AS actor"
    )


def review_habits(store):
    return store.query(
        "MATCH (h:Habit) WHERE h.role IN ['weekly_review', 'monthly_revision'] RETURN h.id AS id, h.role AS role"
    )


@pytest.mark.parametrize("who, via", [("agent:helper", "cli"), ("agent:walker", "ai:c-test"), ("person", "ai:c-test")])
def test_an_agent_or_a_call_through_an_ai_cannot_move_the_review_weekday_but_the_person_can(s, who, via):
    habit = weekly(s.store)
    assert len(habit) == 1 and list(habit[0]["days"]) == ["monday"]  # the grid: Monday
    before = counts(s.store)
    with pytest.raises(OpError) as raised:
        weekday(s.store, who, via)
    assert raised.value.rule == RULE, (raised.value.rule, raised.value.message)
    assert counts(s.store) == before and list(weekly(s.store)[0]["days"]) == ["monday"]
    weekday(s.store, "person", "cli")  # the twin: the person on the command line may
    assert list(weekly(s.store)[0]["days"]) == ["friday"]


def test_the_review_weekday_moves_the_weekly_review_habit_with_one_event_and_makes_no_second_one(s):
    habit = weekly(s.store)
    reviews = sorted((r["id"], r["role"]) for r in review_habits(s.store))
    assert len(habit) == 1 and len(reviews) == 2
    monthly = s.store.query("MATCH (h:Habit {role: 'monthly_revision'}) RETURN properties(h) AS p")[0]["p"]
    before = counts(s.store)
    out = weekday(s.store)
    assert out["ok"] is True
    assert counts(s.store)[0] > before[0]
    moved = weekly(s.store)
    assert [m["id"] for m in moved] == [habit[0]["id"]], "the same Habit, not a second weekly review"
    assert list(moved[0]["days"]) == ["friday"]
    assert sorted((r["id"], r["role"]) for r in review_habits(s.store)) == reviews
    assert s.store.query("MATCH (h:Habit {role: 'monthly_revision'}) RETURN properties(h) AS p")[0]["p"] == monthly
    assert [(e["role"], e["kind"], e["actor"]) for e in on_the_habit(s.store)] == [
        ("weekly_review", "changed", "person")
    ]
    stored = s.store.query("MATCH (x:Settings {key: 'settings'}) RETURN x.review_weekday AS d")[0]["d"]
    assert stored == "friday"


def test_the_weekday_the_habit_already_has_writes_nothing_and_a_different_one_does(s):
    before = counts(s.store)
    out = weekday(s.store, value="monday")  # the Habit is on Monday already
    assert out["ok"] is True
    assert counts(s.store) == before and on_the_habit(s.store) == []
    assert list(weekly(s.store)[0]["days"]) == ["monday"]
    weekday(s.store, value="friday")  # the twin: a different weekday is written
    assert counts(s.store)[0] > before[0] and len(on_the_habit(s.store)) == 1
