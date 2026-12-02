"""What a part asks also (`asks_also`) is asked of the thing the part names: the act for others of 6.6 gets 1.5's questions (item `new:6.6.0`),
each goal added at the ring check gets 4.3 (`new:4.10.<n>`); and the daily routine after a week asks 6.2 of the person's Habits only, never of
the weekly review or monthly revision Habit. Written by the lead (no tester could run on 30 Nov).

The faults, seen in the rehearsal of 30 Nov (part 2b, day 7): the read offered nothing after 6.6, so ChatGPT never asked the act's link, minimum
and target, and Keep held the act back (its draft still waiting after Keep); and 6.2 was asked of the two review Habits.
"""

from datetime import timedelta

import pytest
from support_keepv2 import Sitting
from support_record_and_patch import NOW_MON
from support_setup_drafts_and_tools import body, read
from support_setup_drafts_and_tools import save as raw_save

from conftest import mod
from intendora import queries as q

LATER = NOW_MON + timedelta(days=7)


@pytest.fixture
def week(tmp_path):
    s = Sitting(tmp_path / "sitting")
    s.through("routine:new:4.1.1")
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
    yield s
    s.close()


def at(s, session, scope=None):
    return read(s.store, session=session, scope=scope, who=s.who, now=LATER)


def save(s, session, qid, value=None, **what):
    return raw_save(s.store, {**body(qid, value, **what), "session": session}, s.who, now=LATER)


def role_habits(s):
    return {r["props"]["id"] for r in s.store.query(q.ROLE_HABITS) if r["props"].get("role")}


def answer_6_2(s):
    asked = []
    for _ in range(20):
        pos = at(s, "routine-after-a-week")["position"]
        if pos["question_id"] != "6.2":
            return asked, pos
        asked.append(pos["item"])
        save(s, "routine-after-a-week", "6.2", "Steadier days.", item=pos["item"])
    raise AssertionError("6.2 never ended")


def test_6_2_is_asked_of_the_persons_habits_not_the_review_habits(week):
    roles = role_habits(week)
    assert roles, "the sitting made no review Habit"
    asked, _ = answer_6_2(week)
    assert asked, "6.2 was asked of no Habit"
    assert not set(asked) & roles, asked  # must-match: the weekly review and monthly revision are not asked


def test_the_act_for_others_of_6_6_is_asked_its_link_minimum_and_target(week):
    answer_6_2(week)
    save(week, "routine-after-a-week", "6.6", "Make Mum's tea when I get in and sit with her for five minutes.")
    pos = at(week, "routine-after-a-week")["position"]
    assert pos["question_id"] == "6.n1" and pos["item"] == "new:6.6.0", pos  # must-match: 1.5's questions, of the act


def test_a_skipped_act_asks_nothing_more(week):
    answer_6_2(week)
    save(week, "routine-after-a-week", "6.6", "Skip")
    pos = at(week, "routine-after-a-week")["position"]
    assert pos["question_id"] == "6.7a", pos  # twin: no act, no follow-ups


def test_a_goal_added_at_the_ring_check_is_asked_its_reason(week):
    run = at(week, "ring-check")["position"]["scope"]
    save(week, "ring-check", "4.10", {"choice": "Add one", "title": "my body", "position": 6}, item="1", scope=run)
    save(week, "ring-check", "4.10", that_is_all=True, item="end", scope=run)
    pos = at(week, "ring-check")["position"]
    assert pos["question_id"] == "4.3" and pos["item"] == "new:4.10.1", pos  # must-match: 4.3 of the goal added
    save(week, "ring-check", "4.3", "My back needs it.", item="new:4.10.1", scope=run)
    assert at(week, "ring-check")["position"]["question_id"] != "4.3"
