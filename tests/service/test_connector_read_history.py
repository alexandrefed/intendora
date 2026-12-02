"""Slice 5a3: my AI follows the chain from any square up to my centre goal with each reason, and reads history and my morning lines (Story 4.1; section 8.2 rows `goal_chain`, `read_history`, `read_reflections`). Written by the tester; the builder never edits tests/.

Stacked on test/5a2 (it uses `support_connector_reads.py` and the tool lists updated there). Modelled on test_connector_read_day.py: the real app with `/mcp`, a FastMCP client with a token from `connect_ai`.

Names the builder implements (8.2 gives the behaviour; the shapes are derived, the tests use only these):
    tool `goal_chain`      argument `node_id`; `{"node_id", "centre": {"id", "title", ...the centre Goal's own fields, its purposes among them}, "paths": [[hop, ...], ...]}`; a hop is
                           `{"from", "to", "type": "SUPPORTS", "reason", "reason_source"}`, the first hop starts at the asked node and the last ends at the centre; every path up appears once. The centre's purposes are
                           on top unless the person turned `ai_reads_why` off (A-19, A-24): then no purpose text is in the answer, and the paths still are. An unknown id is `not_found` / `no_such_node`; the centre itself has no paths.
    tool `read_history`    arguments `node_id`, `day` (YYYY-MM-DD), `page` (a whole number from 1), `include_note_shown` (default false): `{"events": [{"id", "seq", "kind", "op", "actor", "via", "day", "wording", ...}], "page", "page_size", "total"}`,
                           newest first, `wording` a plain sentence naming the node's title; `note_shown` events (op `note_shown`, AD-21) only with `include_note_shown: true`; a bad day is the rule `a_date_is_year_month_day`
    tool `read_reflections` arguments `from` and `to` (YYYY-MM-DD, both included): `{"reflections": [{"about_day", "sleep", "went_well", "differently", "event_id"}]}`, what `ops.reflect.read_reflections` returns
    all three              `writes` False, readOnlyHint true, openWorldHint false, a title; visible to a read-only connection
"""

import pytest
from support_connector_reads import CHAIN_PATHS, PURPOSE_TEXT, chain_grid, close_world, hops, make_world, normalised
from support_connector_serve import connect
from support_record_and_patch import NOW_MON, NOW_TUE, counts, new_key

from conftest import mod
from intendora.ops import run

NEW = ("goal_chain", "read_history", "read_reflections")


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


def record(w, node_id="h-daily", actor="person", via="web", connection=None):
    return mod("ops.record").record_event(
        w.store,
        {"kind": "done", "node_id": node_id, "idempotency_key": new_key()},
        actor=actor,
        via=via,
        now=w.clock.now,
        connection=connection,
    )


def raw_events(w, node_id, op, count, kind="changed"):
    """`count` events of op `op` on a node, in one transaction (what a later step writes; this slice only reads them)."""
    events = mod("ops.events")

    def work(tx, ctx):
        for _ in range(count):
            events.append_event(tx, ctx, op, node_id=node_id, kind=kind, after={"n": 1})

    run.service_write(w.store, actor="person", via="web", work=work, now=w.clock.now)


# ---------------------------------------------------------------- the three tools are listed, read-only, with a title
@pytest.mark.parametrize("name", NEW)
def test_the_read_tool_is_listed_with_its_hints_and_a_title(world, name):
    w = world()
    tools = w.tools()
    assert name in tools, sorted(tools)
    hints = tools[name].annotations.model_dump(by_alias=True, exclude_none=True)
    assert hints.get("readOnlyHint") is True and hints.get("openWorldHint") is False
    assert (tools[name].title or hints.get("title") or "").strip()


def test_a_read_only_connection_sees_all_three_too(world):  # the twin
    w = world(read_only=True)
    assert set(NEW) <= set(w.tools())


# ---------------------------------------------------------------- goal_chain
def test_goal_chain_gives_every_path_to_the_centre_with_each_reason_and_its_source(world):
    w = world(grid=chain_grid())
    out = w.call("goal_chain", {"node_id": "s-chain"})
    assert out["node_id"] == "s-chain" and out["centre"]["id"] == "g-centre"
    assert hops(out["paths"]) == CHAIN_PATHS, out["paths"]
    assert len(out["paths"]) == 2, "each path once"
    for path in out["paths"]:
        assert path[0]["from"] == "s-chain" and path[-1]["to"] == "g-centre"
        assert all(h["type"] == "SUPPORTS" for h in path)


def test_the_centres_purposes_are_on_top_while_the_person_lets_the_ai_read_why(world):
    w = world(grid=chain_grid())
    out = w.call("goal_chain", {"node_id": "s-chain"})
    assert PURPOSE_TEXT in str(out["centre"]), "the purposes are not on top of the chain"
    assert PURPOSE_TEXT not in str(out["paths"])


def test_with_the_switch_off_no_purpose_text_is_in_the_answer_and_the_paths_still_are(world):
    w = world(grid=chain_grid(), reads_why=False)
    out = w.call("goal_chain", {"node_id": "s-chain"})
    assert PURPOSE_TEXT not in str(out), "a purpose reached an AI the person keeps it from"
    assert hops(out["paths"]) == CHAIN_PATHS and out["centre"]["id"] == "g-centre"


def test_a_habit_with_one_way_up_has_one_path_and_the_centre_has_none(world):
    w = world()
    one = w.call("goal_chain", {"node_id": "h-daily"})
    assert [[(h["from"], h["to"]) for h in p] for p in one["paths"]] == [[("h-daily", "g-a"), ("g-a", "g-centre")]]
    assert w.call("goal_chain", {"node_id": "g-centre"})["paths"] == []
    both = w.call("goal_chain", {"node_id": "h-both"})  # supports g-b and g-park: two ways up
    assert len(both["paths"]) == 2


def test_goal_chain_on_an_unknown_id_is_not_found(world):
    w = world()
    err = w.refusal("goal_chain", {"node_id": "n-does-not-exist"})
    assert err["code"] == "not_found" and err["rule"] == "no_such_node", err


# ---------------------------------------------------------------- read_history
def test_read_history_gives_a_nodes_events_newest_first_with_who_how_when_and_a_wording(world):
    w = world()
    base = w.call("read_history", {"node_id": "h-daily"})["total"]  # what the loader wrote on it
    first = record(w)
    w.clock.advance(60)
    ai = record(w, node_id="h-weekdays", actor="agent:walker", via=f"ai:{w.connection_id}", connection=w.connection_id)
    out = w.call("read_history", {"node_id": "h-daily"})
    events = out["events"]
    assert out["total"] == base + 1 and events[0]["id"] == first["events"][0]["id"], "the newest event comes first"
    e = events[0]
    assert e["kind"] == "done" and e["actor"] == "person" and e["via"] == "web" and e["day"] == "2026-12-07"
    assert isinstance(e["wording"], str) and "h-daily" in e["wording"], e
    assert out["page"] == 1 and out["page_size"] >= 1
    assert all(x["id"] != ai["events"][0]["id"] for x in events), "another node's event is in this node's history"
    other = w.call("read_history", {"node_id": "h-weekdays"})[
        "events"
    ]  # the twin: the AI's own event is its own, with its actor and via
    assert (
        other[0]["actor"] == "agent:walker"
        and other[0]["via"] == f"ai:{w.connection_id}"
        and other[0]["id"] == ai["events"][0]["id"]
    )


def test_read_history_by_day_gives_that_days_events_and_a_quiet_day_gives_no_done(world):
    w = world()
    record(w)
    record(w, node_id="h-weekdays")
    day = w.call("read_history", {"day": "2026-12-07"})
    assert sorted(e["kind"] for e in day["events"] if e["kind"] == "done") == ["done", "done"]
    assert all(e["day"] == "2026-12-07" for e in day["events"]), "an event of another day is in this day's history"
    assert not [e for e in w.call("read_history", {"day": "2026-12-02"})["events"] if e["kind"] == "done"]
    err = w.refusal("read_history", {"day": "tomorrow"})
    assert err["rule"] == "a_date_is_year_month_day", err


def test_note_shown_events_are_left_out_unless_asked_for(world):
    w = world()
    record(w)
    raw_events(w, "h-daily", "note_shown", 2)
    quiet = w.call("read_history", {"node_id": "h-daily"})["events"]
    assert quiet and all(e["op"] != "note_shown" for e in quiet), quiet
    asked = w.call("read_history", {"node_id": "h-daily", "include_note_shown": True})["events"]
    assert sum(1 for e in asked if e["op"] == "note_shown") == 2 and len(asked) == len(quiet) + 2


def test_history_comes_in_pages_newest_first_and_the_last_page_holds_the_rest(world):
    w = world()
    first = w.call("read_history", {"node_id": "g-b"})
    size, base = first["page_size"], first["total"]
    raw_events(w, "g-b", "edit_node", size + 3)
    one = w.call("read_history", {"node_id": "g-b"})
    two = w.call("read_history", {"node_id": "g-b", "page": 2})
    total = base + size + 3
    assert (one["page"], len(one["events"]), one["total"]) == (1, size, total), one["total"]
    assert (two["page"], len(two["events"])) == (2, total - size)
    both = one["events"] + two["events"]
    assert len({e["id"] for e in both}) == total, "an event came twice or not at all"
    seqs = [e["seq"] for e in both]
    assert seqs == sorted(seqs, reverse=True) and len(set(seqs)) == total, "newest first across the pages"
    assert w.call("read_history", {"node_id": "g-b", "page": total // size + 2})["events"] == []


def test_read_history_reads_only_and_an_unknown_node_is_not_found(world):
    w = world()
    before = counts(w.store)
    w.call("read_history", {"day": "2026-12-07"})
    assert counts(w.store) == before
    assert w.refusal("read_history", {"node_id": "n-does-not-exist"})["code"] == "not_found"


# ---------------------------------------------------------------- read_reflections
def reflect(w, now, **lines):
    return mod("ops.reflect").save_reflection(
        w.store, {**lines, "idempotency_key": new_key()}, actor="person", via="web", now=now
    )


def test_read_reflections_gives_the_morning_lines_by_the_day_they_are_about(world):
    w = world()
    reflect(w, NOW_MON, sleep="seven hours", went_well="the call went well")  # about 2026-12-06
    reflect(w, NOW_TUE, differently="start earlier")  # about 2026-12-07
    both = w.call("read_reflections", {"from": "2026-12-06", "to": "2026-12-07"})["reflections"]
    assert [r["about_day"] for r in both] == ["2026-12-06", "2026-12-07"]
    assert (
        both[0]["sleep"] == "seven hours"
        and both[0]["went_well"] == "the call went well"
        and both[1]["differently"] == "start earlier"
    )
    assert both == normalised(mod("ops.reflect").read_reflections(w.store, "2026-12-06", "2026-12-07"))
    one = w.call("read_reflections", {"from": "2026-12-07", "to": "2026-12-07"})["reflections"]
    assert [r["about_day"] for r in one] == ["2026-12-07"], "the range is by day, both ends included"
    assert w.call("read_reflections", {"from": "2026-11-01", "to": "2026-11-30"})["reflections"] == []


def test_the_latest_save_for_a_day_wins_and_a_bad_date_is_refused(world):
    w = world()
    reflect(w, NOW_MON, sleep="first")
    reflect(w, NOW_MON, sleep="second")
    got = w.call("read_reflections", {"from": "2026-12-06", "to": "2026-12-06"})["reflections"]
    assert [r["sleep"] for r in got] == ["second"]
    err = w.refusal("read_reflections", {"from": "yesterday", "to": "2026-12-06"})
    assert err["rule"] == "a_date_is_year_month_day", err


def test_the_three_reads_move_nothing(world):
    w = world(grid=chain_grid())
    reflect(w, NOW_MON, sleep="ok")
    before = counts(w.store)
    w.call("goal_chain", {"node_id": "s-chain"})
    w.call("read_history", {"node_id": "g-a"})
    w.call("read_reflections", {"from": "2026-12-06", "to": "2026-12-07"})
    import time

    time.sleep(
        1.0
    )  # the last-read stamp is the one thing a read may leave, and it moves neither the sequence nor an event
    assert counts(w.store) == before


_ = connect
