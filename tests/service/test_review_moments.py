"""The setup's review parts are offered at their moments and at no other: nothing later is next between the mornings and the first weekly review (five or more days after the setup, on the review Habit's weekday),
and nothing between the first weekly review and the second. Ported from the draft-and-session version onto `save` and the one next-step function.

Covered by the tester's test_g_later_parts.py, so not repeated here: the first weekly review is offered at its moment and not the day before
(`test_a_later_part_is_next_at_its_moment_and_not_the_day_before`, every part), the second weekly review offers `after-this-goal`
(removed in GR32: the part after-this-goal is gone).
"""

from datetime import timedelta

from support_g_after_setup import D0, at, finished_world, moment_dates, run_moment


def next_on(world, day):
    world.clock = at(day)
    return world.needs("ai")["next"]


def test_before_the_first_weekly_review_and_between_the_two_nothing_is_offered(tmp_path):
    world = finished_world(
        tmp_path, seed=15
    )  # GR39: the extra reason answers moved the seeded draws; this seed puts the weekly review on the day the test assumes
    try:
        dates = moment_dates(world)
        for n in (1, 2, 3):
            run_moment(world, D0 + timedelta(days=n))  # the mornings are answered
        first, second = dates["weekly_review_1"], dates["weekly_review_2"]
        waiting = [D0 + timedelta(days=n) for n in range(4, (first - D0).days)]
        assert waiting and all(next_on(world, d) is None for d in waiting), (
            "something was offered before the first review day"
        )  # twin of the offer at `first`
        run_moment(world, first)
        between = [first + timedelta(days=n) for n in range(1, (second - first).days)]
        assert all(next_on(world, d) is None for d in between), "something was offered between the two reviews"
    finally:
        world.close()
