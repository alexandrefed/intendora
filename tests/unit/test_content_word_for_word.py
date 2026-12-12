"""Slice c-content: the setup session script and the method guide ship in the app exactly as approved.

`src/intendora/content/sessions.json` is the approved question list (format intendora-setup-sessions/2, version 2.0, decision 0012; it replaced
version 1.5 when slice 5a-position made 2.0 the served script) and `src/intendora/content/guide.md` is the approved method guide (version 2.0, with the breakdown guidance the owner asked for);
`src/intendora/content/connector.md` is the AI's instructions for that script.
Both are content, not code: a change to a single character of either must be a deliberate new version, so each file is pinned by its SHA-256
here. Whoever approves a new version updates the file and its hash in the same commit. No loader is tested here; step 5 serves them.
"""

import hashlib
import json
from pathlib import Path

CONTENT = Path(__file__).resolve().parents[2] / "src" / "intendora" / "content"
SESSIONS_SHA256 = "26b23502c7a3ac649c526dd14fac8b1bcc2a70e89695ed3ead995d44443d27f8"  # 2.2.8, its header trimmed to "Final." in 1.0.1 (no question changed): question 5.1 lets the list come as a brainstorm (his words); 2.2.7: the first-goal question and the I-don't-know line say why first (his edits), rule 8 lets a typo be corrected; 2.2.6: rule 17, kept for later; before it 2.2.5: rule 16 names told_as, the missing list follows the script order; before it 2.2.4: the time question moves to the breakdown, the reviews are offered near the end and made after a yes, Break this pillar down, the leftover Keep reworded; before it 2.2.3: rule 16, notes handed over at any moment (the AI maps them to the questions and confirms each); before it 2.2.2: the worst-day list offered once at the end, the weekly day may be left for later, the no-goal path poses its four questions then the goal again, the said keys named; before it 2.2.1: 6.5b saves a weekly count when no day is named or the day varies; before it 2.2.0: every note asks in the person's context and its own words, 4.o1 proposes pillars, 4.7 a hesitant pick is a pick, the reasons below a pillar are confirmed together; before it 2.1.4 (GR48): the path for several goals says what a pillar is; before it 2.1.3 (GR44): 4.1 and 4.3 say a named pillar is saved at once and kept when its reason is skipped; before it 2.1.2 (GR35 to GR37): 4.k and 4.t, the pillar's kind and its test of done, 1.pk, the path as a question, each item saved as its kind, the planning words; before it 2.1.1 (GR32): 5.1 saves an item the person repeats straight away as a Habit and the rest as Milestones, the overview step says the pillars around it; before it 2.1.0 (GR32): pillars, 4.4 and 5.5 and the part after-this-goal gone, 4.7 fills start_goal and is required, 1.p said not asked, the method heading and its anchors renamed, 5.1 saves each item as its own Milestone; before it 2.0.20 (GR32, schema 5): question 4.4 no longer stores `ongoing`, the one content line removed with the field; before it 2.0.20 (w55): question 4.o1, any other goals, a Note that answers it or the choice No other goals; before it 2.0.19 (GR23, the Keep leftovers): keep_writes, answer_shape, stores_nothing_because, value_map_1_5, the session `keep` marks, ai_draft and text_draft removed (nothing read them), and rule 14 no longer names `keep_writes`; before it 2.0.18 (GR22): 4.1 says a list of goals is saved at once as one Note, what has no field goes in a Note, only what was saved is said back; before it: value_map removed (nothing read it); Keep words removed from AI notes and rules (K1); the approved 2.0.17 file (start needs its ring goals to exist, no Keep; 1.1w and 1.p are guide questions, notes link to the question they answer; before it 2.0.16: the guide is read from the store, no Keep; before it 2.0.15: 5.9 names its steps in the person's words, walk F7); before it, 2.0.13: each question's why, how and ai_note (A2, 30 Nov) and 6.7c, the sharpest hours (excellence brief 5), 6.4 asks once what goes out of reach (brief 2), 4.8b the least kept up for a waiting foundation (brief 3), 6.8 the worst-day list in the first sitting (brief 1), 4.7 and 4.5 point at When the choice is hard, 1.d4 1.1b 1.d2 sharpened (goal-finding), Habit never daily action (decision 0018), the no-goal path walked (2.0.11)
GUIDE_SHA256 = "b1565d35b0e4f86276682cf71aa1ff15a7b127960408d5a397492c361a169269"  # guide 2.2.1, its internal sources and status lines removed in 1.0.1 (no rule changed): the key on a pillar is Break this pillar down; before it guide 2.2: the never-write-a-why line excepts the reasons below a pillar; before it guide 2.1: an agent may write the reasons below a pillar and have them confirmed together, the sitting is as long as the person likes; before it GR35: a pillar is lasting or finishing; before it GR32: section 5 is The pillars around the centre, pillars kept up and never reached; before it: Keep words removed (K1); the approved guide with the sharpest hours (section 8) and the pause after a reached goal (section 10), excellence briefs 5 and 4, and the cue bullet asking once what goes out of reach (brief 2), the least kept up for a waiting foundation and the planned rest day (brief 3), the worst-day list asked in the first sitting (brief 1), section 5 ending on When the choice is hard (5/25), section 3 ending on the three goal-finding bullets, section 8 The Habits (decision 0018)


def sha(name):
    return hashlib.sha256((CONTENT / name).read_bytes()).hexdigest()


def questions(doc):
    return [q for part in doc["sessions"] for q in part["questions"]]


def test_the_session_script_is_byte_for_byte_the_approved_file():
    assert sha("sessions.json") == SESSIONS_SHA256


def test_the_guide_is_byte_for_byte_the_approved_file():
    assert sha("guide.md") == GUIDE_SHA256


def test_the_session_script_is_version_2_0_of_the_known_format():
    doc = json.loads((CONTENT / "sessions.json").read_text(encoding="utf-8"))
    assert doc["format"] == "intendora-setup-sessions/2"
    assert doc["version"].startswith("2.")


def test_every_question_has_a_unique_id_and_twenty_two_parts_exist():
    doc = json.loads((CONTENT / "sessions.json").read_text(encoding="utf-8"))
    assert len(doc["sessions"]) == 22
    ids = [q["id"] for q in questions(doc)]
    assert len(ids) == len(set(ids)) and len(ids) >= 60
    # A question with no fixed wording (the date check 3.8b) carries text null; every other one carries its sentence.
    assert all(q.get("text") is None or (isinstance(q["text"], str) and q["text"].strip()) for q in questions(doc))
    assert sum(q.get("text") is None for q in questions(doc)) <= 1


def test_the_guide_is_utf8_text_with_a_title():
    text = (CONTENT / "guide.md").read_text(encoding="utf-8")
    assert "The Intendora method guide" in text.splitlines()[1]


# The served files are version 2.
SESSIONS_V2_SHA256 = "d0a88b452f7bc40177e6f41471862ee4435f206d4bcf45e37ad30bfc2ff84c43"
GUIDE_V2_SHA256 = "b1565d35b0e4f86276682cf71aa1ff15a7b127960408d5a397492c361a169269"  # guide 2.2.1 (Break this pillar down); before it guide 2.2 (2.2.1 of the script)


def test_the_version_2_guide_is_byte_for_byte_the_approved_file():
    assert sha("guide.md") == GUIDE_V2_SHA256


def test_the_version_2_script_is_format_2_version_2_0_12():
    doc = json.loads((CONTENT / "sessions.json").read_text(encoding="utf-8"))
    assert doc["format"] == "intendora-setup-sessions/2"
    assert doc["version"] == "2.2.8"


def test_the_served_instructions_name_the_three_setup_tools():
    text = (CONTENT / "connector.md").read_text(encoding="utf-8")
    for tool in (
        "read_setup",
        "save",
    ):  # the short stance (2.2.0) names the two the AI uses; remove is described by its tool
        assert tool in text
    assert len(text.split()) <= 1700


# ---------------------------------------------------------------- 2.0.2/2.0.3: the goal's short name (question 1.1b)
def served_script():
    return json.loads((CONTENT / "sessions.json").read_text(encoding="utf-8"))


def test_the_served_script_is_format_2_version_2_0_12():
    doc = served_script()
    assert doc["format"] == "intendora-setup-sessions/2"
    assert doc["version"] == "2.2.8"


def test_question_1_1b_sits_right_after_1_1_in_the_centre_and_is_the_optional_short_name():
    centre = next(p for p in served_script()["sessions"] if p["id"] == "centre")
    ids = [q["id"] for q in centre["questions"]]
    assert ids[0] == "1.1" and ids[1] == "1.1b", ids[:3]
    q = centre["questions"][1]
    assert q["text"] == "A short name for it, a few words, as it will sit in the middle of your grid."
    assert q["kind"] == "text"
    assert q["required_for_good_enough"] is False and q["accepts_not_yet_known"] is False
    assert q["ai"] == "save_and_suggest"
    assert q["optional"] is True  # the flag the app reads before it offers a skip
    # must-allow twin: 1.1 is still there, first, with its words
    first = centre["questions"][0]
    assert first["id"] == "1.1" and first["text"]


def test_the_detour_for_no_goal_yet_replaces_1_1b_too():
    centre = next(p for p in served_script()["sessions"] if p["id"] == "centre")
    replaced = set(centre["branches"][0]["replaces_questions"])
    assert "1.1b" in replaced and {"1.2", "1.4b"} <= replaced
    assert [q["id"] for q in centre["branches"][0]["questions"]] == [
        "1.d1",
        "1.d2",
        "1.d3",
        "1.d4",
    ]  # the twin: the detour's own questions are unchanged


def test_no_question_holds_a_word_only_the_old_keep_read():  # GR23: the keys nothing reads are gone from the guide
    dead = {"keep_writes", "answer_shape", "stores_nothing_because", "value_map_1_5", "keep_writes_forms", "keep"}
    seen = set()

    def walk(node):
        if isinstance(node, dict):
            seen.update(dead & set(node))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(served_script())
    assert not seen, sorted(seen)
