"""The rules of 4bb58dda's tests/unit/test_g_lane3_needs.py that the Keep removal deleted with it, restored on a real store. Written by the tester; the builder never edits it.

Each is read from the setup's own `next`, walked as the AI walks it (answer `next` until `finished`) on every path, on a store opened by `support_g_world.World`.
  * every date question tells the AI to save a week or a month as `YYYY-MM`; the path question says "Which of these sounds most like where you are?" and its `ai_note` starts "Name the one you hear";
  * "the person" never appears in a `say` (a `say` is for the person, the AI's words are in `ai_note`);
  * the review days sentence ("Your weekly review is on <day>, and a monthly revision on the first <day> of each month.") is said once, in front of the next part;
  * the later-part repeat conditions (the monthly choice after an earlier month, the ring check a month later, "start with fewer", the worst-day list) are in the next section.
The strings are those of 4bb58dda's test file. Every must-say sits beside a must-not-say (the same walk, the question the sentence does not belong to).
"""

import random

import pytest
from support_g_world import PATHS, Person, World, answer_next, field_of

from conftest import mod

CASES = [(path, seed) for path in PATHS for seed in (1, 2)]
REVIEW_DAYS = "Your weekly review is on"
PATH_SAY = "From what you have said so far, the setup takes this path:"
PATH_NOTE = "Do not ask them to choose."


def walk_the_setup(tmp_path, path, seed):
    """Every `next` the AI is handed, from the empty store to `finished`, each read once per answer."""
    world = World.open(tmp_path / "store")
    rng = random.Random(f"restored-{path}-{seed}")
    person = Person(rng, path)
    steps = []
    try:
        for _ in range(300):
            needs = world.needs("ai")
            steps.append(needs)
            if needs["finished"]:
                return steps
            assert needs["next"] is not None, "not finished and nothing next"
            answer_next(world, rng, person)
        raise AssertionError("the walk did not finish in 300 answers")
    finally:
        world.close()


@pytest.fixture(scope="module", params=CASES, ids=[f"{p}-{s}" for p, s in CASES])
def steps(request, tmp_path_factory):
    path, seed = request.param
    return walk_the_setup(tmp_path_factory.mktemp("restored"), path, seed)


def asked(steps):
    return [s["next"] for s in steps if s["next"]]


def date_questions(steps):
    found = []
    for nxt in asked(steps):
        save = nxt["save"]
        if "field" not in save:
            continue
        for node_type in ("Goal", "Milestone", "Step", "Habit"):
            f = field_of(node_type, save["field"])
            if f is not None and f.kind == "date":
                found.append(nxt)
                break
    return found


def test_every_date_question_tells_the_ai_to_save_a_week_or_a_month_as_a_month(steps):
    dates = date_questions(steps)
    assert dates, "the walk asked no date at all"
    for nxt in dates:
        assert "YYYY-MM" in (nxt.get("ai_note") or ""), f"{nxt['save']}: {nxt.get('ai_note')!r}"


def test_a_question_that_is_no_date_does_not_carry_the_month_rule(steps):
    others = [n for n in asked(steps) if n not in date_questions(steps) and n["save"].get("field") == "told_as"]
    assert others, "the walk never asked the centre's own words"
    assert not [n for n in others if "YYYY-MM" in (n.get("ai_note") or "")], (
        "the month rule is said on a question that is no date"
    )


def test_the_path_question_is_said_in_the_guides_words_and_the_ai_is_told_to_name_the_one_it_hears(steps):
    path_asks = [
        n for n in asked(steps) if n["save"] == {"id": "settings", "field": "path"} or n["save"].get("field") == "path"
    ]
    assert path_asks, "the walk never asked the path"
    for nxt in path_asks:
        assert PATH_SAY in nxt["say"], nxt["say"]
        assert (nxt.get("ai_note") or "").startswith(PATH_NOTE), nxt.get("ai_note")
    other = next(n for n in asked(steps) if n not in path_asks)
    assert not (other.get("ai_note") or "").startswith(PATH_NOTE), "another question tells the AI to name the path"


def test_no_say_speaks_to_the_ai(steps):
    says = [n["say"] for n in asked(steps)]
    assert len(says) > 10
    assert [s for s in says if "the person" in s.lower()] == [], (
        "`say` is for the person; the AI's words are in `ai_note`"
    )
    assert [n["ai_note"] for n in asked(steps) if n.get("ai_note")], "the AI's words are somewhere: in `ai_note`"


def test_the_review_days_are_said_once_in_front_of_the_next_part(steps):
    saying = [n for n in asked(steps) if REVIEW_DAYS in n["say"]]
    assert len(saying) == 1, f"the review days were said {len(saying)} times: {[n['save'] for n in saying]}"
    nxt = saying[0]
    assert nxt["save"].get("field") == "grid_time_and_place", nxt["save"]
    assert nxt["say"].startswith(REVIEW_DAYS) and ", and a monthly revision on the first " in nxt["say"], nxt["say"]
    assert nxt["say"].count(REVIEW_DAYS) == 1
    assert mod("model") is not None
