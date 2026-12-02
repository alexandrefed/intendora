"""Slice 5a-position: the position is computed from the script's data, so it works on a script of another shape. Written by the tester; the builder never edits tests/.

A small invented script (format version 2, four parts named ember, brook, crow and dusk, none of them in the real file, questions e.1 to d.1) is written
to a temporary file, read back and put in place of the served script for the length of a test. Everything below must follow from its data alone, so a
number or a part id typed in the code makes a test fail: the order of the parts and their labels, a question's `when`, a branch's `when` and
`replaces_questions`, what a person-only question does for an AI, a part for one goal (`repeat`), a part that keeps nothing (`keep: none`), the optional
part, the part that ends the setup (`ends_setup`), and what a part `needs`. Twins sit beside every refusal.

Names the builder must implement (none new; see test_position_v2.py for the contract of each): `read_session_script`, `open_session`,
`skip_session`, `check_complete`, `setup_position.is_done`, `keeps_none`, `may_be_passed`, `sessions`.

Choices of the tester: the invented script has no loop and no first-sitting rule beyond `moment`; the three first-sitting parts are the ones with
`moment: first_sitting`, in file order. Part ids and question ids are text.
"""

import copy
import json

import pytest
from support_record_and_patch import NOW_MON
from support_setup_drafts_and_tools import ScriptSwap, completion_grid, open_, refuse, settings_of, skip
from support_setup_position import AI, PAGE, at, blank, kept, loaded, pos, put, read, set_settings

from conftest import mod
from intendora.ops import OpError
from script_v2_walk import approved_v2, question_index

TEMPLATE = question_index(approved_v2())["1.1"]


def q(qid, **kw):
    out = copy.deepcopy(TEMPLATE)
    out.update(id=qid, text=f"Question {qid}?", kind="text", answer_shape=None, choices=None, stores="draft_only", stores_also=None,
               entity="none", ai="save", when=None, for_each=None, repeat=None, repeat_max=None, keep_writes=[])  # fmt: skip
    out.update(kw)
    return out


def part(pid, label, questions, **kw):
    out = {"id": pid, "label": label, "moment": "first_sitting", "suggested_from": {"always": True}, "needs": {}, "repeat": None,
           "scope": "centre", "optional": False, "keep": "own", "questions": questions, "branches": []}  # fmt: skip
    out.update(kw)
    return out


def invented():
    return {
        "format": "intendora-setup-sessions/2",
        "version": "9.1",
        "rules": [{"id": 1, "text": "An invented rule."}],
        "sessions": [
            part(
                "ember",
                "Ember · first",
                [q("e.1"), q("e.2", when={"question": "e.1", "equals": "yes"}), q("e.3", ai="none")],
            ),
            part(
                "brook",
                "Brook · second",
                [q("b.1"), q("b.2"), q("b.3")],
                needs={"kept": ["ember"], "why": "the brook starts from the ember"},
                branches=[
                    {
                        "id": "b-detour",
                        "when": {"question": "b.1", "equals": "skip it"},
                        "replaces_questions": ["b.2"],
                        "questions": [q("b.d1")],
                    }
                ],
            ),  # fmt: skip
            part(
                "crow",
                "Crow · last",
                [q("c.1")],
                keep="none",
                ends_setup=True,
                needs={"kept": ["brook"], "why": "the crow follows the brook"},
            ),
            part(
                "dusk",
                "Dusk · later",
                [q("d.1")],
                moment="second_weekly_review",
                optional=True,
                repeat="per_live_goal",
                scope="live_goal",
                needs={"kept": ["ember"], "scope_is": "any_related_goal", "why": "the dusk is for a goal of the ring"},
            ),
        ],
    }


@pytest.fixture
def swapped(tmp_path):
    path = tmp_path / "invented-script.json"
    path.write_text(json.dumps(invented()), encoding="utf-8")
    swap = ScriptSwap()
    swap.use(json.loads(path.read_text(encoding="utf-8")))
    yield
    swap.restore()


@pytest.fixture
def store(tmp_path, swapped):  # noqa: ARG001
    s = loaded(tmp_path)
    yield s
    s.close()


@pytest.fixture
def empty(tmp_path, swapped):  # noqa: ARG001
    s = blank(tmp_path)
    yield s
    s.close()


def drafted(store, qid, item, value, **kw):
    owner = next(
        p["id"]
        for p in invented()["sessions"]
        for x in p["questions"] + [y for b in p["branches"] for y in b["questions"]]
        if x["id"] == qid
    )
    put(store, qid, item, value, part=kw.pop("part", owner), **kw)


# ---------------------------------------------------------------- the order, the label, the version: from the file
def test_a_blank_store_gives_the_invented_scripts_first_part_with_its_own_label_and_version(empty):
    r = read(empty)
    assert r["script_version"] == "9.1" and r["rules"] == invented()["rules"]
    assert (r["session"]["id"], at(r["position"]), r["position"]["label"]) == ("ember", ("e.1", "0"), "Ember · first")
    assert [x["id"] for x in r["questions"]] == ["e.1", "e.2", "e.3"]
    assert read(empty, session="ember")["position"] == r["position"]


def test_the_next_part_is_the_first_not_done_in_the_files_order_and_a_real_parts_id_names_nothing(empty):
    for done, nxt in (((), "ember"), (("ember",), "brook"), (("brook", "ember"), "crow")):
        kept(empty, *done)
        assert read(empty)["session"]["id"] == nxt, done
    for gone in ("centre", "ring", "block", 5):
        with pytest.raises(OpError) as seen:
            read(empty, session=gone)
        assert seen.value.rule == "no_such_session", gone


# ---------------------------------------------------------------- a question's `when`, a person-only question, a branch
def test_a_question_is_asked_only_when_its_own_when_holds_and_person_only_questions_wait_for_an_ai(empty):
    assert at(pos(empty, session="ember")) == ("e.1", "0")
    drafted(empty, "e.1", "0", "no")
    assert at(pos(empty, PAGE, session="ember")) == ("e.3", "0")  # e.2's when does not hold
    ai = pos(empty, AI, session="ember")
    assert ai["question_id"] is None and ai["to_answer_in_app"] == [
        "e.3"
    ]  # an AI is not asked it; it is told it waits in the app
    drafted(empty, "e.1", "0", "yes")
    assert at(pos(empty, PAGE, session="ember")) == ("e.2", "0")  # twin: the condition holds, so it is asked
    drafted(empty, "e.2", "0", "x")
    assert at(pos(empty, PAGE, session="ember")) == ("e.3", "0")
    drafted(empty, "e.3", "0", "x", via="web")
    assert (
        pos(empty, AI, session="ember")["to_answer_in_app"] == []
        and pos(empty, PAGE, session="ember")["question_id"] is None
    )


def test_a_branch_replaces_its_named_questions_when_its_condition_holds_and_not_otherwise(empty):
    kept(empty, "ember")
    drafted(empty, "b.1", "0", "skip it")
    asked, _ = _walk_ids(empty, "brook")
    assert asked == ["b.d1", "b.3"]  # b.2 is replaced by the branch's own question
    set_settings(empty, setup_kept=["ember"])
    drafted(empty, "b.1", "0", "go on")  # twin: the condition does not hold any more
    for qid in ("b.d1", "b.3"):
        empty.query("MATCH (d:Draft {question: $q}) DELETE d RETURN count(d) AS n", {"q": qid})
    asked, _ = _walk_ids(empty, "brook")
    assert asked == ["b.2", "b.3"]


def _walk_ids(store, session):
    asked = []
    for _ in range(10):
        p = pos(store, session=session)
        if p["question_id"] is None:
            return asked, p
        asked.append(p["question_id"])
        drafted(store, p["question_id"], p["item"], "an answer", part=session)
    raise AssertionError(asked)


# ---------------------------------------------------------------- needs, a part for one goal, a part that keeps nothing, the optional part, the end
def test_a_part_opens_when_the_files_needs_hold_and_not_before_with_the_files_own_words(store):
    stopped = refuse(lambda: open_(store, "brook"), "this_part_needs_another_first")
    assert "the brook starts from the ember" in stopped.message
    kept(store, "ember")
    assert open_(store, "brook")["result"]["opened"] is True  # twin
    with pytest.raises(OpError) as seen:
        read(store, session="crow")
    assert seen.value.rule == "this_part_needs_another_first" and "the crow follows the brook" in seen.value.message


def test_a_part_for_one_goal_is_keyed_by_the_goal_and_needs_one_to_be_named(store):
    kept(store, "ember")
    refuse(lambda: open_(store, "dusk", "centre"), "a_part_for_a_goal_names_its_goal")
    assert open_(store, "dusk", "g-a")["result"]["opened"] is True
    assert [str(k) for k in settings_of(store)["setup_opened"]] == ["dusk:g-a"]
    position = mod("ops.setup_position")
    dusk, ember = invented()["sessions"][3], invented()["sessions"][0]
    assert position.is_done(dusk, {"setup_kept": ["dusk:g-a"]}) is True
    assert position.is_done(ember, {"setup_kept": ["ember:g-a"]}) is True  # any key `<id>:<scope>` is the part kept
    assert position.is_done(ember, {"setup_kept": ["embers"]}) is False  # twin: another part's id is not a match


def test_the_part_the_file_marks_optional_is_passed_and_no_other_and_the_part_that_keeps_nothing_is_done_when_opened(
    store,
):
    position = mod("ops.setup_position")
    parts = position.sessions(invented())
    assert [p["id"] for p in parts] == ["ember", "brook", "crow", "dusk"]
    assert [p["id"] for p in parts if position.may_be_passed(p)] == ["dusk"]
    assert [p["id"] for p in parts if position.keeps_none(p)] == ["crow"]
    refuse(lambda: skip(store, "ember"), "only_an_optional_part_is_passed")
    assert skip(store, "dusk")["result"]["skipped"] is True  # twin
    assert position.is_done(parts[3], settings_of(store)) is True
    assert (
        position.is_done(parts[2], {"setup_opened": ["crow"]}) is True
        and position.is_done(parts[2], {"setup_kept": ["crow"]}) is False
    )


def test_the_setup_ends_with_the_part_the_file_says_ends_it_not_with_the_last_part_or_a_number(tmp_path, swapped):  # noqa: ARG001
    store = mod("store").open_store(str(tmp_path / "monday"))
    mod("loader").load_grid(store, completion_grid(), now=NOW_MON)
    mod("schema").ensure(store)
    kept(store, "ember", "brook")
    open_(store, "dusk", "g-a", now=NOW_MON)  # the last part of the file: it does not end the setup
    assert settings_of(store).get("setup_complete_on") is None
    open_(store, "crow", now=NOW_MON)  # `ends_setup`, and Monday holds the day's four tests
    assert str(settings_of(store).get("setup_complete_on"))[:10] == "2026-12-07"
    store.close()
