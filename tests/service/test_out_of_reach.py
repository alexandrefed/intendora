"""When a daily action's cue falls where the person usually reaches for a phone, the AI asks once what they will put out of reach (excellence brief 2,
decision 0015, setup script 2.0.5). Written by the lead.

No new field and no screen: the guide's cue bullet gains one sentence, and 6.4's `ai_note` (the field the connector tells the AI to follow) gains the
question. Both replies are kept in the one `when_where`, each as typed, one under the other. 6.7c's offer to move the first-ranked Habit is in its
`ai_note` too, so the AI is told to follow it. The words are a draft for his veto.
"""

import pytest
from support_keep_session import inner, keep
from support_keepv2 import HULL, SEED_IDS, block_items, body_of, entries, goal_by, save, seeded, subst

from intendora import content

GUIDE_SENTENCE = (
    "If the cue falls at a time the person usually reaches for a phone or a feed, ask once what they will put out of reach for those minutes."
    ' "Nothing" is an answer. Never suggest the answer.'
)
ASK = '"What will you put out of reach while you do it?"'
TWO_LINES = "After the kettle, in the shed doorway.\nMy phone stays in the kitchen drawer."


def question(qid):
    for part in content.load_script()["sessions"]:
        for q in part["questions"]:
            if q["id"] == qid:
                return q
    raise AssertionError(qid)


def test_the_guide_cue_bullet_asks_once_and_no_paragraph_anchor_moves():
    sections = content.guide_sections()
    cue = [t for t in sections.values() if "**Each Habit has a cue:**" in t]
    assert cue, "the cue bullet is gone"  # must-match
    line = next(x for x in cue[0].split("\n") if "**Each Habit has a cue:**" in x)
    assert line.rstrip().endswith(GUIDE_SENTENCE), "the sentence does not end the cue bullet"
    assert content.check_script(content.load_script()) == []  # every step's `how` still lands


def test_6_4_ai_note_asks_once_takes_nothing_and_keeps_both_replies():
    q = question("6.4")
    assert ASK in q["ai_note"] and 'Take "nothing" as an answer.' in q["ai_note"]
    assert "one under the other" in q["ai_note"] and "one under the other" in q["answer_shape"]
    assert tuple(map(int, content.load_script()["version"].split("."))) >= (2, 0, 5)


def test_6_7c_ai_note_carries_the_offer_to_move_the_first_ranked_habit():
    assert "offer once to move it" in question("6.7c")["ai_note"]


@pytest.fixture
def routine_kept(tmp_path):
    store, who = seeded(tmp_path / "routine", "block")
    shed_key = f"draft:{HULL}|5.1|3"
    for e in entries("routine", scope="new:4.1.1"):
        b = body_of(subst({k: v for k, v in e.items() if k not in ("suggestion", "use_suggestion")}, SEED_IDS))
        if (b["question"], b["item"]) == ("6.4", shed_key):
            b = {**b, "value": TWO_LINES}
        save(store, b, who)
    inner(keep(store, "routine", scope=HULL))
    yield store
    store.close()


def test_a_two_line_6_4_answer_is_kept_whole_as_the_habits_when_where(routine_kept):
    shed = goal_by(routine_kept, block_items()["3"], "Habit")
    assert shed["when_where"] == TWO_LINES  # must-match: both lines, as typed
