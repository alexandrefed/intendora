"""The end of the first sitting asks the worst-day list once, the weekly review day can be left for later, and the time line offers two days.

Every setup is invented and runs through the app's own questions (`support_setup_end.sitting`). A question's words are read from the guide, never typed.
The worst-day question (6.8) is optional: the end of the sitting offers it once, "Not yet known" ends it, and the first weekly review offers it again.
The weekly review day (6.9) is a reminder, never a lock: left for later, it is not posed again and the setup can finish, while the list of what is missing still names it.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_sitting_end_worst_day_and_review_day.py -q -p no:cacheprovider
"""

from support_g_world import NOT_YET_KNOWN, World, answer_next
from support_setup_end import answer_end, sitting

from conftest import mod

ADDRESS = "https://phone.example.org"
END_FIELDS = ("worst_day", "grid_chosen_on", "grid_time_and_place")
NEW_LAST_SENTENCE = (
    'On "I don\'t know" for the minutes or the days a week, say once that you start with 15 minutes on 5 days, save that, and say it can change any time. '
    "For the weekly day, offer two days that fit their week; leaving it for later is a full answer, saved as Not yet known, and the reviews then wait until a day is chosen."
)


def asked(qid):
    """One question of the guide, as the script holds it."""
    for part in mod("content").load_script()["sessions"]:
        for q in part["questions"]:
            if q["id"] == qid:
                return q
    raise AssertionError(f"the guide has no question {qid}")


def the_field(nxt):
    return ((nxt or {}).get("save") or {}).get("field")


def to_the_end(tmp_path, *, name="graph", pillars=1, review_day_left=False, worst_day="answered"):
    """A one-pillar setup driven through the app's own questions until the next one is a question of the sitting's end (or none is left).

    The worst-day question comes in the middle of the sitting, while other things are still required, so on its way it is answered as `worst_day` says:
    "answered" (a real list of the person's Habits), "left" (`Not yet known`, which the end then does not pose again) or "skipped" (answered `Not yet known`
    and taken back once nothing is required: the AI that saved the other answers first, so the question never came in the middle).
    `review_day_left`: the weekly review day is left for later, in the person's own store, the way the saves of the AI keep it.
    """
    made = sitting(tmp_path, pillars=pillars, name=name, stop_at="worst_day", address=ADDRESS)
    world = made.world
    assert made.stopped is not None, f"the setup never reached the worst-day question: it asked {made.asked}"
    if review_day_left:
        world.set_setting("not_yet_known", ["review_weekday"])
    for _ in range(80):
        nxt = world.needs("ai")["next"]
        if nxt is None:
            break
        field = the_field(nxt)
        if field == "worst_day" and worst_day == "answered":
            habits = [n["id"] for n in world.state()["nodes"] if n["type"] == "Habit" and not n.get("role")]
            world.ai({"id": "settings", "fields": {"worst_day": habits}})
        elif field == "worst_day":
            world.ai({"id": "settings", "fields": {"worst_day": NOT_YET_KNOWN}})
        elif field in ("grid_chosen_on", "grid_time_and_place"):
            break
        elif field == "review_weekday" and review_day_left:
            raise AssertionError("the review day was posed again although it was left for later")
        else:
            answer_next(world, made.rng, made.person)
    if worst_day == "skipped":
        left = [x for x in world.state()["settings"].get("not_yet_known", []) if x != "worst_day"]
        world.set_setting("not_yet_known", left)
    return made


# ---------------------------------------------------------------- the worst-day list
def test_worst_day_list_is_offered_once_before_the_end(tmp_path):
    world = to_the_end(tmp_path, worst_day="skipped").world
    needs = world.needs("ai")
    nxt = needs["next"]
    assert nxt is not None and nxt["save"] == {"id": "settings", "field": "worst_day"}, (
        f"the first question at the end is {nxt and nxt['save']}, not the worst-day list"
    )
    assert nxt["not_yet_known"] is True
    assert needs["finished"] is False
    assert asked("6.8")["text"] in nxt["say"]


def test_leaving_the_worst_day_list_moves_on(tmp_path):
    world = to_the_end(tmp_path, worst_day="skipped").world
    assert the_field(world.needs("ai")["next"]) == "worst_day", "the end never offered the worst-day list"
    world.ai({"id": "settings", "fields": {"worst_day": NOT_YET_KNOWN}})
    after = world.needs("ai")["next"]
    assert the_field(after) in ("grid_chosen_on", "grid_time_and_place"), after and after["save"]
    for _ in range(4):
        nxt = world.needs("ai")["next"]
        if nxt is None or answer_end(world, nxt) is None:
            break
    needs = world.needs("ai")
    assert needs["finished"] is True
    assert "the worst-day list" not in needs["guide"]["for_you"]["still_missing"]


def test_no_habit_no_worst_day_question(tmp_path):
    world = World.open(tmp_path / "bare")
    try:
        world.ai({"type": "Goal", "fields": {"title": "Row across the lake", "role": "centre"}})
        needs = world.needs("ai")
        assert the_field(needs["next"]) != "worst_day"
        assert "the worst-day list" not in needs["guide"]["for_you"]["still_missing"]
    finally:
        world.close()


def test_worst_day_answered_earlier_is_not_posed_again(tmp_path):
    world = to_the_end(tmp_path, worst_day="answered").world
    nxt = world.needs("ai")["next"]
    assert the_field(nxt) != "worst_day", f"the worst-day list was posed again: {nxt and nxt['save']}"
    assert world.state()["settings"].get("worst_day"), "the list was answered on the way"


# ---------------------------------------------------------------- the weekly review day
def test_review_day_left_for_later_is_not_posed_again(tmp_path):
    world = to_the_end(tmp_path, review_day_left=True, worst_day="left").world
    for _ in range(4):
        nxt = world.needs("ai")["next"]
        assert the_field(nxt) != "review_weekday", f"the review day was posed again: {nxt['save']}"
        if nxt is None or answer_end(world, nxt) is None:
            break
    needs = world.needs("ai")
    assert needs["finished"] is True
    assert "the weekly review day" in needs["guide"]["for_you"]["still_missing"]


# ---------------------------------------------------------------- the time line
def test_the_time_and_the_weekly_day_questions_carry_their_fallbacks_in_the_script(tmp_path):
    """The time line left the packet: the question of the time (6.7a, where the first steps are sized) carries the 15 minutes on 5 days fallback, the weekly day's (6.9) the two days."""
    import json
    from pathlib import Path

    from conftest import mod

    script = json.loads((Path(mod("content").__file__).parent / "sessions.json").read_text())
    notes = {q["id"]: q["ai_note"] for p in script["sessions"] for q in p["questions"]}
    assert "15 minutes on 5 days, save that" in notes["6.7a"] and "and Sunday" not in notes["6.7a"]
    assert "offer two days that fit" in notes["6.9"] and "Not yet known" in notes["6.9"]
    world = World.open(tmp_path / "time")
    try:
        world.ai({"type": "Goal", "fields": {"title": "Row across the lake", "role": "centre"}})
        assert not any(r.startswith("No time is saved yet") for r in world.needs("ai")["guide"]["for_you"]["reminders"])
    finally:
        world.close()


# ---------------------------------------------------------------- a Habit's days
def test_a_habits_days_question_takes_not_yet_known_and_the_save_accepts_it(tmp_path):
    made = sitting(tmp_path, pillars=1, stop_at="schedule", address=ADDRESS)
    world, nxt = made.world, made.stopped
    assert nxt is not None, f"the setup never asked a Habit's days: it asked {made.asked}"
    assert nxt["not_yet_known"] is True
    world.ai({"id": nxt["save"]["id"], "fields": {"schedule": NOT_YET_KNOWN}})
    habit = world.node(nxt["save"]["id"])
    assert "schedule" in (habit.get("not_yet_known") or [])
