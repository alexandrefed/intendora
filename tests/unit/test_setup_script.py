"""Slice 5a: the service reads the session script, checks it, and says which questions are private. Written by the tester; the builder never edits tests/.

Pins acceptance checks 16 and 17 (the question objects of the served script, unchanged; ported to script 2.0 by slice 5a-position) and the start-up check of architecture B2
(each problem is one line, `<question id> <field>: <rule>`).

Names the builder must implement (all from the plan's section 3 and the 5a brief):

    intendora.content.load_script() -> dict            the packaged sessions file, parsed (a new dict on every call)
    intendora.content.script_bytes() -> bytes          the packaged file's bytes, as they are
    intendora.content.guide_text() -> str              the packaged method guide
    intendora.content.connector_text() -> str          the AI's instructions; "" until that file lands
    intendora.content.check_script(script) -> list[str]
    intendora.content.questions(script, session) -> list[dict]
    intendora.content.private_questions(script) -> frozenset[str]
    rule ids  a_question_needs_an_entity, a_question_points_at_nothing, a_question_stores_an_unknown_name,
              a_required_field_has_no_question, a_condition_is_not_understood, a_draft_value_has_the_wrong_shape

Choices of the tester (the brief left them open): every problem line starts with `<question id> <field>: <rule>`; a line
may go on after the rule. No test here holds a hash, a version string or the words of a condition: all of that is read from
the packaged file. The plan's 4.b1 has no `answer_shape` in the file, so a `check_script` over the committed file must still
be empty (the table in shapes.py knows 4.b1 by its id).
"""

import copy
import json
from pathlib import Path

from conftest import mod
from script_v2_walk import walk

CONTENT = Path(__file__).resolve().parents[2] / "src" / "intendora" / "content"


def file_script():
    return json.loads((CONTENT / "sessions.json").read_text(encoding="utf-8"))


def file_questions(doc):
    """(part id, question object) for all of the file's questions, branch questions and the captures (part id None) included,
    walked here on its own so the test does not lean on the code under test."""
    return list(walk(doc))


def find(doc, qid):
    for _, q in file_questions(doc):
        if q["id"] == qid:
            return q
    raise AssertionError(f"the file has no question {qid}")


def lines_of(problems, qid):
    return [p for p in problems if p.split(" ")[0] == qid]


# ---------------------------------------------------------------- the loaders
def test_the_committed_script_has_no_problem():
    c = mod("content")
    assert c.check_script(c.load_script()) == []


def test_script_bytes_are_the_packaged_files_bytes():
    assert mod("content").script_bytes() == (CONTENT / "sessions.json").read_bytes()


def test_load_script_is_the_parsed_file_and_its_version_comes_from_the_file():
    c = mod("content")
    doc = file_script()
    assert c.load_script() == doc
    assert c.load_script()["version"] == doc["version"]
    assert isinstance(doc["version"], str) and doc["version"]  # the comparison above is not between two empties


def test_load_script_hands_out_an_independent_copy_each_time():
    c = mod("content")
    first = c.load_script()
    first["version"] = "changed-by-a-caller"
    first["sessions"].clear()
    again = c.load_script()
    assert again["version"] == file_script()["version"]
    assert len(again["sessions"]) == len(file_script()["sessions"]) >= 1


def test_the_guide_is_the_packaged_guides_text():
    text = mod("content").guide_text()
    assert text == (CONTENT / "guide.md").read_text(encoding="utf-8")
    assert "The Intendora method guide" in text


def test_connector_text_is_the_packaged_file_or_empty_until_it_lands():
    text = mod("content").connector_text()
    assert isinstance(text, str)
    path = CONTENT / "connector.md"
    if path.exists():
        assert text == path.read_text(encoding="utf-8") and text.strip()
    else:
        assert text == ""


# ---------------------------------------------------------------- the question objects (checks 16, 17)
def test_questions_gives_every_session_its_objects_unchanged_and_every_id_once():
    c = mod("content")
    doc = c.load_script()
    expected = {}
    for session, q in file_questions(file_script()):
        if session is not None:  # a capture (L.0) belongs to no part
            expected.setdefault(session, []).append(q)
    assert len(expected) >= 2
    seen = []
    for n, want in expected.items():  # the sessions are the file's own, whatever their number or grouping
        got = c.questions(doc, n)
        assert [q["id"] for q in got] and len(got) == len(want), f"session {n}: {[q['id'] for q in got]}"
        by_id = {q["id"]: q for q in want}
        for q in got:
            assert q == by_id[q["id"]], f"{q['id']} differs from the file"  # deep equality, answer_shape included
        seen += [q["id"] for q in got]
    assert len(seen) == len(set(seen)) >= 60  # no question is in two sessions
    assert set(seen) == {q["id"] for s, q in file_questions(file_script()) if s is not None}


def test_the_main_questions_keep_the_files_order():
    c = mod("content")
    doc = c.load_script()
    for s in file_script()["sessions"]:
        main = [q["id"] for q in s["questions"]]
        got = [q["id"] for q in c.questions(doc, s["id"]) if q["id"] in main]
        assert got == main and (
            len(main) >= 1 or s.get("asks_also")
        )  # quiet-day (2.0.7) asks only what it asks also: 6.8


# ---------------------------------------------------------------- the private questions
HAND_LIST = (
    {"1.3a", "1.3b", "1.5", "1.8a", "1.8b"}
    | {f"2.{i}" for i in (1, 2, 3, 4, 5, 6)}
    | {"2.7a", "2.7b"}
    | {f"3.{i}" for i in range(1, 9)}
    | {"7.1"}
)


def test_private_questions_are_the_ones_the_plan_lists_and_no_other():
    c = mod("content")
    got = c.private_questions(c.load_script())
    assert isinstance(got, frozenset)
    assert got >= HAND_LIST
    assert not ({"1.1", "4.3", "1.2", "1.4a", "1.6a", "6.7a"} & got)  # must-refuse twin


def test_private_questions_are_derived_from_the_files_paths_with_no_list_to_maintain():
    c = mod("content")
    doc = c.load_script()
    expected = set()
    for _, q in file_questions(file_script()):
        paths = [q.get("stores")] + list(q.get("stores_also") or [])
        if any(isinstance(p, str) and p.startswith(("purposes.", "look_back.", "obstacles")) for p in paths):
            expected.add(q["id"])
    assert len(expected) >= 22  # the derivation above found something
    assert c.private_questions(doc) == expected
    changed = copy.deepcopy(doc)
    find(changed, "1.1")["stores_also"] = ["look_back.closest_done"]  # a question's own path decides, not its id
    assert "1.1" in c.private_questions(changed)
    plain = copy.deepcopy(doc)
    find(plain, "2.1")["stores"] = "title"
    assert "2.1" not in c.private_questions(plain)


# ---------------------------------------------------------------- check_script: what it refuses, with its must-allow twins
def test_an_unknown_settings_name_is_one_line_naming_the_question_and_a_known_one_passes():
    c = mod("content")
    doc = c.load_script()
    bad = copy.deepcopy(doc)
    find(bad, "1.7")["stores"] = "settings.not_a_setting"
    problems = c.check_script(bad)
    assert len(problems) == 1, problems
    assert problems[0].startswith("1.7 stores: a_question_stores_an_unknown_name")
    good = copy.deepcopy(doc)
    find(good, "1.7")["stores"] = "settings.grid_time_and_place"
    assert c.check_script(good) == []
    typo = copy.deepcopy(doc)
    find(typo, "1.7")["stores"] = "settings.grid_time"  # names are checked in full, not by their start
    assert lines_of(c.check_script(typo), "1.7")[0].startswith("1.7 stores: a_question_stores_an_unknown_name")


def test_stores_also_is_checked_too_and_a_comma_list_is_checked_part_by_part():
    c = mod("content")
    doc = c.load_script()
    also = copy.deepcopy(doc)
    find(also, "5.3")["stores_also"] = ["target_date", "titel"]
    got = lines_of(c.check_script(also), "5.3")
    assert len(got) == 1 and got[0].startswith("5.3 stores_also: a_question_stores_an_unknown_name"), got
    listed = copy.deepcopy(doc)
    find(listed, "6.1")["stores"] = "links[].rank, nonsense"
    got = lines_of(c.check_script(listed), "6.1")
    assert len(got) == 1 and got[0].startswith("6.1 stores: a_question_stores_an_unknown_name"), got
    assert "nonsense" in got[0]
    assert c.check_script(doc) == []  # the unchanged list, `links[].rank, title`, passes


def test_a_question_without_an_entity_is_named():
    c = mod("content")
    doc = c.load_script()
    bad = copy.deepcopy(doc)
    del find(bad, "1.1")["entity"]
    got = lines_of(c.check_script(bad), "1.1")
    assert any(line.startswith("1.1 entity: a_question_needs_an_entity") for line in got), got
    assert c.check_script(doc) == []


def test_a_check_of_that_points_at_nothing_is_named_and_one_that_points_at_a_question_passes():
    c = mod("content")
    doc = c.load_script()
    bad = copy.deepcopy(doc)
    assert find(bad, "1.4b")["check_of"] == "1.4a"
    find(bad, "1.4b")["check_of"] = "9.9"
    got = lines_of(c.check_script(bad), "1.4b")
    assert len(got) == 1 and got[0].startswith("1.4b check_of: a_question_points_at_nothing"), got
    other = copy.deepcopy(doc)
    find(other, "1.4b")["check_of"] = "1.5"
    assert c.check_script(other) == []


def test_a_required_field_nobody_asks_for_is_named_per_entity():
    c = mod("content")
    doc = c.load_script()
    for qid, field in (("1.4a", "test_of_done"), ("1.1", "title"), ("6.3", "minimum")):
        bad = copy.deepcopy(doc)
        assert find(bad, qid)["stores"] == field
        find(bad, qid)["stores"] = None
        if qid == "1.1":
            assert (
                find(bad, "1.1b")["stores"] == field
            )  # 2.0.2: the short name stores the title too, so both must lose it
            find(bad, "1.1b")["stores"] = None
        got = [p for p in c.check_script(bad) if ": a_required_field_has_no_question" in p]
        assert got and any(field in p for p in got), (qid, c.check_script(bad))
    # must-allow twin: a field the database does not require may lose its question
    free = copy.deepcopy(doc)
    find(free, "1.2")["stores"] = None
    assert c.check_script(free) == []
    # twin: the title keeps one question while either of the two that store it remains
    for qid in ("1.1", "1.1b"):
        one = copy.deepcopy(doc)
        find(one, qid)["stores"] = None
        assert c.check_script(one) == [], qid


def test_check_script_leaves_its_input_alone():
    c = mod("content")
    doc = c.load_script()
    bad = copy.deepcopy(doc)
    find(bad, "1.7")["stores"] = "settings.not_a_setting"
    before = json.dumps(bad, sort_keys=True)
    assert c.check_script(bad)
    assert json.dumps(bad, sort_keys=True) == before


def test_a_new_question_with_an_answer_shape_the_table_does_not_know_is_refused():
    c = mod("content")
    doc = c.load_script()
    plain = copy.deepcopy(doc)
    new = copy.deepcopy(find(plain, "1.7"))
    new["id"] = "1.9z"
    new["stores"] = None
    new.pop("answer_shape", None)
    session_one = plain["sessions"][0]
    session_one["questions"].append(new)
    assert c.check_script(plain) == []  # twin: the same question without a shape is fine
    shaped = copy.deepcopy(plain)
    find(shaped, "1.9z")["answer_shape"] = "one call: a thing nobody has described to shapes.py"
    got = lines_of(c.check_script(shaped), "1.9z")
    assert len(got) == 1 and ": a_draft_value_has_the_wrong_shape" in got[0], got


def test_a_reworded_condition_is_not_understood_and_the_committed_one_is():
    c = mod("content")
    doc = c.load_script()
    q = find(doc, "3.8b")
    expression = q["when"]["expression"]
    assert isinstance(expression, str) and len(expression.split()) >= 4
    assert lines_of(c.check_script(doc), "3.8b") == []  # the committed wording is understood
    reworded = copy.deepcopy(doc)
    words = expression.split()
    words[-1] = words[-1] + "ly"  # one word changes
    find(reworded, "3.8b")["when"]["expression"] = " ".join(words)
    assert " ".join(words) != expression
    got = lines_of(c.check_script(reworded), "3.8b")
    assert len(got) == 1 and got[0].startswith("3.8b ") and ": a_condition_is_not_understood" in got[0], got
    assert len(c.check_script(reworded)) == 1  # nothing else is wrong
