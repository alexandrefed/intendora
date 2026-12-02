"""Slice 5a2: my AI reads any node and any goal's grid, gets the one refusal shape for an unknown id, and each read stamps when it last read (Story 4.1; section 8.2 rows `read_node` and `read_grid`; Appendix C, B8). Written by the tester; the builder never edits tests/.

Modelled on test_connector_read_day.py: the real app with `/mcp` mounted, a FastMCP client with a token from `connect_ai`, every secret-looking value invented. The service clock is a `MovableClock` the test moves.

Names the builder implements (derived from 8.2, B8 and the web reads that already exist; the tests use only these):
    tool `read_node`   argument `node_id`; returns exactly what `ops.node_read.read_node` returns for the same id (`node`, `links` with their reasons and `reason_source`, `left_grid`, `waiting`), through the privacy filter
    tool `read_grid`   argument `node_id` (a Goal or Milestone); returns the body of `ops.page_grid.page_grid` for it (`centre`, `breadcrumb`, nine `blocks`), without the page's `ok`
    both              `writes` False, readOnlyHint true, openWorldHint false, a title; visible to a read-only connection; an unknown id is the one error shape of 8.1 with `code: not_found` and rule `no_such_node`;
                      `read_grid` of a node that is not a Goal or Milestone is refused with the rule `a_grid_is_centred_on_a_goal_or_milestone` (the rule `read_day`'s `centre` already gives)
    B8 stamp          after ANY read tool of the connector succeeds, a job on the store's own thread sets `Connection.last_read_at` from the service clock when the field is empty or at least 60 seconds old.
                      It writes no event, leaves `Meta.seq` where it was, and does not run for a refused call. The stamp may land a moment after the answer, so the tests wait for it (at most 10 s) and, to
                      prove that a stamp did NOT happen, wait 1.5 s.
"""

import time

import pytest
from support_connector_reads import World, as_instant, close_world, make_world, normalised
from support_connector_serve import connect, revoke
from support_record_and_patch import counts

from conftest import mod

NOW_WAIT = 10


@pytest.fixture
def world(tmp_path):
    made = []

    def make(**kw):
        w = make_world(tmp_path, name=f"store-{len(made)}", **kw)
        made.append(w)
        return w

    yield make
    for w in reversed(made):
        close_world(w)


def stamp_of(w, connection_id=None):
    rows = w.store.query(
        "MATCH (c:Connection {id: $id}) RETURN c.last_read_at AS t", {"id": connection_id or w.connection_id}
    )
    return rows[0]["t"]


def wait_for_stamp(w, connection_id=None, unlike=None):
    """The stamp, once it is set (and differs from `unlike`); None when it never comes."""
    end = time.time() + NOW_WAIT
    while time.time() < end:
        t = stamp_of(w, connection_id)
        if t is not None and (unlike is None or as_instant(t) != as_instant(unlike)):
            return t
        time.sleep(0.1)
    return None


def web_node(w, node_id):
    return normalised(mod("ops.node_read").read_node(w.store, node_id, now=w.clock.now))


def web_grid(w, node_id):
    body = normalised(mod("ops.page_grid").page_grid(w.store, node_id, now=w.clock.now))
    body.pop("ok", None)
    return body


# ---------------------------------------------------------------- the two tools are listed, read-only, with a title
@pytest.mark.parametrize("name", ["read_node", "read_grid"])
def test_the_read_tool_is_listed_with_its_hints_a_title_and_a_node_id(world, name):
    w = world()
    tools = w.tools()
    assert name in tools, sorted(tools)
    hints = tools[name].annotations.model_dump(by_alias=True, exclude_none=True)
    assert hints.get("readOnlyHint") is True and hints.get("openWorldHint") is False
    assert (tools[name].title or hints.get("title") or "").strip()
    assert "node_id" in tools[name].input_schema["properties"]


def test_a_read_only_connection_sees_both_tools_too(world):  # the twin: hiding writes must not hide reads
    w = world(read_only=True)
    assert {"read_node", "read_grid"} <= set(w.tools())


# ---------------------------------------------------------------- read_node
def test_read_node_gives_what_the_page_reads_for_the_same_node(world):
    w = world()
    out = w.call("read_node", {"node_id": "g-a"})
    assert out["node"]["id"] == "g-a" and out["node"]["type"] == "Goal"
    assert out == web_node(w, "g-a"), "the AI sees another node than the page"
    child = next(link for link in out["links"] if link["from"] == "h-daily")
    assert child["type"] == "SUPPORTS" and child["to"] == "g-a" and child["reason"] and child["reason_source"], child
    assert isinstance(out["left_grid"], list) and isinstance(out["waiting"], list)


def test_read_node_gives_a_habit_by_its_own_type_and_links(world):
    w = world()
    out = w.call("read_node", {"node_id": "h-daily"})
    assert out["node"]["type"] == "Habit" and out == web_node(w, "h-daily")
    assert any(link["to"] == "g-a" for link in out["links"])


def test_read_node_on_an_unknown_id_is_the_one_refusal_shape_with_code_not_found(world):
    w = world()
    err = w.refusal("read_node", {"node_id": "n-does-not-exist"})
    assert err["code"] == "not_found" and err["rule"] == "no_such_node", err
    assert {"code", "rule", "message", "field", "fix", "nothing_written"} <= set(err)
    assert err["nothing_written"] is True and "n-does-not-exist" in err["message"]
    assert w.call("read_node", {"node_id": "g-a"})["node"]["id"] == "g-a"  # twin: the next call is answered


# ---------------------------------------------------------------- read_grid
def test_read_grid_gives_a_goals_own_nine_blocks_as_the_page_reads_them(world):
    w = world()
    out = w.call("read_grid", {"node_id": "g-a"})
    assert out["centre"]["id"] == "g-a" and len(out["blocks"]) == 9
    assert out == web_grid(w, "g-a"), "the AI sees another grid than the page"
    assert w.call("read_grid", {"node_id": "g-centre"})["centre"]["id"] == "g-centre"


def test_read_grid_on_an_unknown_id_is_not_found_and_on_a_habit_is_refused_for_what_it_is(world):
    w = world()
    assert w.refusal("read_grid", {"node_id": "n-does-not-exist"})["code"] == "not_found"
    err = w.refusal("read_grid", {"node_id": "h-daily"})
    assert err["rule"] == "a_grid_is_centred_on_a_goal_or_milestone", err
    assert w.call("read_grid", {"node_id": "g-b"})["centre"]["id"] == "g-b"  # twin: a Goal is a grid


def test_the_two_reads_write_no_event_and_move_no_sequence(world):
    w = world()
    before = counts(w.store)
    w.call("read_node", {"node_id": "g-a"})
    w.call("read_grid", {"node_id": "g-a"})
    assert wait_for_stamp(w) is not None  # the stamp is the one thing a read may leave
    assert counts(w.store) == before, "a read changed the event count or the sequence"


# ---------------------------------------------------------------- B8: last_read_at
def test_a_first_successful_read_stamps_the_connection_with_the_service_clock_and_nothing_else_moves(world):
    w = world()
    assert stamp_of(w) is None
    before = counts(w.store)
    w.call("read_node", {"node_id": "g-a"})
    stamp = wait_for_stamp(w)
    assert stamp is not None, "no stamp within 10 s"
    assert abs((as_instant(stamp) - w.clock.now).total_seconds()) < 1, (stamp, w.clock.now)
    assert counts(w.store) == before, "the stamp wrote an event or moved Meta.seq"


def test_a_second_read_within_sixty_seconds_leaves_it_unchanged_and_one_after_sixty_moves_it(world):
    w = world()
    w.call("read_node", {"node_id": "g-a"})
    first = wait_for_stamp(w)
    assert first is not None
    w.clock.advance(30)
    w.call("read_node", {"node_id": "g-a"})
    time.sleep(1.5)  # long enough for a stamp that wrongly runs
    assert as_instant(stamp_of(w)) == as_instant(first), "a read 30 s later moved the stamp"
    w.clock.advance(31)  # 61 s after the first stamp
    w.call("read_grid", {"node_id": "g-a"})
    later = wait_for_stamp(w, unlike=first)
    assert later is not None, "a read 61 s after the stamp did not move it"
    assert abs((as_instant(later) - w.clock.now).total_seconds()) < 1


def test_a_refused_read_does_not_stamp_and_a_good_one_on_the_same_connection_does(world):
    w = world()
    w.refusal("read_node", {"node_id": "n-does-not-exist"})
    time.sleep(1.5)
    assert stamp_of(w) is None, "a refused call stamped the connection"
    w.call("read_node", {"node_id": "g-a"})
    assert wait_for_stamp(w) is not None


def test_every_read_tool_stamps_and_each_connection_has_its_own_stamp(world):
    w = world()
    other, other_id = connect(w.store, name="Other")
    w.call("read_day")
    assert wait_for_stamp(w) is not None, "read_day (5a1) did not stamp"
    time.sleep(0.5)
    assert stamp_of(w, other_id) is None, "another connection was stamped"


def test_a_read_only_connection_is_stamped_too_and_a_revoked_one_is_not_asked(world):
    w = world(read_only=True)
    w.call("read_node", {"node_id": "g-a"})
    assert wait_for_stamp(w) is not None
    revoke(w.store, w.connection_id)
    stamped = stamp_of(w)
    w.clock.advance(120)
    with pytest.raises(Exception):  # noqa: B017, PT011
        w.call("read_node", {"node_id": "g-a"})
    time.sleep(1.5)
    assert as_instant(stamp_of(w)) == as_instant(stamped), "a revoked connection was stamped"


_ = World  # the helper's class, imported for the type's sake
