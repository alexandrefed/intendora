"""Step 10c, the server half: `keep_reason` (Story 9.3; architecture AD-20 and 8.2 row `keep_reason`). Written by the tester; the builder never edits tests/.

Spec lines read ("derived" where the spec leaves a gap):
    9.3  "`Use these words` ... `keep_reason` keeps the words, sets `reason_source: person` and writes one `changed` event with the old and new source."
         "A reason already the person's, when `keep_reason` is called, then it is refused as already the person's." "A waiting successor's `placement_reason` suggested by an agent, when `keep_reason` is called on the node, then its `placement_reason_source` becomes `person`."
         "An operation run by an agent, through the connector or the command line, when it would write `person` on a new link or on one whose stored source is not `person`, is refused with `only_the_person_makes_a_reason_theirs`; it may write only `suggested:<that agent>`."
    Data  `keep_reason(link id, or node id for its placement_reason)`; one `changed` event with `link_id`, `op` `keep_reason`, `before_json {reason, reason_source}` and `after_json {reason, reason_source: "person"}`.
Names: `POST /api/ops/keep_reason {link_id} | {node_id}, idempotency_key` on the page's door (the person, via web). The refusal ids that are the tester's own (not in the spec) are not pinned: those tests check the code (409 or 422), `nothing_written` and that nothing changed.
"""

import copy

import pytest
from support_edit_node_link import edit_link, link_between, node_props, refused_somehow
from support_record_and_patch import CLOCK_MON, LOADED_AT, ORIGIN, counts, good, new_key, post

from conftest import mini_grid, mod

AGENT = {"Intendora-Agent": "helper"}
NEXT = "It can start when the first is done."


def reason_grid():
    """`mini_grid()` with three reasons not yet the person's: g-a's link to the centre is `suggested:agent:orchestrator`, g-b's `suggested:system`, m-a's `carried:` an invented older link; m-next waits with a placement reason `suggested:agent:orchestrator`."""
    data = copy.deepcopy(mini_grid())
    sources = {"g-a": "suggested:agent:orchestrator", "g-b": "suggested:system"}
    for link in data["links"]:
        if link["type"] == "SUPPORTS" and link["to"] == "g-centre" and link["from"] in sources:
            link["reason_source"] = sources[link["from"]]
    for n in data["nodes"]:
        if n["id"] == "m-next":
            n["placement_reason"], n["placement_reason_source"] = NEXT, "suggested:agent:orchestrator"
    return data


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    mod("loader").load_grid(s, reason_grid(), now=LOADED_AT)
    s.query(
        "MATCH (:Node {id: 'm-a'})-[r:SUPPORTS]->(:Node {id: 'g-centre'}) SET r.reason_source = 'carried:l-older' RETURN count(r) AS n"
    )  # a grid file cannot say `carried:`
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


def keep(c, body, headers=None):
    payload = {**body, "idempotency_key": new_key()}
    if headers is None:
        return post(c, "keep_reason", payload)
    return c.post("/api/ops/keep_reason", json=payload, headers=headers)


def events_of(store, op):
    return store.query(
        "MATCH (e:Event) WHERE e.op = $op RETURN e.kind AS kind, e.link_id AS link_id, e.actor AS actor, e.via AS via, e.before_json AS before, e.after_json AS after ORDER BY e.seq",
        {"op": op},
    )


@pytest.mark.parametrize(
    "child,source", [("g-a", "suggested:agent:orchestrator"), ("g-b", "suggested:system"), ("m-a", "carried:l-older")]
)
def test_keep_reason_makes_the_words_the_persons_with_one_changed_event_holding_the_old_and_new_source(
    mon, store, child, source
):
    link = link_between(store, child, "g-centre")
    assert link["reason_source"] == source
    out = good(keep(mon, {"link_id": link["id"]}))
    assert [e["kind"] for e in out["events"]] == ["changed"], out["events"]
    after = link_between(store, child, "g-centre")
    assert (after["reason"], after["reason_source"]) == (link["reason"], "person"), (
        "the words must not change, only whose they are"
    )
    (event,) = events_of(store, "keep_reason")
    assert (event["kind"], event["link_id"], event["actor"], event["via"]) == ("changed", link["id"], "person", "web")
    assert (
        source in event["before"]
        and link["reason"] in event["before"]
        and '"person"' in event["after"]
        and link["reason"] in event["after"]
    )


def test_a_reason_already_the_persons_is_refused_and_nothing_is_written_beside_the_one_that_is_not(mon, store):
    mine = link_between(store, "g-lone", "g-a")  # a person's own reason
    before = counts(store)
    refused_somehow(keep(mon, {"link_id": mine["id"]}))
    assert counts(store) == before and link_between(store, "g-lone", "g-a")["reason_source"] == "person"
    good(keep(mon, {"link_id": link_between(store, "g-a", "g-centre")["id"]}))  # the twin


def test_a_second_keep_of_the_same_reason_is_refused_as_already_the_persons(mon, store):
    link = link_between(store, "g-a", "g-centre")
    good(keep(mon, {"link_id": link["id"]}))
    before = counts(store)
    refused_somehow(keep(mon, {"link_id": link["id"]}))
    assert counts(store) == before and len(events_of(store, "keep_reason")) == 1


def test_a_waiting_successors_suggested_placement_reason_is_kept_on_the_node(mon, store):
    assert node_props(store, "m-next")["placement_reason_source"] == "suggested:agent:orchestrator"
    good(keep(mon, {"node_id": "m-next"}))
    after = node_props(store, "m-next")
    assert (after["placement_reason"], after["placement_reason_source"]) == (NEXT, "person")
    (event,) = events_of(store, "keep_reason")
    assert (
        event["kind"] == "changed"
        and "suggested:agent:orchestrator" in event["before"]
        and '"person"' in event["after"]
    )
    before = counts(store)
    refused_somehow(keep(mon, {"node_id": "m-next"}))  # already the person's now
    assert counts(store) == before


def test_a_node_with_no_placement_reason_and_an_unknown_id_are_refused(mon, store):
    before = counts(store)
    refused_somehow(keep(mon, {"node_id": "g-lone"}))
    r = keep(mon, {"link_id": "l-does-not-exist"})
    assert r.status_code in (404, 422) and r.json()["error"]["nothing_written"] is True
    assert counts(store) == before
    r = keep(mon, {})
    assert r.status_code in (409, 422) and counts(store) == before


def test_an_agent_cannot_make_a_reason_the_persons_by_keeping_or_by_editing_it(mon, store):
    link = link_between(store, "g-a", "g-centre")
    before = counts(store)
    refused = keep(mon, {"link_id": link["id"]}, AGENT)
    assert refused.status_code == 409 and refused.json()["error"]["rule"] == "only_the_person_makes_a_reason_theirs", (
        refused.text
    )
    edited = mon.post(
        "/api/ops/edit_link",
        json={"link_id": link["id"], "reason": "An agent's rewrite", "idempotency_key": new_key()},
        headers=AGENT,
    )
    assert edited.status_code == 409 and edited.json()["error"]["rule"] == "only_the_person_makes_a_reason_theirs", (
        edited.text
    )
    assert (
        counts(store) == before
        and link_between(store, "g-a", "g-centre")["reason_source"] == "suggested:agent:orchestrator"
    )
    good(edit_link(mon, link["id"], "The person's rewrite"))  # the twin: the person can
    assert link_between(store, "g-a", "g-centre")["reason_source"] == "person"
