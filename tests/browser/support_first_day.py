"""The first day on the page, for the calendar-file tests: a store whose setup is finished (run through `save` alone), and the walk to the last question (8.5)."""

import random
from pathlib import Path

from support_g_after_setup import D0, at
from support_g_world import Person, World, answer_next


def finished_setup(path):
    """A setup run as the AI runs it, through `save` alone, until it is finished on D0: the first day opens by itself."""
    world = World.open(Path(path))
    world.clock = at(D0)
    rng, person = random.Random("first-day"), Person(random.Random("first-day"), "one_goal")
    for _ in range(300):
        needs = world.needs("ai")
        if needs["finished"]:
            return world
        assert needs["next"] is not None, "not finished and nothing next"
        answer_next(world, rng, person)
    raise AssertionError("the setup never finished")


def first_day_store(due=True):
    """`build(path)` for `service(...)`; `due` is kept for the callers."""

    def build(path):
        world = finished_setup(path)
        build.world = world
        return world.store

    return build


def square(p, node_id):
    return p.page.locator(f'.board [data-node="{node_id}"]').first


def press(p, node_id, action):
    """Tap a square, then the key `action` of its panel."""
    p.tap(square(p, node_id))
    dialog = p.page.locator('[role="dialog"]')
    p.expect(dialog).to_be_visible()
    key = dialog.locator(f'button[data-action="{action}"]')
    p.expect(key).to_have_count(1)
    p.tap(key)


def the_first_day_is_open(p):
    """A finished setup opens the first day by itself."""
    p.expect(p.page.locator("#first-day")).to_be_visible()


def to_the_last_question(p):
    """The first day is open, then the first Done on the day's Habit: the last question shows."""
    the_first_day_is_open(p)
    habit = p.page.eval_on_selector(".board [data-node][data-type='habit']", "e => e.dataset.node")
    press(p, habit, "done")
    p.expect(p.page.locator('#first-day [data-question="8.5"]')).to_be_visible()
