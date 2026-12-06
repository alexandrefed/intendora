"""Setup rebuild T1, test D (decision 0019 point 17, lane B10): research the person asks for is attached to a goal as a reference. Written by the tester; the builder never edits tests/.

A reference is a title, a short summary, its sources and the path of the full document in the person's data folder. The AI attaches it; the page shows it on that goal; every AI or agent reading the goal gets the
summary and the path. Names the builder implements (derived from point 17; the SPEC names no operation):
    intendora.ops.research_refs.attach_research(store, body, *, actor, via, now=None, connection=None, centre=None)
        body     {node_id (a Goal), title, summary (at most 120 words), sources: [text, ..] (at least one), path (relative, inside the data folder, no `..`), idempotency_key}
        refused  `research_attaches_to_a_goal` (any other node type), `a_reference_needs_a_summary`, `a_reference_needs_a_source`, `a_path_stays_in_the_data_folder` (absolute path or `..`); nothing written
        writes   one `changed` event (op `attach_research`) ON the goal, with the actor and via of the caller
    `ops.node_read.read_node` (so the page's `GET /api/node/{id}` and the connector's `read_node`) returns the goal's `research`: `[{title, summary, sources, path, added_by, at}]` newest first
Every refusal sits beside its allowed twin.
"""

import pytest
from support_connector_reads import close_world, make_world
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, open_loaded
from support_store import connect_who

from conftest import mod
from intendora.ops import OpError

REF = {
    "title": "Sleep and training load",
    "summary": "Seven to nine hours is the range most studies agree on; below six, recovery between hard days drops.",
    "sources": ["https://example.org/sleep-review-2024", "Walker, Why We Sleep, ch. 7"],
    "path": "research/2026-12-02-sleep-and-training-load.md",
}


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


def attach(store, who, node_id="g-a", **over):
    body = {"node_id": node_id, **REF, "idempotency_key": f"k-{len(over)}-{node_id}", **over}
    return mod("ops.research_refs").attach_research(store, body, **who.kw, now=NOW_MON)


def events(store):
    return store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]


def test_a_reference_the_ai_attaches_is_returned_by_the_pages_goal_api(store, client):
    who = connect_who(store)
    attach(store, who)
    page = client(store, label="t", allowed_origins=[ORIGIN], clock=CLOCK_MON)
    shown = page.get("/api/node/g-a").json()
    refs = shown["research"] if "research" in shown else shown["node"]["research"]
    assert len(refs) == 1
    ref = refs[0]
    assert {k: ref[k] for k in REF} == REF, "title, summary, sources and path come back exactly as attached"
    assert ref["added_by"] and ref["at"]


def test_the_ais_read_of_that_goal_gets_the_summary_and_the_path(tmp_path):
    w = make_world(tmp_path)
    try:
        who = type(
            "W", (), {"kw": {"actor": "agent:walker", "via": f"ai:{w.connection_id}", "connection": w.connection_id}}
        )()
        attach(w.store, who)
        seen = w.call("read_node", {"node_id": "g-a"})
        refs = seen["research"] if "research" in seen else seen["node"]["research"]
        assert refs[0]["summary"] == REF["summary"] and refs[0]["path"] == REF["path"]
    finally:
        close_world(w)


def test_attaching_is_recorded_in_history_with_who_and_when(store):
    who = connect_who(store)
    attach(store, who)
    entry = mod("ops.history").read_history(store, node_id="g-a")["events"][0]
    assert entry["op"] == "attach_research" and entry["actor"] == who.kw["actor"] and entry["via"] == who.kw["via"]
    assert entry["at"].startswith("2026-12-07T10:00")


def test_a_goal_with_no_reference_reads_an_empty_list(store, client):
    """The allowed twin of the reads above: no reference attached, an empty list rather than a missing key."""
    page = client(store, label="t", allowed_origins=[ORIGIN], clock=CLOCK_MON)
    shown = page.get("/api/node/g-a").json()
    assert (shown["research"] if "research" in shown else shown["node"]["research"]) == []


@pytest.mark.parametrize(
    ("over", "rule"),
    [
        ({"node_id": "h-daily"}, "research_attaches_to_a_goal"),
        ({"summary": "  "}, "a_reference_needs_a_summary"),
        ({"sources": []}, "a_reference_needs_a_source"),
        ({"path": "/Users/someone/secret.md"}, "a_path_stays_in_the_data_folder"),
        ({"path": "../../elsewhere/notes.md"}, "a_path_stays_in_the_data_folder"),
    ],
)
def test_a_reference_that_breaks_a_rule_is_refused_and_writes_nothing_but_the_good_one_goes_through(store, over, rule):
    who = connect_who(store)
    before = events(store)
    with pytest.raises(OpError) as refused:
        attach(store, who, **over)
    assert refused.value.rule == rule and events(store) == before
    attach(store, who)  # the allowed twin
    assert events(store) == before + 1
