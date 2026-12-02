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
SESSIONS_SHA256 = "e3fc23d38078c9c31e314c2585f730b8189e37a6a3d5a407135bb52ce4435c0a"  # the approved 2.0.11 file: each question's why, how and ai_note (A2, 30 Nov) and 6.7c, the sharpest hours (excellence brief 5), 6.4 asks once what goes out of reach (brief 2), 4.8b the least kept up for a waiting foundation (brief 3), 6.8 the worst-day list in the first sitting (brief 1), 4.7 and 4.5 point at When the choice is hard, 1.d4 1.1b 1.d2 sharpened (goal-finding), Habit never daily action (decision 0018), the no-goal path walked (2.0.11)
GUIDE_SHA256 = "ebaec8994b3ab186a720696a8de8fcc56e34f75aa685bfa1a4af2f52b58dda82"  # the approved guide with the sharpest hours (section 8) and the pause after a reached goal (section 10), excellence briefs 5 and 4, and the cue bullet asking once what goes out of reach (brief 2), the least kept up for a waiting foundation and the planned rest day (brief 3), the worst-day list asked in the first sitting (brief 1), section 5 ending on When the choice is hard (5/25), section 3 ending on the three goal-finding bullets, section 8 The Habits (decision 0018)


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
    assert doc["version"].startswith("2.0")


def test_every_question_has_a_unique_id_and_twenty_three_parts_exist():
    doc = json.loads((CONTENT / "sessions.json").read_text(encoding="utf-8"))
    assert len(doc["sessions"]) == 23
    ids = [q["id"] for q in questions(doc)]
    assert len(ids) == len(set(ids)) and len(ids) >= 60
    # A question with no fixed wording (the date check 3.8b) carries text null; every other one carries its sentence.
    assert all(q.get("text") is None or (isinstance(q["text"], str) and q["text"].strip()) for q in questions(doc))
    assert sum(q.get("text") is None for q in questions(doc)) <= 1


def test_the_guide_is_utf8_text_with_a_title():
    text = (CONTENT / "guide.md").read_text(encoding="utf-8")
    assert "The Intendora method guide" in text.splitlines()[1]


# The served files are version 2; the -v2 copies beside them are the same bytes and stay until they are retired.
SESSIONS_V2_SHA256 = "e3fc23d38078c9c31e314c2585f730b8189e37a6a3d5a407135bb52ce4435c0a"
GUIDE_V2_SHA256 = "ebaec8994b3ab186a720696a8de8fcc56e34f75aa685bfa1a4af2f52b58dda82"


def test_the_version_2_guide_is_byte_for_byte_the_approved_file():
    assert sha("guide-v2.md") == GUIDE_V2_SHA256


def test_the_version_2_script_is_format_2_version_2_0_11():
    doc = json.loads((CONTENT / "sessions-v2.json").read_text(encoding="utf-8"))
    assert doc["format"] == "intendora-setup-sessions/2"
    assert doc["version"] == "2.0.11"


def test_the_version_2_instructions_name_the_five_tools_and_the_keep_sentence():
    text = (CONTENT / "connector-v2.md").read_text(encoding="utf-8")
    for tool in ("read_session_script", "read_method_guide", "save_draft", "open_session", "skip_session"):
        assert tool in text
    assert "Open Intendora and tap Keep these answers." in text
    assert len(text.split()) <= 1700


def test_the_served_files_are_the_version_2_files_byte_for_byte():
    for served, v2 in (
        ("sessions.json", "sessions-v2.json"),
        ("guide.md", "guide-v2.md"),
        ("connector.md", "connector-v2.md"),
    ):
        assert (CONTENT / served).read_bytes() == (CONTENT / v2).read_bytes(), served


def test_the_served_instructions_name_the_five_tools_and_the_keep_sentence():
    text = (CONTENT / "connector.md").read_text(encoding="utf-8")
    for tool in ("read_session_script", "read_method_guide", "save_draft", "open_session", "skip_session"):
        assert tool in text
    assert "Open Intendora and tap Keep these answers." in text
    assert len(text.split()) <= 1700


# ---------------------------------------------------------------- 2.0.2/2.0.3: the goal's short name (question 1.1b)
def served_script():
    return json.loads((CONTENT / "sessions.json").read_text(encoding="utf-8"))


def test_the_served_script_is_format_2_version_2_0_11():
    doc = served_script()
    assert doc["format"] == "intendora-setup-sessions/2"
    assert doc["version"] == "2.0.11"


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
    assert q["keep_writes"], "1.1b says what Keep writes"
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


def test_the_served_instructions_name_the_two_app_words_and_the_short_name():
    text = (CONTENT / "connector.md").read_text(encoding="utf-8")
    assert (
        "Connected AIs" in text and "Refresh tools" in text
    )  # 1.1b's short name is said by that question's own ai_note now (one step at a time)
    assert len(text.split()) <= 1700


def test_6_1_answer_shape_names_items_by_number_or_title_and_never_by_a_draft_key():
    (q,) = [q for q in (q for part in served_script()["sessions"] for q in part["questions"]) if q["id"] == "6.1"]
    assert q["answer_shape"] and "draft:" not in q["answer_shape"] and "<key" not in q["answer_shape"]
    assert "number" in q["answer_shape"] and "title" in q["answer_shape"]  # the twin: it says what to send instead
