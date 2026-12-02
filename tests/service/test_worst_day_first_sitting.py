"""The worst-day list is asked in the first sitting (excellence brief 1, Part A, decision 0015; setup script 2.0.7). Written by the lead.

6.8 moves into the part `routine`, after 6.5b and before 6.9, so a hard day in week one never starts from an empty list. `routine` runs once for each
live goal, so its Keep ADDS this goal's ticked Habits to `settings.worst_day` (a draft Habit's handle becomes the Habit it made) and never removes
another goal's; the note kept is the last one said. `quiet-day` keeps no question of its own: it re-offers 6.8 (`asks_also`) once a quiet day has
passed, only when the list is still empty or 6.8 was left `Not yet known`, and its Keep replaces the list as before. The words are a draft for his veto.
"""

from datetime import timedelta

import pytest
from support_keep_session import inner, keep, settings
from support_keepv2 import HULL_SCOPE, Sitting, block_items, goal_by
from support_record_and_patch import NOW_MON
from support_setup_drafts_and_tools import MARK, body
from support_setup_drafts_and_tools import save as raw_save

from conftest import mod
from intendora import content

GUIDE_BULLET = (
    "- **The worst-day list:** the Habits that, at their minimum, still make a day count. It is asked in the first sitting, once each Habit has its"
    " minimum, so a hard day never starts from an empty list. The person may ask for a day with only that list at any time, on the morning line or"
    " in the menu; after two quiet days the app offers it as well."
)
SHED_TITLE = block_items(HULL_SCOPE)["3"]
KNOTS_TITLE = "Knot practice at bedtime"
MORNINGS = ("morning-1", "morning-2", "morning-3")


def part(pid):
    return next(p for p in content.load_script()["sessions"] if p["id"] == pid)


def test_6_8_is_a_question_of_routine_between_6_5b_and_6_9_and_quiet_day_asks_it_also():
    ids = [q["id"] for q in part("routine")["questions"]]
    assert ids.index("6.8") == ids.index("6.5b") + 1 and ids.index("6.9") == ids.index("6.8") + 1  # must-match
    assert [q["id"] for q in part("quiet-day")["questions"]] == []
    assert part("quiet-day")["asks_also"]["questions"] == ["6.8"]
    holders = [p["id"] for p in content.load_script()["sessions"] if any(q["id"] == "6.8" for q in p["questions"])]
    assert holders == ["routine"]
    assert tuple(map(int, content.load_script()["version"].split("."))) >= (2, 0, 7)
    assert content.check_script(content.load_script()) == []


def test_the_guide_says_it_is_asked_in_the_first_sitting():
    lines = "\n".join(content.guide_sections().values()).split("\n")
    assert GUIDE_BULLET in lines  # must-match: the whole bullet, word for word
    assert not any("It is asked after the first quiet day" in x for x in lines)


@pytest.fixture
def sitting(tmp_path):
    s = Sitting(tmp_path / "real")
    yield s
    s.close()


def routine_with_6_8(s, handle, scope_id, value):
    s.save("routine", scope=handle)
    raw_save(s.store, {**body("6.8", value, scope=scope_id), "session": "routine"}, s.who)
    s.keep("routine", scope=scope_id)


def test_each_goals_routine_adds_its_ticked_habits_to_the_worst_day_list(sitting):
    s = sitting
    s.through("block:new:4.1.1")
    hull = s.ids["new:4.1.1"]
    routine_with_6_8(s, "new:4.1.1", hull, {"ticked": [f"draft:{hull}|5.1|3"], "note": None})
    shed = goal_by(s.store, SHED_TITLE, "Habit")["id"]
    assert settings(s.store)["worst_day"] == [shed]  # must-match: the draft handle became the Habit it made
    s.save("block", scope="new:4.1.4")
    s.keep("block", scope=s.ids["new:4.1.4"])
    routine_with_6_8(s, "new:4.1.4", s.ids["new:4.1.4"], {"ticked": ["new:6.1.3"], "note": "Just open the shed door."})
    knots = goal_by(s.store, KNOTS_TITLE, "Habit")["id"]
    assert settings(s.store)["worst_day"] == [shed, knots]  # the second goal adds; the first goal's stays
    assert settings(s.store)["worst_day_note"] == "Just open the shed door."


def waiting(store, days_after, *kept):
    props = store.query("MATCH (n:Settings) RETURN properties(n) AS p")[0]["p"]
    held = {**props, "setup_kept": [*(props.get("setup_kept") or []), *MORNINGS, *kept]}
    found = mod("ops.setup_read").waiting_part(
        content.load_script(), held, store.query, NOW_MON.date() + timedelta(days=days_after)
    )
    return found["id"] if found else None


def finish_sitting(s):
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)


def test_a_list_given_in_the_first_sitting_is_not_offered_again_after_a_quiet_day(sitting):
    s = sitting
    s.through("block:new:4.1.1")
    hull = s.ids["new:4.1.1"]
    routine_with_6_8(s, "new:4.1.1", hull, {"ticked": [f"draft:{hull}|5.1|3"], "note": None})
    finish_sitting(s)
    assert waiting(s.store, 3) is None  # must-match: the list exists, so quiet-day does not come back


def test_a_6_8_left_not_yet_known_is_offered_again_after_a_quiet_day_and_its_keep_replaces_the_list(sitting):
    s = sitting
    s.through("block:new:4.1.1")
    routine_with_6_8(s, "new:4.1.1", s.ids["new:4.1.1"], MARK)
    finish_sitting(s)
    assert waiting(s.store, 3) == "quiet-day"
    shed = goal_by(s.store, SHED_TITLE, "Habit")["id"]
    raw_save(s.store, {**body("6.8", {"ticked": [shed], "note": None}), "session": "quiet-day"}, s.who)
    inner(keep(s.store, "quiet-day"))
    assert settings(s.store)["worst_day"] == [shed]
