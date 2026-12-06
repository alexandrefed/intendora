"""A node that came from an AI carries `ai_suggested` (decision 0016; his yes of 30 Nov); the arc that reads it: test_rewards_lines_v2.py. Written by the lead (no tester could run on 30 Nov).

Came from an AI: a confirmed AI proposal (outside a part: made at once; inside one: made at Keep), or a setup answer an AI saved that the person
then kept (Keep's `came_through`). A node the person typed on the page has no tag, and a later Keep that only changes a node never adds one.
"""

from support_decide_proposal import decide, proposal
from support_record_and_patch import good
from support_setup import CENTRE_TEST, CENTRE_TITLE, Sitting
from support_store import PAGE
from test_ask_ai_square_service import REASON, ai, mon, one_waiting, store  # noqa: F401  (the fixtures)

from conftest import mod


def tag_of(db, node_id):
    return db.query("MATCH (n:Node {id:$id}) RETURN n.ai_suggested AS t", {"id": node_id})[0]["t"]


def centre_id(db):
    return db.query("MATCH (n:Goal) RETURN n.id AS id")[0]["id"]


# ---------------------------------------------------------------- where the tag is kept
def test_a_confirmed_ai_proposal_makes_a_node_tagged_ai_suggested(mon, store, ai):  # noqa: F811  (pytest fixtures)
    pid = one_waiting(store, ai)
    good(decide(mon, pid, "confirm", reason=REASON))
    assert tag_of(store, proposal(store, pid)["result_id"]) is True  # must-match


def test_a_setup_part_an_ai_saved_and_the_person_kept_tags_what_it_made(tmp_path):
    s = Sitting(tmp_path / "s")
    s.centre()  # saved through the AI connection, kept by the person
    assert tag_of(s.store, centre_id(s.store)) is True  # must-match
    s.close()


def test_the_same_part_typed_on_the_page_tags_nothing(tmp_path):
    s = Sitting(tmp_path / "s")
    fields = {
        "title": CENTRE_TITLE,
        "role": "centre",
        "test_of_done": CENTRE_TEST,
        "target_date": "2028-09",
    }
    mod("ops.setup_save").save(s.store, {"type": "Goal", "fields": fields}, **PAGE)  # the page's own typing
    assert tag_of(s.store, centre_id(s.store)) is None  # twin
    s.close()
