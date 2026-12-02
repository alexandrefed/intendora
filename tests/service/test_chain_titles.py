"""Each hop of `goal_chain` carries the title of the node it goes to (steps 13d2 and 16a: the page and the connector read the chain in one call). Written by the tester; the builder never edits tests/.

`ops.chain.goal_chain`'s hops are `{from, to, type, reason, reason_source}`; each gains exactly one key, `title`, the `to` node's own title, and nothing else in a hop or in the answer (`node_id`, `centre`, `paths`) changes.
Pinned in the connector tool's answer and in `GET /api/chain`'s (one function), and with `ai_reads_why` off: an AI still gets the titles (a title is not a purpose) and still no purpose text.
Each check sits beside the existing ones that stay as they are (`test_connector_read_history.py`, `test_chain_route.py`).
"""

import pytest
from support_backup_restore_export import demo_store
from support_connector_reads import CHAIN_PATHS, PURPOSE_TEXT, chain_grid, close_world, hops, make_world
from support_connector_serve import connect  # noqa: F401
from support_readiness_and_acknowledge import AGENT
from support_record_and_patch import CLOCK_MON, ORIGIN, good, post

from conftest import mod

HOP_KEYS = {"from", "to", "type", "reason", "reason_source", "title"}


@pytest.fixture
def world(tmp_path):
    made = []

    def make(**kw):
        w = make_world(tmp_path, grid=kw.pop("grid", None), name=f"store-{len(made)}", **kw)
        made.append(w)
        return w

    yield make
    for w in reversed(made):
        close_world(w)


def titles_of(grid):
    return {n["id"]: n["title"] for n in grid["nodes"]}


def check_hops(answer, titles):
    assert answer["paths"], answer
    for path in answer["paths"]:
        for hop in path:
            assert set(hop) == HOP_KEYS, hop  # one key more than before, no other change
            assert hop["title"] == titles[hop["to"]], hop


def test_the_connector_tool_gives_each_hop_the_title_of_its_target_and_changes_nothing_else(world):
    grid = chain_grid()
    answer = world(grid=grid).call("goal_chain", {"node_id": "s-chain"})
    check_hops(answer, titles_of(grid))
    assert {h["title"] for p in answer["paths"] for h in p} >= {"Survey done"}  # the Milestone on the long path
    assert set(answer) == {"node_id", "centre", "paths"} and answer["centre"]["id"] == "g-centre"
    assert hops(answer["paths"]) == CHAIN_PATHS  # the reasons and their sources are as they were
    assert PURPOSE_TEXT in str(
        answer["centre"]
    )  # the twin: the purposes are still on top while the person lets an AI read why


def test_with_the_switch_off_an_ai_still_gets_the_titles_and_still_no_purpose(world):
    grid = chain_grid()
    answer = world(grid=grid, reads_why=False).call("goal_chain", {"node_id": "s-chain"})
    check_hops(answer, titles_of(grid))
    assert PURPOSE_TEXT not in str(answer) and not [k for k in answer["centre"] if str(k).startswith("purpose_")]


@pytest.fixture
def store(tmp_path):
    s = demo_store(tmp_path)
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


DEMO_TITLES = {"g-pantry": "Pantry in order", "g-kitchen": "A kitchen I cook in every day"}


def test_the_page_route_gives_the_same_titles_as_the_function(page, store):
    body = page.get("/api/chain?node=s-clean-out")
    assert body.status_code == 200, body.text
    answer = body.json()
    check_hops(answer, DEMO_TITLES)
    assert answer == {"ok": True, **mod("ops.chain").goal_chain(store, "s-clean-out")}  # one function behind both doors


def test_an_agent_on_the_page_door_keeps_the_titles_and_loses_the_purposes_while_the_why_is_off(page):
    good(post(page, "set_settings", {"ai_reads_why": False, "idempotency_key": "off-1"}))
    answer = page.get("/api/chain?node=s-clean-out", headers=AGENT)
    assert answer.status_code == 200, answer.text
    check_hops(answer.json(), DEMO_TITLES)
    assert not [k for k in answer.json()["centre"] if str(k).startswith("purpose_")]
