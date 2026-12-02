"""Step 9d: `read_node` gives the confirmation sheet what it shows. Written by the tester; the builder never edits tests/.

The browser file (tests/browser/test_confirm_sheet.py) pins the sheet; this file pins the read behind it, over the service's own door
(`GET /api/node/<id>`, the same answer as the `read_node` operation). The grid is `support_confirm_sheet.grid_9d()` and `support_confirm_sheet.seed` makes the
events (its docstring says which node holds what). `floor`, `stretch` and the test of done stay on `node`, as they are today.

Names the tests expect `read_node` to add at the top level of its answer (derived from Story 8.4's data line):
    evidence                  [{kind, node_id, title, ...}] kind is `milestone` (also `date`, ISO), `habit_record` or `agent_work`
                              (also `evidence`, the agent's link as written)
    open_work                 [{node_id, title, type}] the supporting work not yet done, achieved or skipped, never a Habit
    awaiting_acknowledgement  [{node_id, title, event_id, agent}] the agents' done that still wait, beneath this node
    what_stays                [{node_id, title}] the nodes beneath it that also support another live parent
    successor                 {node_id, title, reason, carried_from} or null; `carried_from` is {node_id, title} of the predecessor when the
                              reason would be carried (no placement reason written), else null
Each new list is present (empty) on every Goal and Milestone, and `successor` is null when there is none.
"""

import pytest

from support_confirm_sheet import AGENT_LINK_OK, CARRY_REASON, PERSON_REASON, TODAY, get_json, grid_9d, serve_9d

NEW_KEYS = {"evidence", "open_work", "awaiting_acknowledgement", "what_stays", "successor"}


@pytest.fixture(scope="module")
def url(tmp_path_factory):
    with serve_9d(tmp_path_factory.mktemp("store")) as served:
        yield served


def read(url, node_id):
    answer = get_json(url, f"/api/node/{node_id}")
    assert answer["ok"] is True, answer
    return answer


def ids(items):
    return sorted(i["node_id"] for i in items)


def test_every_goal_and_milestone_carries_the_five_new_fields(url):
    for node_id in ("m-cook-three", "m-ready", "m-solo", "g-sauce", "g-kitchen", "g-meals"):
        answer = read(url, node_id)
        assert set(answer) >= NEW_KEYS, (node_id, sorted(set(NEW_KEYS) - set(answer)))
        for key in ("evidence", "open_work", "awaiting_acknowledgement", "what_stays"):
            assert isinstance(answer[key], list), (node_id, key)


def test_the_node_keeps_its_test_of_done_floor_and_stretch_as_written(url):
    node = read(url, "m-cook-three")["node"]
    assert node["test_of_done"] == "Three different suppers cooked from scratch in seven days."
    assert (node["floor"], node["stretch"]) == ("Two suppers.", "Four suppers.")


def test_the_evidence_is_the_milestones_achieved_the_habit_records_and_the_agents_links(url):
    evidence = read(url, "m-cook-three")["evidence"]
    by_node = {e["node_id"]: e for e in evidence}
    assert by_node["m-first"]["kind"] == "milestone" and by_node["m-first"]["title"] == "First supper cooked"
    assert by_node["m-first"]["date"] == TODAY
    assert by_node["h-lists"]["kind"] == "habit_record" and by_node["h-lists"]["title"] == "Write the list"
    assert by_node["s-agent-ok"]["kind"] == "agent_work" and by_node["s-agent-ok"]["evidence"] == AGENT_LINK_OK
    assert "m-shop-list" not in by_node and "s-open-step" not in by_node, "open work is not evidence"
    assert all({"kind", "node_id", "title"} <= set(e) for e in evidence)


def test_the_open_work_is_what_is_still_open_and_never_what_is_done_achieved_or_a_habit(url):
    answer = read(url, "m-cook-three")
    assert ids(answer["open_work"]) == ["m-shop-list", "s-open-step"]
    assert {w["node_id"]: w["type"] for w in answer["open_work"]} == {"m-shop-list": "milestone", "s-open-step": "step"}
    assert all({"node_id", "title", "type"} <= set(w) for w in answer["open_work"])
    # must-allow twin: a node whose one Step is done has nothing open
    assert read(url, "m-ready")["open_work"] == []


def test_agent_work_awaiting_acknowledgement_lists_only_what_still_waits(url):
    waiting = read(url, "m-cook-three")["awaiting_acknowledgement"]
    assert ids(waiting) == ["s-agent-wait"]
    item = waiting[0]
    assert item["title"] == "Find a recipe book" and item["agent"] == "helper" and item["event_id"]
    assert read(url, "m-ready")["awaiting_acknowledgement"] == []  # must-allow twin: nothing waits there


def test_what_stays_is_the_nodes_that_also_support_another_live_parent(url):
    stays = read(url, "m-cook-three")["what_stays"]
    assert ids(stays) == ["m-shop-list"], "only the node with a second live parent stays"
    assert stays[0]["title"] == "A shopping list I trust"
    assert read(url, "m-solo")["what_stays"] == []


def test_a_successor_with_a_reason_of_the_persons_is_not_carried(url):
    successor = read(url, "m-dinner-party")["successor"]
    assert successor["node_id"] == "m-dinner-party-2" and successor["title"] == "Second dinner, for six"
    assert successor["reason"] == PERSON_REASON
    assert successor["carried_from"] is None


def test_a_successor_with_no_reason_written_carries_the_replaced_links_reason_and_names_the_predecessor(url):
    successor = read(url, "m-carry")["successor"]
    assert successor["node_id"] == "m-carry-next" and successor["title"] == "Shelves labelled"
    assert successor["reason"] == CARRY_REASON
    assert successor["carried_from"] == {"node_id": "m-carry", "title": "Shelf plan agreed"}


def test_a_node_without_a_successor_has_none(url):
    assert read(url, "m-solo")["successor"] is None


def test_reading_writes_nothing(url):
    before = get_json(url, "/api/day")
    for node_id in ("m-cook-three", "m-carry", "g-sauce"):
        read(url, node_id)
    assert get_json(url, "/api/day") == before


def test_an_unknown_node_is_still_refused_with_the_same_words(url):
    """guard: the one thing the minimal read already does; the new fields must not change it."""
    import urllib.error
    import urllib.request

    with pytest.raises(urllib.error.HTTPError) as err:
        urllib.request.urlopen(url + "/api/node/no-such-node")
    assert err.value.code == 404


# ------------------------------------------------------------------ the sheet and readiness say the same thing (architecture 9.1)
# `src/intendora/ops/readiness.py` is the one definition of what counts. The sheet's "nothing open" must agree with its ready verdict,
# so these cases read the node twice: through `read_node` and through the day's `ready`. Grid: `support_confirm_sheet.grid_9d()` plus
#   m-ai     Milestone (g-pantry 7): the Step s-ai and the Habit h-ai, each marked done by the person through an AI
#   m-quest  Milestone (g-pantry 8): the Quest q-all, its Steps qa-1 and qa-2 done by the person, the Quest not delivered
#   m-skip   Milestone (g-meals 6): the Step s-dn done, the Step s-sk skipped
# and the demo's own g-kitchen, which has the ongoing Goal g-health and the parked Goal g-guests beneath it.
import copy  # noqa: E402

from support_readiness_and_acknowledge import ai_done, mark_seen, node_of  # noqa: E402
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN  # noqa: E402

from conftest import mod  # noqa: E402
from support_confirm_sheet import LOADED_AT, post_op  # noqa: E402,F401


def _readiness_grid():
    data = copy.deepcopy(grid_9d())
    base = {"important": False, "urgent": False, "owner": "person"}

    def ms(i, t):
        return {
            "id": i,
            "type": "Milestone",
            "title": t,
            "test_of_done": f"{t} is true.",
            "target_date": "2027-02-01",
            **base,
        }  # noqa: E731

    step = lambda i, t: {"id": i, "type": "Step", "title": t, **base}  # noqa: E731

    def sup(f, to, p):
        return {
            "type": "SUPPORTS",
            "from": f,
            "to": to,
            "reason": f"{f} helps {to}.",
            "position": p,
            "rank": 1,
        }  # noqa: E731

    data["nodes"] += [
        ms("m-ai", "Tools bought"), step("s-ai", "Order the tools"),
        {"id": "h-ai", "type": "Habit", "title": "Sharpen daily", "minimum": "One pass.", "daily_target": 1, "mode": "count",
         "time_slots": [], "schedule": {"kind": "daily"}, **base},
        ms("m-quest", "Knife skills"), {"id": "q-all", "type": "Quest", "title": "Learn the cuts", "result": "I can cut.", **base},
        step("qa-1", "Watch the video"), step("qa-2", "Cut the onions"),
        ms("m-skip", "Shelf sorted"), step("s-dn", "Empty the shelf"), step("s-sk", "Buy new jars"),
    ]  # fmt: skip
    data["links"] += [
        sup("m-ai", "g-pantry", 7), sup("s-ai", "m-ai", 1), sup("h-ai", "m-ai", 2),
        sup("m-quest", "g-pantry", 8), sup("q-all", "m-quest", 1),
        {"type": "STEP_OF", "step": "qa-1", "quest": "q-all", "pos": 1},
        {"type": "STEP_OF", "step": "qa-2", "quest": "q-all", "pos": 2},
        sup("m-skip", "g-meals", 6), sup("s-dn", "m-skip", 1), sup("s-sk", "m-skip", 2),
    ]  # fmt: skip
    return data


@pytest.fixture
def world(tmp_path, client):
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, _readiness_grid(), now=LOADED_AT)
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    done = lambda node, kind="done": c.post(  # noqa: E731
        "/api/ops/record_event",
        json={"kind": kind, "node_id": node, "idempotency_key": f"r-{node}-{kind}"},
        headers={"Origin": ORIGIN},
    )
    for node, kind in (("qa-1", "done"), ("qa-2", "done"), ("s-dn", "done"), ("s-sk", "skipped")):
        assert done(node, kind).json()["ok"] is True
    for node in ("s-ai", "h-ai"):
        assert ai_done(store, node, NOW_MON)["ok"] is True
    yield store, c
    store.close()


def sheet(c, node_id):
    body = c.get(f"/api/node/{node_id}").json()
    assert body["ok"] is True, body
    return body


def verdict(c, node_id):
    return node_of(c, node_id)["ready"]


def test_a_done_reported_through_an_ai_and_not_yet_seen_is_not_evidence_and_does_not_make_the_node_ready(world):
    store, c = world
    assert verdict(c, "m-ai") is False, "readiness itself says not ready"
    body = sheet(c, "m-ai")
    assert "h-ai" not in {e["node_id"] for e in body["evidence"]}, "an unseen AI report is not evidence yet"
    listed = {w["node_id"] for w in body["open_work"]} | {w["node_id"] for w in body["awaiting_acknowledgement"]}
    assert "s-ai" in listed, "the Step the AI reported still gates, so the sheet lists it as readiness does"


def test_once_seen_the_ai_report_is_evidence_and_counts(world):
    """must-allow twin of the arm above."""
    store, c = world
    top = store.query("MATCH (e:Event) RETURN max(e.seq) AS m")[0]["m"]
    assert mark_seen(c, top).json()["ok"] is True
    assert verdict(c, "m-ai") is True
    body = sheet(c, "m-ai")
    assert "h-ai" in {e["node_id"] for e in body["evidence"]}
    assert body["open_work"] == [] and body["awaiting_acknowledgement"] == []


def test_a_quest_whose_live_steps_are_all_done_counts_as_done_though_not_delivered(world):
    store, c = world
    assert verdict(c, "m-quest") is True
    body = sheet(c, "m-quest")
    assert "q-all" not in {w["node_id"] for w in body["open_work"]}
    assert "q-all" in {e["node_id"] for e in body["evidence"]}


def test_a_quest_with_an_open_step_is_open_work(tmp_path, client):
    """must-refuse twin of the arm above: the same Quest with one Step still open is not done, and the sheet says so."""
    store = mod("store").open_store(str(tmp_path / "s"))
    mod("loader").load_grid(store, _readiness_grid(), now=LOADED_AT)
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    c.post(
        "/api/ops/record_event",
        json={"kind": "done", "node_id": "qa-1", "idempotency_key": "only-one"},
        headers={"Origin": ORIGIN},
    )
    assert verdict(c, "m-quest") is False
    assert "q-all" in {w["node_id"] for w in sheet(c, "m-quest")["open_work"]}
    store.close()


def test_a_skipped_step_an_ongoing_goal_and_a_parked_goal_never_appear_in_open_work(world):
    store, c = world
    assert "s-sk" not in {w["node_id"] for w in sheet(c, "m-skip")["open_work"]}
    assert verdict(c, "m-skip") is True
    open_under_centre = {w["node_id"] for w in sheet(c, "g-kitchen")["open_work"]}
    assert "g-health" not in open_under_centre, "an ongoing Goal never gates"
    assert "g-guests" not in open_under_centre, "a parked Goal never gates"
    assert "m-dinner-party" in open_under_centre, "must-allow: an ordinary open Milestone beneath it is listed"


@pytest.mark.parametrize("node_id", ["m-ai", "m-quest", "m-skip", "m-ready", "m-cook-three", "g-kitchen"])
def test_the_sheets_nothing_open_agrees_with_readiness_for_each_seeded_node(world, node_id):
    """Where a node has at least one done supporter, `ready` is exactly 'nothing open and nothing waiting' on the sheet."""
    store, c = world
    if node_id == "m-ready":
        c.post(
            "/api/ops/record_event",
            json={"kind": "done", "node_id": "s-ready", "idempotency_key": "r-ready"},
            headers={"Origin": ORIGIN},
        )
    body = sheet(c, node_id)
    nothing_open = body["open_work"] == [] and body["awaiting_acknowledgement"] == []
    assert verdict(c, node_id) is nothing_open, (
        node_id,
        verdict(c, node_id),
        body["open_work"],
        body["awaiting_acknowledgement"],
    )
