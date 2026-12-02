"""The order in which the service names the questions of a goal's block, walking it as a person does (a guard, green by design).
Written by the tester; the builder never edits tests/.

Why it exists: an agent walking the setup in the app saw 4.4 (`for_each: related_goal_made_live`, the last question of the block script) come up between
the 5.2 items and between the 5.r items. This file pins that the service is NOT the one doing it: `position.question_id`, read after each save, names 4.4 once
at most, and when it does it is first (a goal with no test of done is asked for one before its list), never between the items of 5.2 or 5.r. So the fix is the
page's (`advance` in setup.js takes a later question of the script as soon as it holds a draft: the page's side is pinned in
tests/browser/test_setup_screens_fix.py). A change that moves the order in the service breaks this file first.

Must-refuse beside must-allow: the learn goal (no test of done) is asked 4.4 once, first; the hull (live, its test of done answered in `start`) is never asked it.
Every question id and item is read from the served position; every answer is the invented person's own, from the fixture.
"""

import support_keepv2 as keepv2
from support_keepv2 import SEED_IDS, entries, save_entries, seeded
from support_setup_drafts_and_tools import read

HULL, LEARN = "new:4.1.1", "new:4.1.4"  # the fixture's names for the two goals
ORDER = ["4.4", "5.1", "5.1b", "5.2", "5.3", "5.4", "5.6", "5.9", "5.r"]


def positions(store, who, handle, scope):
    """Answer the question the service names, with the fixture's answer for it (a repeated question's end when its items are done), until it names none.
    Returns the question ids named, one for each position read."""
    ents = entries("block", scope=handle)
    seen = []
    for _ in range(120):
        pos = read(store, "block", scope)["position"]
        qid, item = pos.get("question_id"), str(pos.get("item"))
        if not qid:
            return seen
        seen.append(qid)
        exact = [e for e in ents if e["id"] == qid and str(keepv2.subst(e["draft_item"], SEED_IDS)) == item]
        ends = [e for e in ents if e["id"] == qid and (e.get("that_is_all") or str(e["draft_item"]) == "end")]
        pick = (exact or ends or [None])[0]
        assert pick is not None, f"no answer in the fixture for {qid} item {item}"
        save_entries(store, [pick], SEED_IDS, who)
    raise AssertionError(f"no end: {seen}")


def squeeze(ids):
    out = []
    for q in ids:
        if not out or out[-1] != q:
            out.append(q)
    return out


def test_a_goal_with_no_test_of_done_is_asked_4_4_once_first_and_never_between_the_items(tmp_path):
    store, who = seeded(tmp_path / "learn", "start")
    seen = positions(store, who, LEARN, SEED_IDS[LEARN])
    assert seen.count("4.4") == 1 and seen[0] == "4.4", seen
    assert squeeze(seen) == ORDER, f"the questions come in the script's order, 4.4 first and once: {squeeze(seen)}"
    assert seen.count("5.2") >= 3 and seen.count("5.r") >= 3, seen
    store.close()


def test_the_live_hull_is_never_asked_4_4_and_its_questions_come_in_order(tmp_path):
    store, who = seeded(tmp_path / "hull", "start")
    seen = positions(store, who, HULL, SEED_IDS[HULL])
    assert "4.4" not in seen, seen
    assert squeeze(seen) == ORDER[1:], squeeze(seen)
    store.close()
