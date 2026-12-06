"""Saved JSON that no longer reads is logged with its node and field, then read as empty; it is never silently empty."""

import logging

import pytest
from support_header import open_header
from support_record_and_patch import CLOCK_MON

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = open_header(tmp_path / "s")
    yield s
    s.close()


def messages(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "intendora.errors"]


def test_a_damaged_old_obstacle_text_is_never_read_by_the_day(store, caplog):
    """The plans are nodes now (ADR 0008): a damaged `obstacles_json` the migration left in place is logged there, and the day reads the nodes only."""
    store.query("MATCH (n:Node {id: 'g-centre'}) SET n.obstacles_json = '{broken' RETURN n.id AS id")
    with caplog.at_level(logging.ERROR, logger="intendora.errors"):
        body = mod("ops.day").read_day(store, actor="person", via="web", now=CLOCK_MON)
    assert body["header"]["obstacle_plans"] != [] and messages(caplog) == []


def test_a_sound_obstacle_field_logs_nothing(store, caplog):
    with caplog.at_level(logging.ERROR, logger="intendora.errors"):
        body = mod("ops.day").read_day(store, actor="person", via="web", now=CLOCK_MON)
    assert body["header"]["obstacle_plans"] != [] and messages(caplog) == []


def test_damaged_event_json_is_logged_with_node_and_field_and_read_as_empty(caplog):
    with caplog.at_level(logging.ERROR, logger="intendora.errors"):
        assert mod("ops.confirm")._load("{broken", "n-1", "after_json") == {}
    assert any("n-1" in m and "after_json" in m for m in messages(caplog))
    assert mod("ops.confirm")._load("", "n-1", "after_json") == {}
