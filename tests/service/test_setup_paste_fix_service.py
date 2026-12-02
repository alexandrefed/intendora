"""Fix 2 of the setup and the paste, the service's half (written by the tester; the builder never edits tests/). Two faults found by walking the first sitting in the app (29 Nov 2026).

1  The offer of another goal. After a first goal's 4.11 pick the page opens the part `another-goal`, and from then on the header's `setup.parts` no longer lists it
   (`_parts` asks `is_done`, which a part that keeps nothing answers with "was it ever opened"), although `setup.next_session` still names it once a second goal's
   routine is kept. `Menu` > `Setup questions` draws only what `parts` lists, so the person has no row to open the offer again. DERIVED rule: whenever
   `next_session` is a part, `parts` lists that part as `offered` (a row `Do this now`); once the offers have ended (`Go to my grid`) no offered row stands for it.
2  A paste lands on the question the person is on. Today `propose_pasted` gets only `{session, scope, text}` and files the proposals under the FIRST question of the part
   that takes proposals and does not refuse (4.1 once the person has any line there, else 4.2), so a paste made on 4.2 shows on 4.1's screen and the other way
   round (the page shows a waiting proposal only on the screen of the question it is filed under). DERIVED contract, for the page to follow: `propose_pasted` takes
   an optional `question` (the question on screen); the proposals are filed under it; a question that cannot take them is refused with nothing written and the
   paste is never filed under another question in its place.
Every must-refuse stands beside a must-allow.
"""

import json

import pytest
from support_keepv2 import Sitting, entries, save_entries
from support_record_and_patch import NOW_MON, new_key
from support_setup_drafts_and_tools import body, open_, save

from conftest import mod
from intendora.ops import OpError

HULL, LEARN = "new:4.1.1", "new:4.1.4"
GOOD = {
    "proposals": [
        {"title": "Sailing skills for the crossing", "type": "Goal", "reason": "I cannot cross without them.", "position": 1},
        {"title": "Money for the boat", "type": "Goal", "reason": "Without a budget it never gets finished.", "position": 2},
    ]
}  # fmt: skip


def day_setup(store):
    return mod("ops.day").read_day(store, now=NOW_MON)["header"]["setup"]


def rows_of(store, part):
    return [p for p in day_setup(store)["parts"] if p["id"] == part]


# ---------------------------------------------------------------- 1  the offer of another goal stays reachable
def after_first_routine(path):
    s = Sitting(path)
    s.through(f"routine:{HULL}")
    return s


def second_goal_routine_kept(path):
    """The walk's own state: the 4.11 pick (item 1) saved, the page's `open_session` of the offer, then the second goal's block and routine kept."""
    s = after_first_routine(path)
    save(s.store, body("4.11", {"item": s.ids[LEARN]}, item="1"), s.who)
    open_(s.store, "another-goal", None)
    s.through(f"routine:{LEARN}")
    return s


def offers_ended(path):
    s = second_goal_routine_kept(path)
    save(s.store, body("4.11", {"choice": "Go to my grid"}, item="2"), s.who)
    open_(s.store, "another-goal", None)
    return s


@pytest.fixture
def sitting(tmp_path):
    made = []

    def build(make):
        s = make(tmp_path / f"s{len(made)}" / "store")
        made.append(s)
        return s

    yield build
    for s in made:
        s.close()


def test_the_offer_is_listed_before_any_pick_beside_it_is_the_next_part(sitting):
    s = sitting(after_first_routine)
    assert day_setup(s.store)["next_session"] == "another-goal"
    rows = rows_of(s.store, "another-goal")
    assert len(rows) == 1 and rows[0]["offered"] is True and rows[0]["kept"] is False, (
        rows
    )  # the must-allow twin: green today


def test_the_offer_is_listed_again_after_a_second_goals_routine_when_it_is_the_next_part(sitting):
    s = sitting(second_goal_routine_kept)
    setup = day_setup(s.store)
    assert setup["next_session"] == "another-goal", setup["next_session"]
    rows = rows_of(s.store, "another-goal")
    assert len(rows) == 1, (
        f"`next_session` names a part that `parts` does not list: the person has no row to open it ({setup['next_session']!r})"
    )
    assert rows[0]["offered"] is True and rows[0]["kept"] is False, rows


def test_no_offered_row_stands_for_the_offer_once_the_person_went_to_the_grid(sitting):
    s = sitting(offers_ended)
    setup = day_setup(s.store)
    assert setup["next_session"] == "first-day", setup["next_session"]
    assert [r for r in rows_of(s.store, "another-goal") if r["offered"]] == [], "the offers are over: no row asks again"


def test_every_next_part_has_its_row_through_the_whole_first_sitting(sitting):
    """Beside the three above, the general rule on two real states: `next_session` is always a listed, offered part."""
    for make in (after_first_routine, second_goal_routine_kept):
        s = sitting(make)
        setup = day_setup(s.store)
        listed = [p["id"] for p in setup["parts"] if p["offered"]]
        assert setup["next_session"] in listed, (setup["next_session"], listed)


# ---------------------------------------------------------------- 2  a paste lands on the question the person is on
def ring_until(path, upto, *, four_one_items=None):
    """The centre kept and the ring's answers saved up to, not including, question `upto`; `four_one_items` keeps only that many items of 4.1."""
    s = Sitting(path)
    s.centre()
    ents = entries("ring")
    cut = next((i for i, e in enumerate(ents) if e["id"] == upto), len(ents))
    ents = ents[:cut]
    if four_one_items is not None:
        ents = [e for e in ents if e["id"] != "4.1"] if four_one_items == 0 else _first_items(ents, four_one_items)
    save_entries(s.store, ents, {}, s.who)
    return s


def _first_items(ents, n):
    seen, out = 0, []
    for e in ents:
        if e["id"] == "4.1":
            if seen >= n or e.get("that_is_all"):
                continue
            seen += 1
        out.append(e)
    return out


def paste(store, question=None, *, dry_run=False, text=None):
    payload = {"session": "ring", "scope": "centre", "text": text or json.dumps(GOOD), "idempotency_key": new_key()}
    if question is not None:
        payload["question"] = question
    if dry_run:
        payload["dry_run"] = True
    return mod("ops.paste").propose_pasted(store, payload, actor="person", via="web", now=NOW_MON)


def filed_under(store):
    rows = store.query("MATCH (p:Proposal) RETURN p.question AS question, p.status AS status")
    return sorted((r["question"], r["status"]) for r in rows)


def test_a_paste_made_on_4_2_is_filed_under_4_2_though_4_1_has_the_persons_lines(sitting):
    s = sitting(lambda path: ring_until(path, "4.2"))
    paste(s.store, "4.2")
    assert filed_under(s.store) == [("4.2", "waiting")] * 2, filed_under(s.store)


def test_a_paste_made_on_4_1_with_lines_of_the_persons_own_is_filed_under_4_1(sitting):
    s = sitting(lambda path: ring_until(path, "4.2", four_one_items=1))
    paste(s.store, "4.1")
    assert filed_under(s.store) == [("4.1", "waiting")] * 2, filed_under(s.store)


def test_a_paste_made_on_4_1_before_any_line_is_refused_and_never_filed_under_4_2_in_its_place(sitting):
    s = sitting(lambda path: ring_until(path, "4.1", four_one_items=0))
    with pytest.raises(OpError) as caught:
        paste(s.store, "4.1")
    assert caught.value.rule == "the_person_answers_first", caught.value.rule
    assert filed_under(s.store) == [], "a refused paste wrote something"


def test_the_dry_run_names_the_question_and_writes_nothing(sitting):
    s = sitting(lambda path: ring_until(path, "4.2"))
    out = paste(s.store, "4.2", dry_run=True)
    assert out["ok"] is True and len(out["result"]["would_propose"]) == 2, out
    assert filed_under(s.store) == []
    with pytest.raises(OpError) as caught:
        paste(s.store, "4.3", dry_run=True)  # the same refusal as the write: a dry run says what the write would do
    assert caught.value.rule == "an_ai_cannot_propose_here", caught.value.rule


@pytest.mark.parametrize(
    ("question", "rule"),
    [("4.3", "an_ai_cannot_propose_here"), ("5.1", "a_question_belongs_to_its_session"), ("9.9", "no_such_question")],
)
def test_a_question_that_cannot_take_proposals_is_refused_and_nothing_is_written(sitting, question, rule):
    """4.3 takes the person's own words, 5.1 belongs to another part, 9.9 does not exist; beside them, 4.2 on the same store takes the paste."""
    s = sitting(lambda path: ring_until(path, "4.2"))
    with pytest.raises(OpError) as caught:
        paste(s.store, question)
    assert caught.value.rule == rule, caught.value.rule
    assert filed_under(s.store) == [], f"a paste refused for {question} wrote something"
    paste(s.store, "4.2")
    assert filed_under(s.store) == [("4.2", "waiting")] * 2
