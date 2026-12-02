"""The second link of a node that also serves the nearest Milestone, in the `block` part (Story 7.6; architecture 8.2 `save_draft` and `keep_session`). Written by the tester; the builder never edits tests/.

What the spec says, and what these tests read from it (each reading is "derived"):
    5.r (script 2.0, `answer_shape`)  one call per new node, `item` = that node's handle, a text: the reason on its SUPPORTS link.
    7.6 / script note                 "A thing that serves the nearest Milestone also carries a link to that Milestone, with no position ... the person keeps or rewrites it."
    Decision (orchestrator)           no new script question: the second link's reason is a 5.r draft whose `item` names the second link.

The item form used here (derived): the node's handle, `>`, the nearest Milestone's handle, as `new:5.1.1>new:5.3.3`. The nodes' own 5.r items today are the bare handle of the node
(`new:5.3.<n>`, `new:5.6.0`, a 5.1 handle `new:5.1.<n>`: read in `keep_sessions/block_parts.py` `_reason` and `_add`; the draft key is `<scope>|5.r|<item>`).
A second link has the same `from` handle and the same shape, so the item is the pair of handles; the nearest Milestone is the 5.3 item with the highest number (`_milestones`).

Pinned:
    * a 5.r draft with that item and a reason is accepted (draft key `<goal>|5.r|new:5.1.1>new:5.3.3`);
    * Keep writes a SECOND SUPPORTS link from the node to the nearest Milestone, with that reason, `reason_source: person` and no position, beside the node's first link to the goal;
    * with no such draft no second link is written (the control, in the same test);
    * a second link to a node that is not the nearest Milestone is refused with the rule `a_second_link_goes_to_the_nearest_milestone` (derived name), at `save_draft`, and writes nothing.
"""

import pytest
from support_keep_session import inner, keep, written_state
from support_keepv2 import HULL, SEED_IDS, block_items, entries, fx, goal_by, link, save, save_entries, seeded
from support_setup_drafts_and_tools import body, refuse

NODE = "new:5.1.1"  # picked at 5.9: a Step under the goal with its own first link
NEAREST = "new:5.3.3"  # 5.3's last item
LATER = "new:5.3.2"  # a Milestone that is not the nearest
ITEM = f"{NODE}>{NEAREST}"
RULE = "a_second_link_goes_to_the_nearest_milestone"
REASON = "It moves the planking milestone forward: a sound hull is what the surveyor checks first."
TITLE = block_items()["1"]
NEAREST_TITLE = fx("5.3", "3")["title"]


def hull_block(path):
    store, who = seeded(path, "start")
    save_entries(store, entries("block", scope="new:4.1.1"), SEED_IDS, who)
    return store, who


def second_links(store, node_title, milestone_title):
    return store.query(
        "MATCH (:Step {title: $s})-[r:SUPPORTS]->(m:Milestone {title: $m}) WHERE r.ended_at IS NULL RETURN properties(r) AS p",
        {"s": node_title, "m": milestone_title},
    )


@pytest.fixture
def hull(tmp_path):
    store, who = hull_block(tmp_path / "hull")
    yield store, who
    store.close()


def test_a_second_link_to_a_milestone_that_is_not_the_nearest_is_refused_and_one_to_the_nearest_is_saved(hull):
    """Must-refuse first (the later Milestone, and a node that is no Milestone at all), the must-allow beside it (the nearest)."""
    store, who = hull
    before = written_state(store)
    for target in (LATER, "new:5.6.0"):
        refuse(lambda target=target: save(store, body("5.r", REASON, item=f"{NODE}>{target}", scope=HULL), who), RULE)
        assert written_state(store) == before, target
    out = save(store, body("5.r", REASON, item=ITEM, scope=HULL), who)
    assert out["ok"] is True
    rows = store.query("MATCH (d:Draft {key: $k}) RETURN d.status AS s", {"k": f"{HULL}|5.r|{ITEM}"})
    assert len(rows) == 1 and rows[0]["s"] == "open"


def test_keep_writes_the_second_link_with_its_reason_beside_the_first_and_none_without_the_draft(tmp_path):
    """The control (no draft: no second link, the first link as before) and the case (draft: a second link, the first untouched) on two stores."""
    bare, bare_who = hull_block(tmp_path / "bare")
    full, full_who = hull_block(tmp_path / "full")
    try:
        save(full, body("5.r", REASON, item=ITEM, scope=HULL), full_who)  # first, so a refusal here is the red reason
        assert inner(keep(bare, "block", scope=HULL))["kept"] is True
        assert second_links(bare, TITLE, NEAREST_TITLE) == []
        assert link(bare, goal_by(bare, TITLE, "Step")["id"], HULL)["position"] is not None  # the first link is there

        assert inner(keep(full, "block", scope=HULL))["kept"] is True
        step = goal_by(full, TITLE, "Step")
        nearest = goal_by(full, NEAREST_TITLE, "Milestone")
        second = link(full, step["id"], nearest["id"])
        assert second["reason"] == REASON and second["reason_source"] == "person"
        assert second.get("position") is None
        first = link(full, step["id"], HULL)  # the first link stays, with its own position
        assert first["position"] is not None and first["reason"] != REASON
        assert len(second_links(full, TITLE, NEAREST_TITLE)) == 1
    finally:
        bare.close()
        full.close()
