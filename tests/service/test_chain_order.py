"""The paths of `goal_chain` come in one fixed, meaningful order (architecture 8.2 `goal_chain`; Story 7.9 "from the thing done through its Milestone and related Goal to the centre Goal"; `ops.chain.goal_chain`, the one
function behind the connector tool and `GET /api/chain`). Written by the tester; the builder never edits tests/.

A link's id is random per store and the rank is mostly null, so without a rule a fresh store reorders the paths (13d2's first-Done test used to show a path that skips the Milestone). The order, for the paths from the asked node up:
    0. a path whose FIRST hop goes to a Milestone or a Quest (the container the node was broken down under) comes first, whatever else is true: a Step is not placed on the grid, so its link to its own Milestone has
       no position, and the shortcut straight to a Goal (placed) must not win over the chain the person built;
    1. then a path whose every hop is a PLACED link (it has a position) before one with an unplaced or waiting hop;
    2. then fewer hops;
    3. then the hop positions read from the asked node upward, compared in turn (the first hop's position, then the second's ...; an unplaced hop counts as the largest), the smaller first;
    4. then the link ids (a total order; not asserted on its own: positions under one parent are unique, so equal vectors cannot be built through the public data).

The main grid (every store built from it gets new link ids): a Step `s-one` with FOUR ways up to the centre `g-centre`:
    through the Milestone `m-old` ("Old varnish gone"):  s-one -> m-old (no position) -> g-rel (1) -> g-centre (1)      3 hops, the first unplaced
    through the Milestone `m-two`:                        s-one -> m-two (no position) -> g-rel (2) -> g-centre (1)
    through the Milestone `m-n`:                          s-one -> m-n (no position) -> g-rel (3) -> g-centre (1)
    the shortcut straight to the Goal:                    s-one -> g-rel (position 4) -> g-centre (1)                  2 hops, ALL PLACED: the path the old rule put first
Expected order: m-old, m-two, m-n (rule 0 puts the three Milestone paths ahead although each has an unplaced hop and is longer; they tie on 1 and 2, and rule 3 tells them apart by the second hop's position 1, 2, 3), then the shortcut.
Separate small grids with no Milestone at all pin rules 1, 2 and 3 on their own. The same order is asserted across at least five freshly built stores, in `ops.chain.goal_chain`, the connector tool's answer and `GET /api/chain`.
"""

import importlib

import pytest
from support_record_and_patch import CLOCK_MON, LOADED_AT, ORIGIN

from conftest import mod

STORES = 6
BASE = {"important": False, "urgent": False, "owner": "person"}


def sup(frm, to, position=None):
    link = {"type": "SUPPORTS", "from": frm, "to": to, "reason": f"{frm} helps {to}"}
    if position is not None:
        link["position"] = position
    return link


def goal(node_id, title=None, nested=False, **more):
    """A Goal; `live` belongs to a related Goal (one that supports the centre directly), so a nested Goal has none."""
    out = {
        "role": "later",
        "id": node_id,
        "type": "Goal",
        "title": title or node_id,
        "test_of_done": "It is done.",
        **BASE,
        **more,
    }
    if not nested:
        out["live"] = True
    return out


def milestone(node_id, title):
    return {
        "id": node_id,
        "type": "Milestone",
        "title": title,
        "test_of_done": "It is done.",
        "target_date": "2027-03-31",
        **BASE,
    }


def step(node_id="s-one"):
    return {"id": node_id, "type": "Step", "title": "The step", **BASE}


def file_of(nodes, links):
    centre = goal("g-centre", "The centre", centre=True, role="centre", test_of_done="Everything above is true.")
    return {
        "format": "intendora-grid/1",
        "settings": {"time_zone": "Europe/Paris", "day_start": "04:00"},
        "nodes": [centre, *nodes],
        "links": links,
    }


def main_grid():
    return file_of(
        [
            goal("g-rel", "The related goal"),
            milestone("m-old", "Old varnish gone"),
            milestone("m-two", "Second milestone"),
            milestone("m-n", "Third milestone"),
            step(),
        ],
        [
            sup("g-rel", "g-centre", 1),
            sup("m-old", "g-rel", 1),
            sup("m-two", "g-rel", 2),
            sup("m-n", "g-rel", 3),
            sup("s-one", "m-old"),
            sup("s-one", "m-two"),
            sup("s-one", "m-n"),
            sup("s-one", "g-rel", 4),  # the shortcut: placed, shorter
        ],
    )


def build(path, data=None):
    store = mod("store").open_store(str(path))
    mod("loader").load_grid(store, data or main_grid(), now=LOADED_AT)
    return store


def routes(paths):
    """Each path as the ids it goes through, from the first hop's target up to the centre."""
    return [tuple(hop["to"] for hop in path) for path in paths]


EXPECTED = [
    ("m-old", "g-rel", "g-centre"),
    ("m-two", "g-rel", "g-centre"),
    ("m-n", "g-rel", "g-centre"),
    ("g-rel", "g-centre"),
]


@pytest.fixture
def stores(tmp_path):
    made = [build(tmp_path / f"s{i}") for i in range(STORES)]
    yield made
    for s in made:
        s.close()


def test_the_fixture_has_the_four_ways_up_and_distinct_link_ids_in_every_store(stores):
    """guard: the grid really gives four paths, and each fresh store has its own link ids (so a pass cannot come from the ids being alike)."""
    ids = []
    for store in stores:
        assert sorted(routes(mod("ops.chain").goal_chain(store, "s-one")["paths"])) == sorted(EXPECTED)
        ids.append(tuple(sorted(r["id"] for r in store.query("MATCH ()-[r:SUPPORTS]->() RETURN r.id AS id"))))
    assert len(set(ids)) == STORES, "the stores share their link ids"


def test_the_path_through_the_milestone_is_first_in_every_fresh_store_and_the_shortcut_is_last(stores):
    for number, store in enumerate(stores):
        paths = mod("ops.chain").goal_chain(store, "s-one")["paths"]
        assert routes(paths)[0] == EXPECTED[0], f"store {number}: the chain the person built is not first"
        assert [hop["title"] for hop in paths[0]][:1] == ["Old varnish gone"], f"store {number}"
        assert routes(paths)[-1] == ("g-rel", "g-centre"), f"store {number}: the shortcut is not last"


def test_the_paths_come_in_the_same_meaningful_order_in_every_fresh_store(stores):
    for number, store in enumerate(stores):
        assert routes(mod("ops.chain").goal_chain(store, "s-one")["paths"]) == EXPECTED, f"store {number}"


def test_the_connector_tool_answers_the_same_order_in_every_fresh_store(stores):
    tools = importlib.import_module("intendora.mcp.history_tools")
    for number, store in enumerate(stores):
        answer = tools.goal_chain(store, {"actor": "person", "via": "web"}, "s-one")
        assert routes(answer["paths"]) == EXPECTED, f"store {number}"


def test_the_page_route_answers_the_same_order_in_every_fresh_store(stores, client):
    for number, store in enumerate(stores):
        page = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
        body = page.get("/api/chain?node=s-one").json()
        assert routes(body["paths"]) == EXPECTED, f"store {number}"


def test_the_milestone_path_beats_a_shortcut_that_is_both_shorter_and_fully_placed(tmp_path):
    """13d2's case alone: the first Done shows the chain through "Old varnish gone", never the shortcut that skips it, first."""
    data = file_of(
        [goal("g-rel", "The related goal"), milestone("m-old", "Old varnish gone"), step()],
        [sup("g-rel", "g-centre", 1), sup("m-old", "g-rel", 1), sup("s-one", "m-old"), sup("s-one", "g-rel", 4)],
    )
    for number in range(STORES):
        store = build(tmp_path / f"two{number}", data)
        try:
            paths = mod("ops.chain").goal_chain(store, "s-one")["paths"]
            assert routes(paths) == [("m-old", "g-rel", "g-centre"), ("g-rel", "g-centre")], number
            assert [hop["title"] for hop in paths[0]] == ["Old varnish gone", "The related goal", "The centre"]
        finally:
            store.close()


# ---------------------------------------------------------------- no Milestone anywhere: rules 1, 2 and 3 decide
def goals_only(path, nodes, links):
    store = build(path, file_of([*nodes, step()], links))
    return store  # noqa: RET504


def order_in_fresh_stores(tmp_path, name, nodes, links, expected):
    for number in range(STORES):
        store = goals_only(tmp_path / f"{name}{number}", nodes, links)
        try:
            assert routes(mod("ops.chain").goal_chain(store, "s-one")["paths"]) == expected, f"{name} {number}"
        finally:
            store.close()


def test_with_no_milestone_a_path_with_every_hop_placed_comes_before_a_shorter_one_with_an_unplaced_hop(tmp_path):
    """Rule 1: s-one -> g-y (placed) -> g-z -> centre is all placed, 3 hops; s-one -> g-x (no position) -> centre has 2 hops and an unplaced one."""
    nodes = [goal("g-z"), goal("g-y", nested=True), goal("g-x")]
    links = [
        sup("g-z", "g-centre", 1),
        sup("g-x", "g-centre", 2),
        sup("g-y", "g-z", 1),
        sup("s-one", "g-y", 1),
        sup("s-one", "g-x"),
    ]
    order_in_fresh_stores(tmp_path, "rule1", nodes, links, [("g-y", "g-z", "g-centre"), ("g-x", "g-centre")])


def test_with_no_milestone_and_both_placed_the_shorter_path_comes_first(tmp_path):
    """Rule 2: s-one -> g-a (position 5) -> centre, 2 hops, before s-one -> g-b (position 1) -> g-a -> centre, 3 hops."""
    nodes = [goal("g-a"), goal("g-b", nested=True)]
    links = [sup("g-a", "g-centre", 1), sup("g-b", "g-a", 1), sup("s-one", "g-b", 1), sup("s-one", "g-a", 5)]
    order_in_fresh_stores(tmp_path, "rule2", nodes, links, [("g-a", "g-centre"), ("g-b", "g-a", "g-centre")])


def test_with_no_milestone_and_the_same_length_the_positions_from_the_asked_node_upward_decide(tmp_path):
    """Rule 3: two placed paths of two hops. s-one -> g-q is at position 1 of g-q and s-one -> g-p at position 2, so g-q comes first although g-p's second hop (position 1) is smaller than g-q's (position 2): the first hop is compared first."""
    nodes = [goal("g-p"), goal("g-q")]
    links = [sup("g-p", "g-centre", 1), sup("g-q", "g-centre", 2), sup("s-one", "g-q", 1), sup("s-one", "g-p", 2)]
    order_in_fresh_stores(tmp_path, "rule3", nodes, links, [("g-q", "g-centre"), ("g-p", "g-centre")])


def test_with_no_milestone_and_equal_first_positions_the_second_position_decides(tmp_path):
    """Rule 3, in turn: s-one -> g-m (1) -> g-r (1) -> centre and s-one -> g-n (1) -> g-r (2) -> centre: the first hops tie at 1, the second hop 1 < 2 puts the path through g-m first."""
    nodes = [goal("g-r"), goal("g-m", nested=True), goal("g-n", nested=True)]
    links = [
        sup("g-r", "g-centre", 1),
        sup("g-m", "g-r", 1),
        sup("g-n", "g-r", 2),
        sup("s-one", "g-n", 1),
        sup("s-one", "g-m", 1),
    ]
    order_in_fresh_stores(tmp_path, "rule3b", nodes, links, [("g-m", "g-r", "g-centre"), ("g-n", "g-r", "g-centre")])
