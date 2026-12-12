"""Lane A of 0.3.9, the tester's shared world for the end of the setup. Written by the tester; no builder edits it. Not a test file.

One setup, driven through the app's own questions with invented people, on a known clock (a Wednesday, the weekly review on a Monday).
It answers the two end questions when the build asks them (the offer to break down another pillar and the first-day question), so a test that is
not about them survives their arrival.

    sitting(tmp_path, pillars=2, ...)   a Sitting: the world, the pillars' titles and ids, the answer of the save that finished the setup (when it did)
    answer_end(world)                  answer whatever end question is next: "Go to my grid", then the first-day question in words
    add_pillar / break_down            more nodes by direct saves, once a setup is finished
    closing_words(world)               the `start` words of a read
"""

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from support_g_world import TZ, Person, World, answer_next

from conftest import mod

WEDNESDAY = datetime(2026, 12, 9, 10, 0, tzinfo=TZ)
TOMORROW_WORDS = "Tomorrow at seven, at the kitchen table"
CLOSING_START = "Your setup is saved."
EVERY_DAY = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def first_review_day(clock, weekday=0):
    """The first day on or after five days from the clock's day that falls on `weekday` (0 is Monday): the day the closing words name."""
    day = clock.date() + timedelta(days=5)
    return day + timedelta(days=(weekday - day.weekday()) % 7)


def said_day(day):
    """`Monday 14 December`: the weekday, the day number, the month, in English."""
    return f"{day:%A} {day.day} {day:%B}"


@dataclass
class Sitting:
    world: object
    finishing: dict = None  # the answer of the save that finished the setup
    calls: int = 0
    stopped: dict = None  # the question the drive stopped at (`stop_at`)
    rng: object = None  # the random generator and the invented person, to go on answering from where the drive stopped
    person: object = None
    asked: list = field(default_factory=list)  # the field of each question answered, in order

    @property
    def pillars(self):
        """[{"id", "title"}], in the order they were named."""
        return [{"id": n["id"], "title": n["title"]} for n in pillar_ids(self.world)]


def pillar_ids(world):
    return [n for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "pillar"]


def add_pillar(world, title, *, broken=False):
    """A lasting pillar with its reason, by direct saves (the person names it in the chat)."""
    made = world.ai(
        {
            "type": "Goal",
            "fields": {"title": title, "role": "pillar", "lasting": True},
            "reason": f"{title} matters to the person",
        }
    )["result"]["node"]["id"]
    if broken:
        break_down(world, made)
    return made


def break_down(world, pillar_id, *, title=None):
    """A complete Milestone under the pillar: something sits under it, so it is live."""
    title = title or f"First finish line {pillar_id[-5:]}"  # 28 characters at most: an AI saves a short title
    return world.ai(
        {
            "type": "Milestone",
            "under": pillar_id,
            "fields": {"title": title, "target_date": "2027-02-07", "test_of_done": f"{title} is on paper"},
            "reason": f"{title} moves the pillar forward",
        }
    )["result"]["node"]["id"]


def answer_end(world, nxt):
    """Answer an end question when `nxt` is one; return the answer of the save, or None when `nxt` is not one. The offer: go to the grid. The first-day question: words."""
    field_name = (nxt["save"] or {}).get("field")
    if field_name == "grid_chosen_on":
        return world.ai({"id": "settings", "fields": {"grid_chosen_on": world.clock.date().isoformat()}})
    if field_name == "grid_time_and_place":
        return world.ai({"id": "settings", "fields": {"grid_time_and_place": TOMORROW_WORDS}})
    return None


def _is(world, save, wanted):
    """`wanted` is a field name, or `("Milestone", "target_date")`: a field of a node of that type."""
    if callable(wanted):
        return wanted(save)
    if isinstance(wanted, str):
        return save.get("field") == wanted
    node_type, name = wanted
    node = next((n for n in world.state()["nodes"] if n["id"] == save.get("id")), None)
    return save.get("field") == name and node is not None and node["type"] == node_type


def sitting(
    tmp_path,
    *,
    pillars=2,
    name="graph",
    weekday="monday",
    clock=WEDNESDAY,
    address=None,
    seed="end",
    stop_at=None,
    tomorrow_first=False,
):
    """A setup with `pillars` pillars named, the first broken down, driven through `next` until it says `finished`.

    The weekly review is on `weekday`. `address` is the app address the store is given (None: the store has none).
    `stop_at` is a field name, a (node type, field name), or a function of the next question's `save`: the drive stops, answering nothing, when the next question saves that field. `tomorrow_first`: the first-day
    words are saved before the first question, so the build never has to ask them at the end.
    """
    world = World.open(tmp_path / name)
    world.clock = clock
    if address:
        world.store.addresses = {"app": address, "connector": None, "graph": str(world.store.path)}
    rng = random.Random(seed)
    person = Person(rng, "one_goal")
    person.kinds = False
    made = Sitting(world, rng=rng, person=person)
    if tomorrow_first:
        world.page({"id": "settings", "fields": {"grid_time_and_place": TOMORROW_WORDS}})
    for _ in range(400):
        nxt = world.needs()["next"]
        if nxt is None:
            break
        save = nxt["save"]
        made.asked.append(save.get("field") or save.get("type"))
        if stop_at and _is(world, save, stop_at):
            made.stopped = nxt
            break
        ended = answer_end(world, nxt)
        if ended is not None:
            made.finishing, made.calls = ended, made.calls + 1
            continue
        if save.get("field") == "start_goal":
            chosen = pillar_ids(world)
            while len(chosen) < pillars:
                add_pillar(world, f"Second front number {len(chosen) + 1}")
                chosen = pillar_ids(world)
            world.ai({"id": "settings", "fields": {"start_goal": chosen[0]["id"]}})
        elif save.get("field") == "schedule":  # every day, so that the clock's day has an open square to start with
            made.finishing = world.ai({"id": save["id"], "fields": {"schedule": list(EVERY_DAY)}})
        elif save.get("field") == "review_weekday":
            made.finishing = world.ai({"id": "settings", "fields": {"review_weekday": weekday}})
        else:
            made.finishing = answer_next(world, rng, person)["out"]
        made.calls += 1
    return made


def closing_words(world):
    return world.needs("ai")["start"]


def in_a_read(world, work):
    """Run `work(query, ctx)` inside a read job, as the person on the page."""
    return mod("ops.run").read(world.store, actor="person", via="web", now=world.clock, work=work)


def start_here(world):
    """The title of the first key of the day, read from the day's own projection (`day.first_key`, the page's own rule): what the closing words must name. Fails when the world has none."""

    def work(query, ctx):
        day = mod("ops.day").project(query, ctx, ctx.today())
        first = mod("ops.day").first_key(
            day["nodes"]
        )  # the key the page raises first; a Milestone is named by its next Step
        return [(first.get("next_step") or first)["title"]] if first else []

    found = in_a_read(world, work)
    assert len(found) == 1, f"the world should have a first key on Today, it has {found}"
    return found[0]
