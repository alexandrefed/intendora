"""A store whose guide is older than the packaged one gets the new guide at start, but only before any setup has started (lane B2, reseed).

With no setup run and no draft the stored guide is replaced by the packaged one in one transaction, with a History entry (who: the app,
why: `Guide updated from <old> to <new> before any setup started`). With a run or a draft the stored guide stays, one warning names both
versions, and the update is left to a migration.
"""

import logging

import pytest
from support_store import blank_store

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = blank_store(tmp_path / "r")
    yield s
    s.close()


def make_old(store, version="2.0.11"):
    """The store as an earlier release left it: an older version on the guide and one old line of words."""
    store.query("MATCH (g:Guide {key: 'guide'}) SET g.version = $v", {"v": version})
    store.query("MATCH (q:GuideQuestion {key: '1.1b'}) SET q.why = 'OLD WORDS'")


def why_1_1b(store):
    return store.query("MATCH (q:GuideQuestion {key: '1.1b'}) RETURN q.why AS w")[0]["w"]


def guide_version(store):
    return store.query("MATCH (g:Guide {key: 'guide'}) RETURN g.version AS v")[0]["v"]


def test_an_older_guide_with_no_setup_started_is_replaced_by_the_packaged_one_and_recorded(store):
    packaged = mod("content").packaged_script()
    make_old(store)
    mod("schema").ensure(store)
    assert guide_version(store) == packaged["version"]
    assert why_1_1b(store) != "OLD WORDS"
    assert mod("ops.guide_graph").check(store.query) == []
    events = store.query(
        "MATCH (e:Event {kind: 'guide_edited'})-[:ON]->(:Guide) RETURN e.note AS note, e.actor AS actor"
    )
    assert [e["note"] for e in events] == [
        f"Guide updated from 2.0.11 to {packaged['version']} before any setup started"
    ]
    assert events[0]["actor"] == "system"


def test_a_guide_that_is_current_is_left_alone_and_writes_nothing(store):
    store.query("MATCH (q:GuideQuestion {key: '1.1b'}) SET q.why = 'MINE'")
    mod("schema").ensure(store)
    assert why_1_1b(store) == "MINE"
    assert store.query("MATCH (e:Event {kind: 'guide_edited'}) RETURN count(e) AS n")[0]["n"] == 0


def test_with_a_setup_started_the_old_guide_stays_and_one_warning_names_both_versions(store, caplog):
    packaged = mod("content").packaged_script()
    make_old(store)
    mod("ops.setup_save").save(
        store, {"type": "Goal", "fields": {"title": "x", "role": "centre"}}, actor="person", via="web"
    )
    with caplog.at_level(logging.WARNING):
        mod("schema").ensure(store)
    assert guide_version(store) == "2.0.11" and why_1_1b(store) == "OLD WORDS"
    warned = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING and "2.0.11" in r.getMessage()]
    assert len(warned) == 1 and packaged["version"] in warned[0]


def test_a_guide_with_a_hand_edit_is_kept_and_the_warning_says_so(store, caplog):
    packaged = mod("content").packaged_script()
    mod("ops.guide_graph").edit(
        store,
        {"key": "1.1b", "field": "why", "value": "MY OWN WORDS", "idempotency_key": "hand-1", "why": "mine"},
        actor="person",
        via="cli",
    )
    store.query("MATCH (g:Guide {key: 'guide'}) SET g.version = '2.0.11'")
    with caplog.at_level(logging.WARNING):
        mod("schema").ensure(store)
    assert guide_version(store) == "2.0.11" and why_1_1b(store) == "MY OWN WORDS"
    warned = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING and "2.0.11" in r.getMessage()]
    assert len(warned) == 1 and packaged["version"] in warned[0] and "has hand edits" in warned[0]


def test_the_apps_own_earlier_update_is_not_a_hand_edit(store):
    make_old(store, "2.0.10")
    mod("schema").ensure(store)  # replaced, recorded as the system's
    store.query("MATCH (g:Guide {key: 'guide'}) SET g.version = '2.0.11'")
    store.query("MATCH (q:GuideQuestion {key: '1.1b'}) SET q.why = 'OLD AGAIN'")
    mod("schema").ensure(store)
    assert why_1_1b(store) != "OLD AGAIN"


def test_a_2_0_13_guide_with_no_setup_started_is_replaced_by_2_0_14_and_5_9_names_its_steps_in_words(store):
    """Walk F7: 2.0.16 carries the shape of 5.9's answer (the step's own words, no handle), so a store that kept 2.0.13 would keep asking for handles and the red warning with them."""
    packaged = mod("content").packaged_script()
    assert packaged["version"] == "2.0.20"
    make_old(store, "2.0.13")
    store.query("MATCH (q:GuideQuestion {key: '5.9'}) SET q.ai_note = 'OLD NOTE: item handles'")
    mod("schema").ensure(store)
    assert guide_version(store) == "2.0.20"
    shape = store.query("MATCH (q:GuideQuestion {key: '5.9'}) RETURN q.ai_note AS s")[0]["s"]
    assert shape != "OLD NOTE: item handles" and "word for word" in shape and "handle" not in shape, shape
