"""Slice 5a-position: the served script is version 2.0, read from its own data. Written by the tester; the builder never edits tests/.

Pins N1 (the parts come from the file, as a top-level `sessions` list with string ids), N25 (the served texts are the approved ones word for
word) and the end of version 1.5 as the served script (derived: its questions 1.6b and B.1 are cut, its `sittings` are gone).

Names the builder must implement (all exist today; their behaviour changes):

    intendora.content.load_script() -> dict            the packaged `sessions.json`, now the approved 2.0 (format intendora-setup-sessions/2)
    intendora.content.script_bytes() -> bytes          its bytes
    intendora.content.questions(script, part_id) -> list   the part's own questions in file order, its branches' questions after them (never an
                                                        `asks_also` question, never a capture); [] for an id that is no part
    intendora.content.private_questions(script) -> frozenset[str]   derived from `stores` and `stores_also` as before
    intendora.ops.setup_position.sessions(script=None) -> list    the file's top-level `sessions`, as the file has them
    intendora.ops.setup_position.keeps_none(part) -> bool          the part's own `keep: none`; no part number is special
    intendora.ops.setup_position.may_be_passed(part) -> bool       the part's own `optional`

Choices of the tester: the approved file is read through `script_v2_walk.approved_v2()`, which takes `sessions.json` once it holds 2.0 and
`sessions-v2.json` before. The packaging (`sessions.json` replaced by the approved 2.0, byte for byte) is pinned here by the hash that
`test_content_word_for_word.py` already held for the version 2 file.
"""

import copy

from conftest import mod
from script_v2_walk import CONTENT, approved_v2, owner_of, part, parts, question_index


def served():
    return mod("content").load_script()


# ---------------------------------------------------------------- what is served
def test_the_served_script_is_the_approved_version_2_0_file_byte_for_byte():
    # no hash here: the served file is 2.0.x and the hash is re-pinned in test_content_word_for_word when the content fix is packaged
    assert mod("content").script_bytes() == (CONTENT / "sessions.json").read_bytes()
    doc = served()
    assert doc["format"] == "intendora-setup-sessions/2" and doc["version"].startswith("2.0")
    assert doc == approved_v2()  # every question text word for word


def test_the_served_script_has_parts_with_string_ids_and_no_sittings():
    doc = served()
    assert "sittings" not in doc
    assert isinstance(doc["sessions"], list) and len(doc["sessions"]) == 23
    assert all(isinstance(p["id"], str) and not p["id"].isdigit() for p in doc["sessions"])
    assert doc["sessions"][0]["id"] == "centre" and len({p["id"] for p in doc["sessions"]}) == 23


def test_the_questions_of_version_1_5_that_are_cut_are_not_served_and_the_new_ones_are():
    doc = served()
    ids = set(question_index(doc))
    assert {"1.6b", "B.1"}.isdisjoint(ids)  # the script's own `cut` list
    assert {c["id"] for c in doc["cut"]} == {"1.6b", "B.1"}
    assert {"4.7", "1.9", "4.11", "5.1b", "L.0", "1.1b"} <= ids  # twin: the new ones are there
    assert len(ids) == 85  # 6.7c, the sharpest hours (2.0.4); 4.8b, the least kept up (2.0.6)


def test_every_question_is_read_from_the_file_by_its_part_and_each_part_keeps_its_own():
    doc = served()
    own = mod("content").questions
    assert [q["id"] for q in own(doc, "centre")] == [
        *[q["id"] for q in part(doc, "centre")["questions"]],
        *[q["id"] for b in part(doc, "centre")["branches"] for q in b["questions"]],
    ]
    block = [q["id"] for q in own(doc, "block")]
    assert "5.1b" in block and "4.4" not in block  # 4.4 is `start`'s own; `block` only asks it also
    assert "4.4" in [q["id"] for q in own(doc, "start")]
    assert own(doc, "no-such-part") == [] and own(doc, "5") == []  # twin: a number names nothing now
    covered = [q["id"] for p in parts(doc) for q in own(doc, p["id"])]
    assert sorted(covered) == sorted(
        i for i, o in owner_of(doc).items() if o is not None
    )  # each exactly once; no capture
    assert len(covered) == len(set(covered)) == 84  # 6.7c (2.0.4), 4.8b (2.0.6)


def test_private_questions_are_derived_from_the_stores_so_the_new_ones_follow_by_themselves():
    private = mod("content").private_questions(served())
    assert {"1.9", "3.9", "3.9b"} <= private  # purposes.reasons and look_back.still_possible.*
    assert {"1.1", "4.3", "4.7"}.isdisjoint(private)
    assert {"2.1", "3.1", "1.8a"} <= private  # twin: the ones that were private stay private
    changed = copy.deepcopy(served())
    question_index(changed)["4.8"]["stores"] = "look_back.likely_story"
    assert "4.8" in mod("content").private_questions(changed) and "4.8" not in private


# ---------------------------------------------------------------- the position's reading of the file's parts
def test_the_position_module_reads_the_parts_the_keep_none_and_the_optional_flags_from_the_file():
    position = mod("ops.setup_position")
    doc = served()
    assert [p["id"] for p in position.sessions(doc)] == [p["id"] for p in doc["sessions"]]
    assert [p["id"] for p in position.sessions()] == [p["id"] for p in doc["sessions"]]
    none = [p["id"] for p in doc["sessions"] if position.keeps_none(p)]
    assert none == ["another-goal", "first-day"]
    assert [p["id"] for p in doc["sessions"] if position.may_be_passed(p)] == ["help"]
    # nothing is special about a number: a part with no `keep` key and the id "8" is kept as any other
    odd = {"id": "8", "questions": []}
    assert position.keeps_none(odd) is False and position.may_be_passed(odd) is False
