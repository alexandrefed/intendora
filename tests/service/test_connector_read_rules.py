"""Slice 5a4: my AI reads the rules before it writes, the method guide, and a first traceability list (Story 4.1; section 8.2 rows `read_rules`, `read_method_guide`, `read_traceability`, section 11). Written by the tester; the builder never edits tests/.

Stacked on test/5a3 (it uses `support_connector_reads.py` and the tool lists updated there). Modelled on test_connector_read_day.py.

Names the builder implements (8.2 gives the behaviour; the shapes are derived, the tests use only these):
    tool `read_rules`          no argument; `{"constraints": [{"name", "columns", "text"}], "rules": [{"id", "text"}], "done_is_an_event": {"text", "query"}}`
                               `constraints` is what `SHOW CONSTRAINTS` says NOW (every name, the columns each tests, and a sentence in plain words), `rules` the layer's own rules in plain words (the ids of the
                               grid file's and the operations' rules, such as `a_position_is_1_to_8`), `done_is_an_event` says in a sentence that a Done is an event and gives the query that finds one
    tool `read_traceability`   argument `day` (YYYY-MM-DD, default today); `{"lists": {"blocking_milestones": [{"milestone", "blocked_by": [ids]}], "links_with_no_reason": [{"from", "to"}],
                               "links_not_yet_known": [{"from", "to"}], "links_with_carried_reason": [...], "links_with_suggested_reason": [{"from", "to"}], "done_today_tracing_to_no_goal": [{"node_id"}]}}`
                               (A-10, A-23, AD-20: lists by name, nothing graded); every list is always present
    tool `read_method_guide`   exists since m-split and returns the packaged `content/guide.md` after its frontmatter: kept here as a guard that the 5a4 slice does not change it
    all                        `writes` False, readOnlyHint true, openWorldHint false, a title; visible to a read-only connection; no tool of the connector takes a query string, Cypher or any free search text
"""

import re

import pytest
from support_connector_reads import close_world, make_world, trace_grid
from support_connector_serve import guide_body
from support_record_and_patch import counts, new_key

from conftest import mod

NEW = ("read_rules", "read_traceability")
QUERY_LIKE = (
    "query",
    "cypher",
    "sql",
    "statement",
    "expression",
    "filter",
    "search",
    "where",
    "match",
    "command",
    "script_text",
    "text",
)
KNOWN_RULES = (
    "a_position_is_1_to_8",
    "a_reason_cannot_be_empty",
    "a_parent_has_at_most_eight_positioned_children",
)  # GR23: the constraints the store lists are not repeated here
CYPHER_WORDS = re.compile(r"\b(CREATE CONSTRAINT|REQUIRE|IS UNIQUE|IS NOT NULL|MATCH \()")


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


# ---------------------------------------------------------------- listed, read-only, with a title
@pytest.mark.parametrize("name", NEW)
def test_the_read_tool_is_listed_with_its_hints_and_a_title(world, name):
    w = world()
    tools = w.tools()
    assert name in tools, sorted(tools)
    hints = tools[name].annotations.model_dump(by_alias=True, exclude_none=True)
    assert hints.get("readOnlyHint") is True and hints.get("openWorldHint") is False
    assert (tools[name].title or hints.get("title") or "").strip()


def test_a_read_only_connection_sees_both_too(world):  # the twin
    w = world(read_only=True)
    assert set(NEW) <= set(w.tools())


# ---------------------------------------------------------------- read_rules
def test_read_rules_gives_every_constraint_the_store_has_with_its_columns_and_a_plain_sentence(world):
    w = world()
    out = w.call("read_rules")
    stored = {r["name"]: r for r in w.store.query("SHOW CONSTRAINTS")}
    got = {c["name"]: c for c in out["constraints"]}
    assert set(got) == set(stored) and len(stored) > 10, sorted(set(stored) ^ set(got))
    for name, c in got.items():
        assert c["columns"] == list(stored[name]["properties"]), (name, c)
        assert c["text"].strip() and " " in c["text"].strip(), (name, c)
        assert not CYPHER_WORDS.search(c["text"]), f"{name}: not plain words: {c['text']!r}"


def test_the_constraints_are_read_from_the_store_now_and_not_from_a_list_kept_in_the_code(world):
    w = world()
    w.store.query(
        "CREATE CONSTRAINT a_rule_added_after_the_build IF NOT EXISTS FOR (d:Draft) REQUIRE d.marker_for_the_rules_read IS UNIQUE"
    )
    names = {c["name"] for c in w.call("read_rules")["constraints"]}
    assert "a_rule_added_after_the_build" in names


def test_read_rules_gives_the_layers_own_rules_in_plain_words(world):
    w = world()
    rules = {r["id"]: r for r in w.call("read_rules")["rules"]}
    for rule_id in KNOWN_RULES:
        assert rule_id in rules, sorted(rules)
        assert rules[rule_id]["text"].strip() and not CYPHER_WORDS.search(rules[rule_id]["text"]), rules[rule_id]
    assert "1" in rules["a_position_is_1_to_8"]["text"] and "8" in rules["a_position_is_1_to_8"]["text"]


def test_read_rules_says_that_done_is_an_event_and_gives_the_query_that_finds_one(world):
    w = world()
    done = w.call("read_rules")["done_is_an_event"]
    text = done["text"].lower()
    assert "event" in text and "done" in text, done
    assert "Event" in done["query"] and "done" in done["query"], done
    assert w.store.query(done["query"]) is not None, "the query it gives does not run"  # the twin: it is a real query


def test_read_rules_reads_only(world):
    w = world()
    before = counts(w.store)
    w.call("read_rules")
    assert counts(w.store) == before


# ---------------------------------------------------------------- read_method_guide: the guard
def test_read_method_guide_still_returns_the_packaged_guide_word_for_word(world):
    w = world()
    assert w.call("read_method_guide")["guide"].strip() == guide_body().strip()


# ---------------------------------------------------------------- read_traceability
def with_states(w):
    """Two Dones today, then, with raw Cypher (a grid file cannot say either): a link with no reason, and the way up of one of the two Habits cut."""
    for node in ("h-count2", "h-daily"):
        mod("ops.record").record_event(
            w.store,
            {"kind": "done", "node_id": node, "idempotency_key": new_key()},
            actor="person",
            via="web",
            now=w.clock.now,
        )
    w.store.query(
        "MATCH (:Node {id: 'h-b-only'})-[r:SUPPORTS]->(:Node {id: 'g-b'}) SET r.reason = '', r.reason_source = 'not_asked' RETURN count(r) AS n"
    )
    w.store.query("MATCH (:Node {id: 'h-count2'})-[r:SUPPORTS]->() DELETE r RETURN count(r) AS n")


def pairs(items):
    return {(i["from"], i["to"]) for i in items}


def test_read_traceability_names_each_list_and_what_is_in_it(world):
    w = world(grid=trace_grid())
    with_states(w)
    lists = w.call("read_traceability")["lists"]
    assert set(lists) == {
        "blocking_milestones",
        "links_with_no_reason",
        "links_not_yet_known",
        "links_with_carried_reason",
        "links_with_suggested_reason",
        "done_today_tracing_to_no_goal",
    }
    assert all(isinstance(v, list) for v in lists.values())
    blocking = {b["milestone"]: b["blocked_by"] for b in lists["blocking_milestones"]}
    assert blocking == {"m-chain": ["s-block"]}, blocking
    assert pairs(lists["links_with_no_reason"]) == {("h-b-only", "g-b")}
    assert pairs(lists["links_not_yet_known"]) == {("s-chain", "g-b")}
    assert pairs(lists["links_with_suggested_reason"]) == {("s-chain", "m-chain")}
    assert [d["node_id"] for d in lists["done_today_tracing_to_no_goal"]] == ["h-count2"], (
        "h-daily traces to a goal and is not listed"
    )


def test_a_grid_with_nothing_to_trace_gives_every_list_empty_and_the_day_can_be_named(world):
    w = world()
    lists = w.call("read_traceability", {"day": "2026-12-07"})["lists"]
    assert (
        lists["blocking_milestones"] == []
        and lists["links_with_no_reason"] == []
        and lists["done_today_tracing_to_no_goal"] == []
    )
    err = w.refusal("read_traceability", {"day": "tomorrow"})
    assert err["rule"] == "a_date_is_year_month_day", err


def test_the_two_reads_move_nothing(world):
    w = world(grid=trace_grid())
    before = counts(w.store)
    w.call("read_rules")
    w.call("read_traceability")
    import time

    time.sleep(1.0)
    assert counts(w.store) == before


# ---------------------------------------------------------------- no tool takes a query string
def test_no_tool_of_the_connector_takes_a_query_string_cypher_or_free_search_text(world):
    w = world()
    tools = w.tools()
    assert set(NEW) <= set(tools), sorted(tools)  # the whole list is judged only once the new tools are in it
    for name, tool in tools.items():
        for prop in tool.input_schema.get("properties", {}):
            assert not any(word == prop or prop.startswith(word + "_") for word in QUERY_LIKE), (name, prop)
        assert tool.input_schema.get("additionalProperties") is not True, f"{name} takes any argument at all"
    assert {"goal_chain", "read_history", "read_node", "read_grid", "read_day"} <= set(tools)
