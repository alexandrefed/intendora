"""0.3.5: a pillar that waits behind its finishing predecessor is placed. The setup never asks its reason to the main goal (answering would link it to the centre and undo the chain), never counts the first draft of the pillars as lacking it, and lists it under its predecessor.

Each check sits beside its twin: a pillar with no predecessor and no link is still asked."""

from support_record_and_patch import NOW_MON

from conftest import mod

BASE = {"important": False, "urgent": False, "owner": "person"}
NEEDS_REASON = "why it helps the main goal"


def grid(*extra):
    return {
        "format": "intendora-grid/1",
        "settings": {"time_zone": "Europe/Paris", "day_start": "04:00"},
        "nodes": [
            {
                "id": "g-main",
                "type": "Goal",
                "title": "Reach one million users",
                "centre": True,
                "test_of_done": "One million people use it.",
                "target_date": "2027-09-01",
                **BASE,
            },
            {
                "id": "g-finish",
                "type": "Goal",
                "title": "Finish and release the app",
                "role": "pillar",
                "lasting": False,
                "test_of_done": "The app is released.",
                "target_date": "2027-03-01",
                **BASE,
            },
            *extra,
        ],
        "links": [
            {"type": "SUPPORTS", "from": "g-finish", "to": "g-main", "reason": "No app, no users.", "position": 1}
        ],
    }


SUCCESSOR = {
    "id": "g-validate",
    "type": "Goal",
    "title": "Validate the product",
    "role": "pillar",
    "lasting": False,
    "test_of_done": "Testers say it works.",
    "target_date": "2027-06-01",
    "predecessor_id": "g-finish",
    "placement_reason": "Finishing the app lets the testers validate the product.",
    "placement_reason_source": "person",
    **BASE,
}


def read(tmp_path, *extra, unwait=None):
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, grid(*extra))
    if unwait:  # the twin: the same pillar, waiting behind no one and linked to no one
        store.query("MATCH (n:Goal {id: $id}) SET n.predecessor_id = NULL RETURN n.id AS id", {"id": unwait})
    try:
        return mod("ops.setup_needs").read(store, {"actor": "person", "via": "web"}, now=NOW_MON, record=False)
    finally:
        store.close()


def lacking_reason(out):
    return {n["id"] for n in out["nodes"] if NEEDS_REASON in n["needs"]}


def test_a_successor_is_not_asked_its_reason_to_the_main_goal(tmp_path):
    out = read(tmp_path, SUCCESSOR)
    assert "g-validate" not in lacking_reason(out)
    assert (out["next"] or {}).get("save") != {"id": "g-validate", "field": "reason"}
    assert "A first draft of the pillars around it" not in out["left"]


def test_a_successor_is_listed_under_its_predecessor(tmp_path):
    out = read(tmp_path, SUCCESSOR)
    node = next(n for n in out["nodes"] if n["id"] == "g-validate")
    assert node["under"] == {"id": "g-finish", "title": "Finish and release the app"}


def test_a_pillar_with_no_predecessor_and_no_link_is_still_asked(tmp_path):
    out = read(tmp_path, SUCCESSOR, unwait="g-validate")
    assert "g-validate" in lacking_reason(out)
