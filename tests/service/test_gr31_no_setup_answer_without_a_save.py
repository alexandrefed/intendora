"""GR31: no setup answer is ever collected "in the wind".

A connection that cannot save (unapproved, or approved as read-only) is told, by read_setup, to stop and say what the person does; it is
given no question. Its save is refused with a plain sentence that names where to go. After the person approves it, its very next save
passes on the same connection (the tool list never changed, so nothing is reconnected). The page's own read is unchanged.
"""

import pytest
from support_store import oauth_who

from conftest import mod
from intendora.ops import OpError

ASK_NOTHING = "Ask the person no setup question"
WHERE = "Open your Intendora app, Settings, Connected AIs"


def as_connection(world, who):
    world.connection, world.slug = who.id, who.slug
    return world


def save_goal(world):
    return mod("mcp.setup_tools").save(
        world.store, world.caller("ai"), type="Goal", fields={"title": "Pass the bar exam", "role": "centre"}
    )


def read(world, who="ai"):
    return mod("ops.setup_needs").read(world.store, world.caller(who), now=world.clock)


def test_gr31_an_unapproved_connection_reads_no_question_and_is_told_to_stop(world):
    as_connection(world, oauth_who(world.store, approved=False))
    out = read(world)
    assert out["can_save"] is False and out["next"] is None
    assert ASK_NOTHING in out["start"] and "Settings, Connected AIs" in out["start"]
    assert "left" in out and out["left"] == []


def test_gr31_its_save_is_refused_with_the_plain_sentence_and_nothing_is_saved(world):
    as_connection(world, oauth_who(world.store, approved=False))
    with pytest.raises(OpError) as refused:
        save_goal(world)
    assert refused.value.rule == "this_connection_is_read_only" and WHERE in refused.value.message
    assert world.state()["nodes"] == []


def test_gr31_approval_in_between_lets_the_next_read_and_save_through_on_the_same_connection(world):
    as_connection(world, oauth_who(world.store, approved=False))
    assert read(world)["next"] is None
    mod("ops.connections").approve_connection(
        world.store, {"connection_id": world.connection, "read_only": False}, actor="person", via="web"
    )
    after = read(world)
    assert "can_save" not in after and after["next"] is not None, "approved: the question comes"
    assert save_goal(world)["node"]["id"] == "pass-the-bar-exam"


def test_gr31_a_connection_approved_as_read_only_is_stopped_too(world):
    as_connection(world, oauth_who(world.store, approved=False))
    mod("ops.connections").approve_connection(
        world.store, {"connection_id": world.connection, "read_only": True}, actor="person", via="web"
    )
    out = read(world)
    assert out["can_save"] is False and out["next"] is None and WHERE in out["start"]


def test_gr31_the_page_reads_its_question_whatever_the_connections_are(world):
    as_connection(world, oauth_who(world.store, approved=False))
    page = read(world, "page")
    assert page["next"] is not None and "can_save" not in page


def test_gr31_a_walk_asks_no_question_from_a_connection_that_cannot_save_and_all_of_them_once_it_can(world):
    as_connection(world, oauth_who(world.store, approved=False))
    for _ in range(5):
        assert read(world)["next"] is None, "a question was handed to a caller that cannot save"
    mod("ops.connections").approve_connection(
        world.store, {"connection_id": world.connection, "read_only": False}, actor="person", via="web"
    )
    assert read(world)["next"] is not None
