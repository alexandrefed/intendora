"""Graph setup, lanes 3 and 5: a store whose setup finished on a fixed date, and the moments of the 15 later parts. Written by the tester (g-tester); no builder edits it. Not a test file.

    D0                                the day the setup finished (Saturday 28 November 2026), at 10:00 Europe/Paris
    finished_world(tmp_path, ...)     a `World` whose first sitting was run to `finished` through `save` on D0; `setup_complete_on` is D0
    LATER                             the 15 later parts of the served guide, read from `content/sessions.json`: `{id: part}` (never typed here)
    moment_dates(world)               `{moment name: date}`, derived from each part's `suggested_from` and the guide's `moments` text:
                                        morning_of_day n -> D0 + n;  weekly_review 1 -> the first date at least 5 days after D0 on the weekly review Habit's weekday;
                                        weekly_review 2 -> that date + 7;  monthly_revision 1 -> the first Monday of a month at least 14 days after D0;
                                        on_trigger parts -> `trigger_state(...)` writes what the store records, and the date is the next morning
    run_moment(world, day)            move the clock to `day` 10:00, answer `next` as the AI until `next` is None
                                      -> `Moment(parts, answers, steps)`: the parts met (guide part ids, read from the field or node `next` asked for), every save body, every step's NEEDS
    parts_of(next, world)             which later parts may own this `next` (a field or a node to make): read from each question's `entity` and `stores`, never from a code in `next`

Derived and told to lanes 3 and 5 (the brief gives the moments in words): a nested stored name such as `look_back.successes[].what` is matched by its words (`look_back`, `successes`, `what`), so the table may call it
`successes`, `look_back_successes` or the like; a setting answered through `save` names a field of the table. If a moment's rule below is not the one built, the test names the date it computed.
"""

import datetime
import json
import random
import re
from dataclasses import dataclass, field

from support_g_checks import Snap
from support_g_world import TZ, Person, World, body_for, run_to_finished

from conftest import ROOT

D0 = datetime.date(2026, 11, 28)
GUIDE = json.loads((ROOT / "src" / "intendora" / "content" / "sessions.json").read_text())
SESSIONS = {part["id"]: part for part in GUIDE["sessions"]}
LATER = {
    pid: part
    for pid, part in SESSIONS.items()
    if part.get("moment") and part["moment"] != "first_sitting" and pid in [p["id"] for p in GUIDE["sessions"][7:]]
}
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
ENTITY_TYPE = {
    "centre": "Goal", "related_goal": "Goal", "successor_goal": "Goal", "habit": "Habit", "step": "Step", "quest": "Quest", "milestone": "Milestone",
    "later_idea": "Note", "weekly_review_habit": "Habit",
}  # fmt: skip


def at(day, hour=10):
    return datetime.datetime(day.year, day.month, day.day, hour, 0, tzinfo=TZ)


def finished_world(tmp_path, seed=5, path="one_goal", name="later"):
    (tmp_path / name).mkdir(exist_ok=True)
    world = World.open(tmp_path / name / "store")
    world.clock = at(D0)
    rng = random.Random(f"later-{seed}")
    first = Person(rng, path)
    first.kinds = False  # the draws of these tests are fixed by the seed: every pillar is lasting
    run_to_finished(world, rng, first)
    done = world.state()["settings"].get("setup_complete_on")
    assert done is not None and str(done)[:10] == D0.isoformat(), (
        f"the save that finished the setup wrote setup_complete_on = {done!r}, not {D0}"
    )
    ring = [g for g in world.state()["nodes"] if g["type"] == "Goal" and g.get("role") == "pillar"]
    person = Person(rng, path)
    person.kinds = False
    if len(ring) < 2:  # a second ring goal that does end, so 5.5 (asked only of a goal that does not) can be asked
        body = body_for(world, person, {"type": "Goal", "role": "pillar"}, role="pillar")
        body["reason"] = person.unique("it helps the main goal")  # the link to the centre carries the person's reason
        body["fields"]["lasting"] = True  # a kept-up pillar: its kind is said with it
        world.ai(body)
        run_to_finished(world, rng, person)
        ring = [g for g in world.state()["nodes"] if g["type"] == "Goal" and g.get("role") == "pillar"]
    trigger_state(world, "first_quiet_day")  # the worst-day list is empty again, so quiet-day can re-offer it
    world.rng, world.person = rng, Person(rng, path)
    return world


def words(text):
    return [w for w in re.split(r"[^a-z0-9]+", text.lower()) if w and w not in ("id", "json")]


def stores_match(field_name, stores):
    """A stored name of the guide (`look_back.successes[].what`) is the field `field_name` when the field's words are among the stored name's words, or the other way round (derived)."""
    a, b = set(words(field_name)), set(words(stores))
    return bool(a) and bool(b) and (a <= b or b <= a)


def parts_of(nxt, world):
    """The later parts that may own `nxt`: by the entity and the stored name of each question, never by a code."""
    save = nxt["save"]
    found = []
    if save.get("id") == "settings" and save.get("field") == "worst_day":
        found.append(
            "quiet-day"
        )  # quiet-day has no questions of its own: it re-offers 6.8, the worst-day list (its `asks_also`)
    for pid, part in LATER.items():
        for q in part["questions"]:
            entity_type = ENTITY_TYPE.get(q.get("entity"))
            if "field" in save and q.get("stores") and stores_match(save["field"], q["stores"]):
                found.append(pid)
                break
            if "type" in save and entity_type == save["type"] and q.get("stores") in (None, "title", "text", "result"):
                found.append(pid)
                break
    return found


@dataclass
class Moment:
    parts: list = field(default_factory=list)  # each later part met, once, in the order met
    answers: list = field(default_factory=list)  # (save body, the parts that may own it)
    steps: list = field(default_factory=list)  # every NEEDS read on the way
    first_next: object = None


def run_moment(world, day, max_calls=120):
    world.clock = at(day)
    moment = Moment()
    for _ in range(max_calls):
        needs = world.needs("ai")
        moment.steps.append(needs)
        nxt = needs["next"]
        if moment.first_next is None:
            moment.first_next = nxt
        if nxt is None:
            return moment
        owners = parts_of(nxt, world)
        for pid in owners:
            if pid not in moment.parts:
                moment.parts.append(pid)
        body = body_for(world, world.person, nxt["save"])
        world.ai(body)
        moment.answers.append((body, owners))
    last = [s["next"]["save"] for s in moment.steps[-5:] if s["next"]]
    raise AssertionError(
        f"on {day} answering `next` did not reach the end of the moment in {max_calls} calls; the last five targets: {last}"
    )


def weekly_review_weekday(world):
    """The weekday of the weekly review Habit (6.9's answer), read from the Habit that carries the role `weekly_review`."""
    for n in Snap.of(world.store).nodes:
        if (
            n["type"] == "Habit"
            and "weekly_review"
            in json.dumps({k: v for k, v in n.items() if k in ("role", "title", "schedule")}, default=str).lower()
        ):
            found = [
                w
                for w in WEEKDAYS
                if w in json.dumps({k: v for k, v in n.items() if k.startswith("schedule")}, default=str).lower()
            ]
            if found:
                return WEEKDAYS.index(found[0])
    raise AssertionError(
        "no Habit with the role weekly_review and a weekday: the first sitting did not store 6.9's answer where a Habit's schedule is"
    )


def moment_dates(world):
    weekday = weekly_review_weekday(world)
    first_weekly = next(
        D0 + datetime.timedelta(days=n) for n in range(5, 13) if (D0 + datetime.timedelta(days=n)).weekday() == weekday
    )
    monthly = next(
        D0 + datetime.timedelta(days=n)
        for n in range(14, 80)
        if (D0 + datetime.timedelta(days=n)).weekday() == 0 and (D0 + datetime.timedelta(days=n)).day <= 7
    )
    return {
        "morning_1": D0 + datetime.timedelta(days=1), "morning_2": D0 + datetime.timedelta(days=2), "morning_3": D0 + datetime.timedelta(days=3),
        "first_quiet_day": D0 + datetime.timedelta(days=2), "weekly_review_1": first_weekly, "weekly_review_2": first_weekly + datetime.timedelta(days=7), "monthly_revision_1": monthly,
    }  # fmt: skip


MOMENT_OF = {  # which of the dates above each later part waits for (read from `suggested_from`, once, by hand: the guide's own data has it as text and objects)
    "morning-1": "morning_1", "morning-2": "morning_2", "morning-3": "morning_3",
    "cost-and-obstacles": "weekly_review_1", "how-possible": "weekly_review_1", "routine-after-a-week": "weekly_review_1",
    "ring-check": "weekly_review_1", "next-goals": "weekly_review_1", "what-waits": "weekly_review_1", "quiet-day": "first_quiet_day",
    "two-weeks-in": "weekly_review_2", "help": "weekly_review_2",
    "month-choice": "monthly_revision_1", "ongoing-target": "monthly_revision_1", "next-step-unclear": "weekly_review_1",
}  # fmt: skip


def the_guide_agrees_with_the_table_above():
    """A check of this file against the guide: the 15 parts, each with its moment name from `suggested_from`."""
    problems = []
    for pid, part in LATER.items():
        given = part.get("suggested_from") or {}
        want = MOMENT_OF.get(pid)
        if want is None:
            problems.append(f"{pid} has no moment in the tester's table")
        elif "morning_of_day" in given and want != f"morning_{given['morning_of_day']}":
            problems.append(f"{pid}: the guide says morning {given['morning_of_day']}")
        elif part["moment"] == "second_weekly_review" and want != "weekly_review_2":
            problems.append(f"{pid}: the guide says the second weekly review")
        elif part["moment"] == "first_monthly_revision" and want != "monthly_revision_1":
            problems.append(f"{pid}: the guide says the first monthly revision")
    return problems


def trigger_state(world, what):
    """Write what the store records for a trigger (derived; the brief names the triggers, not how they are stored): `first_quiet_day` leaves the worst-day list empty."""
    if what == "first_quiet_day":
        world.set_setting("worst_day", [])
    return world
