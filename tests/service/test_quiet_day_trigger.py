"""The worst-day list (part `quiet-day`) comes after the mornings. Ported from the draft-and-session version onto the one next-step function.

Covered by the tester's test_g_later_parts.py, so not repeated here: `quiet-day` is offered at its moment and not the day before
(`test_a_later_part_is_next_at_its_moment_and_not_the_day_before[quiet-day]`) and, once answered, `next` is empty (`test_after_the_whole_moment_nothing_is_left_to_answer`), so a kept list is not offered again.
"""

from datetime import timedelta

from support_g_after_setup import D0, at, finished_world, parts_of


def test_the_mornings_still_come_first(tmp_path):
    world = finished_world(tmp_path)
    try:
        world.clock = at(D0 + timedelta(days=3))
        nxt = world.needs("ai")[
            "next"
        ]  # the mornings were not answered: the first of them is next, not the worst-day list
        assert nxt is not None and "morning-1" in parts_of(nxt, world) and "quiet-day" not in parts_of(nxt, world)
    finally:
        world.close()
