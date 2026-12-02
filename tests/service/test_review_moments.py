"""The setup's review parts are offered at their moments: the first weekly review on the review day five or more days after the first sitting
(the script's moment first_weekly_review), the second after it, the monthly revision on its day fourteen or more days on. Written by the lead
(no tester could run on 30 Nov).

The fault, seen in the rehearsal of 30 Nov (part 2b, day 7, the review day): header.setup.next_session was None and the AI's read offered nothing,
because the waiting part knew only the mornings and the quiet day. "Is today the review day" is the review Habit's own schedule
(schedule.habit_target), the rule the header's review_due_today reads.
"""

from datetime import UTC, timedelta

import pytest
from support_keepv2 import Sitting
from support_record_and_patch import NOW_MON
from support_setup_drafts_and_tools import body
from support_setup_drafts_and_tools import save as raw_save

from conftest import mod
from intendora import content, schedule
from intendora import queries as q

MORNINGS = ("morning-1", "morning-2", "morning-3", "quiet-day")


@pytest.fixture
def finished(tmp_path):
    s = Sitting(tmp_path / "sitting")
    s.through("routine:new:4.1.1")
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
    yield s
    s.close()


def settings_with(store, *kept):
    props = store.query("MATCH (n:Settings) RETURN properties(n) AS p")[0]["p"]
    return {**props, "setup_kept": [*(props.get("setup_kept") or []), *kept]}


def review_days(store, role, start, span=40):
    habits = [r["props"] for r in store.query(q.ROLE_HABITS) if r["props"].get("role") == role]
    assert habits, f"the sitting made no {role} Habit"
    days = [start + timedelta(days=n) for n in range(span)]
    return [d for d in days if any(schedule.habit_target(h, d) > 0 for h in habits)]


def waiting(store, settings, day):
    part = mod("ops.setup_read").waiting_part(content.load_script(), settings, store.query, day)
    return part["id"] if part else None


def test_on_the_first_review_day_five_days_on_the_first_weekly_review_is_offered(finished):
    sitting_day = NOW_MON.date()
    day = next(d for d in review_days(finished.store, "weekly_review", sitting_day) if (d - sitting_day).days >= 5)
    assert waiting(finished.store, settings_with(finished.store, *MORNINGS), day) == "cost-and-obstacles"  # must-match


def test_on_a_day_that_is_not_a_review_day_nothing_is_offered(finished):
    sitting_day = NOW_MON.date()
    review = set(review_days(finished.store, "weekly_review", sitting_day))
    day = next(sitting_day + timedelta(days=n) for n in range(5, 20) if sitting_day + timedelta(days=n) not in review)
    assert (
        waiting(finished.store, settings_with(finished.store, *MORNINGS), day) is None
    )  # twin: the review waits for its day


def test_a_review_day_before_five_days_offers_nothing(finished):
    sitting_day = NOW_MON.date()
    early = [d for d in review_days(finished.store, "weekly_review", sitting_day) if 0 < (d - sitting_day).days < 5]
    if early:  # the week's review day falls inside the first four days: still too early
        assert waiting(finished.store, settings_with(finished.store, *MORNINGS), early[0]) is None


SECOND_REVIEW_BEFORE = (
    "cost-and-obstacles",
    "how-possible",
    "routine-after-a-week",
    "ring-check",
    "next-goals",
    "what-waits",
    "two-weeks-in",
    "help",
)


def test_on_the_second_weekly_review_the_part_for_each_live_goal_is_offered_with_its_goal(finished):
    """Rehearsal 30 Nov, day 14: after `help` was skipped, `after-this-goal` (one run per live goal with an end) was never offered: the moment's
    loop only knew parts about the centre. It is offered for a live goal whose run is not kept, and the read with no part names that goal."""
    sitting_day = NOW_MON.date()
    day = next(d for d in review_days(finished.store, "weekly_review", sitting_day) if (d - sitting_day).days >= 12)
    settings = settings_with(finished.store, *MORNINGS, *SECOND_REVIEW_BEFORE)
    assert waiting(finished.store, settings, day) == "after-this-goal"  # must-match
    finished.store.query("MATCH (s:Settings) SET s.setup_kept = $k RETURN count(s) AS n", {"k": settings["setup_kept"]})
    from datetime import datetime, time

    from support_setup_drafts_and_tools import read

    pos = read(finished.store, who=finished.who, now=datetime.combine(day, time(10), tzinfo=UTC))["position"]
    live = {r["id"] for r in finished.store.query("MATCH (g:Goal) WHERE g.live = true RETURN g.id AS id")}
    assert pos["session"] == "after-this-goal" and pos["scope"] in live, pos


def test_the_successor_named_after_this_goal_is_asked_how_it_helps(finished):
    """Rehearsal 30 Nov, day 14: after 5.5 named what comes after the hull, 5.r (`How does this help ...?`, the part's asks_also for `new:5.5.0`)
    was never asked: the read's list of new things did not hold the successor."""
    from support_setup_drafts_and_tools import body, read
    from support_setup_drafts_and_tools import save as raw_save

    finished.learn_ids()
    hull = finished.ids["new:4.1.1"]
    later = NOW_MON + timedelta(days=14)
    raw_save(
        finished.store,
        {**body("5.5", "Sail her to the islands.", scope=hull), "session": "after-this-goal"},
        finished.who,
        now=later,
    )
    pos = read(finished.store, session="after-this-goal", scope=hull, who=finished.who, now=later)["position"]
    assert pos["question_id"] == "5.r" and pos["item"] == "new:5.5.0", pos  # must-match
