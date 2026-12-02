"""A part about one goal (the block part, the routine part) serves only that goal's drafts. Written by the lead (no tester could run on 30 Nov).

The fault, seen in the ChatGPT rehearsal of 30 Nov: the Keep screen of learning to sail's block part listed the hull's undated Milestone beside its own,
because the setup read filtered the drafts it serves by part only. Keep itself reads a part's drafts by part and scope (LIST_DRAFTS_OF_SESSION_SCOPE),
so the read must give the same set: the page shows what Keep keeps, and the AI never reads another goal's answers as this goal's.
"""

from support_keep_session import ai_store, inner, keep
from support_keepv2 import TITLES, entries, goal_by, save, save_entries
from support_setup_drafts_and_tools import body, read


def kept_ring(path):
    store, who = ai_store(path)
    save_entries(store, entries("centre"), {}, who)
    save(store, body("1.4b", "Yes"))
    assert inner(keep(store, "centre"))["kept"] is True
    save_entries(store, entries("ring"), {}, who)
    assert inner(keep(store, "ring"))["kept"] is True
    ids = [goal_by(store, t)["id"] for t in TITLES.values()]
    return store, who, ids


def scopes_served(out, qid):
    return {d["scope"] for d in out["drafts"] if d["question"] == qid}


def test_the_block_part_of_one_goal_serves_only_that_goals_drafts_to_the_page_and_to_the_ai(tmp_path):
    store, who, ids = kept_ring(tmp_path / "s")
    try:
        a, b = ids[0], ids[1]
        save(store, body("5.1", "A step that belongs to the first goal", item="1", scope=a), who)
        save(store, body("5.1", "A step that belongs to the second goal", item="1", scope=b), who)
        for reader in (None, who):  # the page, then the AI
            out_a = read(store, session="block", scope=a, who=reader)
            out_b = read(store, session="block", scope=b, who=reader)
            assert scopes_served(out_a, "5.1") == {a}, out_a["drafts"]  # must-refuse: no draft of the second goal
            assert scopes_served(out_b, "5.1") == {b}, out_b["drafts"]  # twin, must-allow: the second goal's own
    finally:
        store.close()
