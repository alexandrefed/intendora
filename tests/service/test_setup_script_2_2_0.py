"""Setup script 2.2.0 and guide 2.1: the AI is told to ask in the person's context and its own words, and the connector carries a short stance.

The questions' `text`, `why` and `choices` do not change; only the notes (how the AI delivers them), the guide's sentences, the skill and the connector's instructions do.
"""

import re
from pathlib import Path

from conftest import mod

ROOT = Path(__file__).resolve().parents[2] / "src" / "intendora"
OLD = "in the script's words"
NEW = "in the person's context and your own words, its text as the reference wording"

STANCE = (
    "Intendora keeps goals as a graph: a main goal in the middle of a 9x9 grid, pillars around it, and Milestones, Steps and Habits under each pillar, each linked with the person's own reason.\n"
    "\n"
    "The conversation is the person's: they choose its length and order. Read first: read_setup. guide.for_you is for you; guide.say, and any tool's say, holds lines to say as they are, once. Ask one question per message, in the person's language and your own words; never recite, never repeat a question. Every answer is welcome, including skip, later, I don't know and you suggest. Save what they say at once; their words are the confirmation. Name a kind of square only once it is saved and on the grid. End a message on its question or on what it gives, never on a promise. One page link at most per message, once something of theirs is on the page. Follow guide.for_you.reminders. Five tools are enough: read_setup, save, save with items for a batch they agreed, record_event and reverse_last. When something is done, be playful in their language and style. Never praise, score or blame. If the person asks to work another way, adapt how you ask; the grid's own rules still hold."
)
SENTENCE_D = " A pillar can also hold one first step with its date instead of a full breakdown: recommend which pillars deserve one now, from what you know of the person, and save that Step under its pillar with its date, or Not yet known."
SENTENCE_E = " Before saving dates, propose an order of importance from what they already said (what matters most and what is urgent first, then the nearest date) in one line, and let them change it: their answer is the order, and the person always has the last word. Then save the dates in that order, the first one first."
SENTENCE_F_FIRST = "When several things were just named, write each one's reason from what they already said and read the reasons back together in one message: one yes confirms them all, and any one can be corrected in their words. Save each reason as confirmed."
SENTENCE_G_LAST = "If the Habit happens in the evening, after the grid is looked at (switching the phone off at night, for example), say once that it will be asked the next morning, under Last night and yesterday, and counted for the day before."
SENTENCE_K = " Below a pillar, an agent may write each reason from what the person already said and read them back together; the person's yes makes them theirs."

# The 2.1.4 words of question 4.o1 that must not change.
OLD_4O1_TEXT = "Are there other goals or areas of yours that belong around [centre goal] as pillars? Name them, or say there are none."
OLD_4O1_CHOICES = ["No other goals"]


def script():
    return mod("content").load_script()


def questions():
    out = {}
    for part in script()["sessions"]:
        for q in part["questions"]:
            out[q["id"]] = q
        for br in part.get("branches") or []:
            for q in br.get("questions") or []:
                out[q["id"]] = q
    return out


def note(qid):
    return questions()[qid]["ai_note"]


def test_the_script_is_2_2_0_and_no_note_asks_for_the_scripts_words():
    assert script()["version"] == "2.2.8"
    assert not [qid for qid, q in questions().items() if OLD in (q.get("ai_note") or "")]
    assert "in their context, its text as the reference wording" in note(
        "1.1"
    )  # NEW, as his edit of 11 Dec words it (no "and your own words")


def test_4_o1_proposes_pillars_and_keeps_its_words():
    q = questions()["4.o1"]
    assert q["accepts_not_yet_known"] is True
    assert q["ai_note"].startswith("Do not ask it as a yes-or-no question.")
    assert q["text"] == OLD_4O1_TEXT and q["choices"] == OLD_4O1_CHOICES


def test_the_changed_notes_say_what_the_brief_lists():
    assert "A hesitation followed by a pick and a reason is a pick" in note("4.7")
    assert "never recommend one" not in note("4.7")
    assert note("4.11").endswith(SENTENCE_D)
    assert note("5.9").endswith(SENTENCE_E)
    assert note("5.r").startswith("Ask it once for each new thing")
    assert SENTENCE_F_FIRST in note("5.r") and "Save the person's words exactly as typed" not in note("5.r")
    assert note("6.n2").count("When they say how it helps is obvious") == 1
    assert SENTENCE_F_FIRST in note("6.n2") and "Never write or propose the reason" not in note("6.n2")
    assert SENTENCE_G_LAST in note("6.4")
    assert "never add a thing yourself" in note("6.4") and "Save the person's words exactly as typed" not in note("6.4")
    assert "`said`" not in note("6.5a") and "`said`" not in note("6.5b")
    assert "offer two days" in note("6.9") and "Do not recommend a day" not in note("6.9")


def test_the_notes_of_the_centre_and_the_reasons_keep_the_exact_words_rule():
    for qid in ("2.1", "2.2"):
        assert "no tidying, no shortening" in note(qid), qid
    assert "Save exactly what they say, with typos corrected: any other change makes it your goal, not theirs." in note(
        "1.1"
    )  # his edit of 11 Dec: the first goal may have its typos corrected


def test_the_connector_is_the_short_stance():
    text = mod("content").connector_text()
    assert text.strip() == STANCE.strip()
    assert (
        len(text.split()) <= 205
    )  # 12 Dec: the cap rose from 199 to 205 because one sentence was added on the owner's word


def test_the_guide_rule_one_ends_with_the_reasons_sentence_and_every_anchor_resolves():
    lines = (ROOT / "content" / "guide.md").read_text(encoding="utf-8").splitlines()
    rule_one = next(
        line for line in lines if line.startswith("1. **The person writes; an agent proposes.**")
    )  # found by its words, not by a line number: the guide's header has been trimmed once
    assert rule_one.endswith(SENTENCE_K)
    assert any("in as many sittings as the person likes" in line for line in lines)
    content = mod("content")
    for qid, q in questions().items():
        if q.get("how"):
            assert content.how_for(q), qid


def test_the_skill_agrees_with_a_free_conversation():
    lines = (ROOT / "skills" / "set-up-my-intendora" / "SKILL.md").read_text(encoding="utf-8").splitlines()
    assert lines[9].startswith(
        "1. Start with the read_setup tool of the Intendora connector: it says where the setup stands, what a finished setup still lacks"
    )
    assert "A question's text in next.say is its reference wording" in lines[14]
    assert "are said in those words" not in lines[14]


def test_no_served_text_holds_the_banned_science_words():
    # A question's `why` (3.5) already says "willpower" and must not change, so sessions.json is checked through the notes and the status, the parts this build edits.
    script_doc = script()
    texts = {
        "status": script_doc["status"],
        **{f"note {qid}": q.get("ai_note") or "" for qid, q in questions().items()},
    }
    for name in ("guide.md", "connector.md"):
        texts[name] = (ROOT / "content" / name).read_text(encoding="utf-8")
    for name, text in texts.items():
        for word in ("brain", "willpower", "decision fatigue", "ego depletion"):
            assert not re.search(rf"\b{re.escape(word)}\b", text.lower()), (name, word)
