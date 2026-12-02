"""`read_session_script` serves the questions a part asks also (`asks_also.questions`), with their words. Written by the tester; the builder never edits tests/.

Today the served `questions` are the part's own only (`content.questions(script, part)`), so `5.r` of `next-step-unclear` and of `after-this-goal` never reaches the page with its text and answer shape, though the
position already points at it (question_id `5.r`, item `new:5.7.0` after 5.8c). Pinned:
    * for a part with `asks_also.questions`, the served list is the part's own questions in file order, then each asked question ONCE, exactly as the script defines it (the same object the `block` part serves for `5.r`);
    * a part with no `asks_also` serves exactly its own questions, as today (the controls, green today);
    * the position's `question_id` is always one the served list contains, at every stage of `next-step-unclear`.
"""

import pytest
from support_setup_drafts_and_tools import MARK  # noqa: F401
from support_setup_position import PAGE, QUESTION, V2, kept, loaded, put, read

from intendora import content

R_TEXT = "How does this help [related goal]?"
GOAL = "g-a"
STAGES = [  # what the person has answered so far in `next-step-unclear`, in order
    (
        "5.7",
        "0",
        {
            "title": "Replace the two cracked planks",
            "result": "two new planks riveted in.",
            "steps": ["order the larch"],
        },
    ),
    ("5.8a", "0", "I don't know if the transom is rotten inside."),
    ("5.8b", "0", "2026-12-20"),
    ("5.8c", "0", "Whether I replace the transom or treat and seal it."),
]


@pytest.fixture
def store(tmp_path):
    s = loaded(tmp_path)
    yield s
    s.close()


def own(part):
    return [q["id"] for q in content.questions(V2, part)]


def served(store, part, scope=None):
    return read(store, PAGE, session=part, scope=scope)["questions"]


def part_with(asked):
    return next(p for p in V2["sessions"] if p["id"] == asked)


@pytest.mark.parametrize("part_id, keys", [
    ("next-step-unclear", ("centre", "ring", "start", f"block:{GOAL}")),
    ("after-this-goal", ("centre", "ring", "start", f"block:{GOAL}")),
])  # fmt: skip
def test_the_questions_a_part_asks_also_are_served_once_after_its_own_with_their_words(store, part_id, keys):
    kept(store, *keys)
    asked = part_with(part_id)["asks_also"]["questions"]
    assert asked == ["5.r"]
    got = served(store, part_id, GOAL)
    ids = [q["id"] for q in got]
    assert ids == [*own(part_id), *asked], ids  # own first, in file order, then the asked ones, each once
    five_r = got[-1]
    assert five_r == QUESTION["5.r"], "served exactly as the script defines it"
    assert five_r["text"] == R_TEXT and five_r.get("answer_shape") == QUESTION["5.r"]["answer_shape"]
    elsewhere = next(q for q in served(store, "block", GOAL) if q["id"] == "5.r")  # the part that owns it
    assert five_r == elsewhere


@pytest.mark.parametrize("part_id, scope", [
    ("centre", None), ("ring", None), ("morning-1", None), ("cost-and-obstacles", None), ("two-weeks-in", None), ("help", None),
])  # fmt: skip
def test_a_part_with_no_asks_also_serves_exactly_its_own_questions(store, part_id, scope):
    assert not part_with(part_id).get("asks_also")
    kept(store, "centre", "ring", "start", f"block:{GOAL}", "cost-and-obstacles")
    assert [q["id"] for q in served(store, part_id, scope)] == own(part_id)


def test_the_position_always_names_a_question_the_served_list_contains(store):
    kept(store, "centre", "ring", "start", f"block:{GOAL}")
    at_start = read(store, PAGE, session="next-step-unclear", scope=GOAL)
    assert at_start["position"]["question_id"] in [q["id"] for q in at_start["questions"]]
    for qid, item, value in STAGES:
        put(store, qid, item, value, scope=GOAL, part="next-step-unclear")
        out = read(store, PAGE, session="next-step-unclear", scope=GOAL)
        named = out["position"]["question_id"]
        assert named in [q["id"] for q in out["questions"]], (qid, named, [q["id"] for q in out["questions"]])
    assert (
        out["position"]["question_id"] == "5.r"
    )  # after 5.8c the position asks the reason: the question must be served to be asked
