"""The two effects of a later answer: obstacle plans written as nodes, and the Habits questions asked again on `start_with_fewer`."""

import datetime

from intendora.ops import obstacles, setup_effects


class FakeTx:
    def __init__(self):
        self.calls = []

    def query(self, text, params=None):
        self.calls.append((text, params))
        return []


def test_plans_are_written_as_nodes(monkeypatch):
    seen = []
    monkeypatch.setattr(obstacles, "put_plans", lambda _tx, goal, plans: seen.append((goal, plans)))
    plans = [{"when": "I am tired", "i_will": "walk ten minutes"}]
    setup_effects.after_save(FakeTx(), None, {"id": "g", "type": "Goal", "obstacles": plans}, None)
    assert seen == [("g", plans)]


def test_a_habit_saved_after_the_choice_to_start_with_fewer_marks_the_habits_asked():
    class Tx(FakeTx):
        def query(self, text, params=None):
            super().query(text, params)
            return [{"id": "g"}] if text == setup_effects.ASKING else []

    class Ctx:
        def today(self):
            return datetime.date(2026, 12, 8)

    tx = Tx()
    setup_effects.after_save(tx, Ctx(), {"id": "h", "type": "Habit"}, {"id": "h"})
    assert tx.calls[-1] == (setup_effects.SET_ASKED, {"id": "g", "day": "2026-12-08"})


def test_nothing_else_writes():
    tx = FakeTx()
    setup_effects.after_save(tx, None, {"id": "g", "type": "Goal", "title": "G"}, None)
    setup_effects.after_save(tx, None, {"id": "h", "type": "Habit"}, None)  # a new Habit answers no choice
    assert tx.calls == []
