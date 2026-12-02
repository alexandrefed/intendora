"""Step 15c, the server side of the monthly revision's offer again (Story 10.3; A-5; AD-21). Written by the tester; the builder never edits tests/.

Used as it is (15n): Settings `revisit_at_first_monthly` (written at Keep, Story 7.2), `note_shown(revisit_question, targets)` which removes each question named from that list, for the person only.
SAID PLAINLY: the page has no read of that list today, so the monthly revision screen cannot know what to offer. Name (derived): the day's header carries `revisit`, a list with one entry for each question id in Settings
`revisit_at_first_monthly`, in the order stored: `{question: "<id>", text: "<the script's question text>", session: "<the part that owns it>"}`; an empty list when nothing is left (the key is always there).
Pinned: that read (red today), and the pieces that already work and must stay (green controls): a note removes exactly the questions it names, a second call writes nothing, and an agent cannot note it (`only_the_person_notes_what_was_shown`), the list untouched.
"""

import pytest
from support_backup_restore_export import demo_store
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN
from support_setup_drafts_and_tools import refuse
from support_setup_position import OWNER, QUESTION

from conftest import mod

LEFT = ["1.2", "2.7b", "3.6"]  # a date left Not yet known, `Not sure yet` at 2.7b, a story of why not reached


@pytest.fixture
def store(tmp_path):
    s = demo_store(tmp_path)
    s.query("MATCH (s:Settings {key: 'settings'}) SET s.revisit_at_first_monthly = $l RETURN s.key AS k", {"l": LEFT})
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def left(store):
    rows = store.query("MATCH (s:Settings {key: 'settings'}) RETURN s.revisit_at_first_monthly AS l")
    return list(rows[0]["l"] or [])


def note(store, targets, actor="person", via="web", key="n-1"):
    return mod("ops.shown").note_shown(
        store,
        {"what": "revisit_question", "targets": targets, "idempotency_key": key},
        actor=actor,
        via=via,
        now=NOW_MON,
    )


def test_the_header_lists_each_question_left_with_its_words_in_the_order_stored(page):
    answer = page.get("/api/day")
    assert answer.status_code == 200, answer.text
    revisit = answer.json()["header"].get("revisit")
    assert revisit is not None, "the day's header has no `revisit` list"
    assert [r["question"] for r in revisit] == LEFT
    for r in revisit:
        assert r["session"] == OWNER[r["question"]], r
        words = QUESTION[r["question"]]["text"]
        if (
            "[" not in words
        ):  # a question with a placeholder is served filled (walk-15; pinned in test_review_due_read.py)
            assert r["text"] == words, r


def test_with_nothing_left_the_header_lists_nothing(page, store):
    note(store, LEFT)
    assert left(store) == []
    assert page.get("/api/day").json()["header"].get("revisit") == []  # the key is there, empty: nothing extra to offer


def test_a_note_removes_exactly_the_questions_it_names_and_a_second_call_writes_nothing(store):
    note(store, ["1.2"])
    assert left(store) == ["2.7b", "3.6"]
    before = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    out = note(store, ["1.2"], key="n-2")  # already gone
    assert out["result"]["changed"] is False
    assert store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"] == before and left(store) == ["2.7b", "3.6"]


def test_an_agent_cannot_note_it_but_the_person_can(store):
    for who, via in (("agent:helper", "cli"), ("agent:walker", "ai:c-test")):
        before = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
        refuse(lambda who=who, via=via: note(store, LEFT, actor=who, via=via), "only_the_person_notes_what_was_shown")
        assert left(store) == LEFT
        assert store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"] == before
    note(store, LEFT)  # the twin
    assert left(store) == []
