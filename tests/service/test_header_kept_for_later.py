# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""The header carries the words of the Notes kept for later: live Notes only, in their order, none when there are none."""

from support_header import header_of_door
from support_record_and_patch import CLOCK_MON
from test_header import on, store  # noqa: F401  (`store`: a fixture, by its exact name)


def note(store, node_id, title, **more):
    props = {"id": node_id, "title": title, **more}
    store.query("CREATE (n:Node:Note) SET n += $props RETURN n.id AS id", {"props": props})


def test_no_notes_means_an_empty_list(client, store):
    assert header_of_door(on(client, store, CLOCK_MON))["kept_for_later"] == []


def test_kept_notes_are_listed_and_a_let_go_or_archived_one_is_not(client, store):
    note(store, "n-b", "paint again")
    note(store, "n-a", "learn the cello")
    note(store, "n-gone", "let go of this", let_go_at="2026-12-01")
    note(store, "n-old", "archived words", archived_at="2026-12-02")
    assert header_of_door(on(client, store, CLOCK_MON))["kept_for_later"] == ["learn the cello", "paint again"]
