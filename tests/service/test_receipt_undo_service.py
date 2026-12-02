"""The day read names the square of every Done marked through an AI, whether or not the square is on today's grid.

The page's "Marked through your AI" list (and its Undo keys) must say which square each row is about. It used to look the title up among
the squares of today's grid, so a Done on a Step that is not on today's grid read "Marked through Claude Code: , 17:07" and its key was named
"Undo: ". The day read's header is where the list comes from, so each row carries the square's own `title`.

    GET /api/day -> header.marked_through_ai = [{event_id, seq, node_id, title, connection_name, at}]
        `title` is the square's title as stored, for a square on today's grid and for one that is not.

Run:  uv run pytest -q tests/service/test_receipt_undo_service.py
"""

import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from conftest import mod

TZ = ZoneInfo("Europe/Lisbon")
LOADED_AT = datetime(2026, 11, 30, 9, 0, tzinfo=TZ)
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
AI = "ai:Claude Code"
ON_GRID, ON_GRID_TITLE = "s-clean-out", "Clear out the shelf of expired jars"
OFF_GRID, OFF_GRID_TITLE = "s-buy-knife", "Buy a good chef's knife"


def _store(tmp_path):
    store = mod("store").open_store(os.path.join(str(tmp_path), "store"))
    with open(os.path.join(os.path.dirname(__file__), "..", "fixtures", "demo-grid.json")) as f:
        mod("loader").load_grid(store, json.load(f), now=LOADED_AT)
    return store


def _day_after_ai_dones(tmp_path, nodes):
    store = _store(tmp_path)
    try:
        for n, node in enumerate(nodes, 1):
            out = mod("ops.record").record_event(
                store, {"kind": "done", "node_id": node, "idempotency_key": f"ai-title-{n}"},
                actor="person", via=AI, now=NOW,
            )  # fmt: skip
            assert out["ok"], out
        return mod("ops.day").read_day(store, now=NOW)
    finally:
        store.close()


def test_a_done_on_a_square_not_on_todays_grid_is_listed_with_that_squares_title(tmp_path):
    day = _day_after_ai_dones(tmp_path, [OFF_GRID])
    on_grid = {n["node_id"] for n in day["nodes"]}
    assert OFF_GRID not in on_grid, "the seed is meant to be a square that is not on today's grid"
    rows = [r for r in day["header"]["marked_through_ai"] if r["node_id"] == OFF_GRID]
    assert len(rows) == 1, day["header"]["marked_through_ai"]
    assert rows[0].get("title") == OFF_GRID_TITLE, rows[0]


def test_a_done_on_a_square_on_todays_grid_is_listed_with_its_title_as_before(tmp_path):
    """must-allow beside the refusal above: a row never loses a title it had, and the rest of the row is as it was."""
    day = _day_after_ai_dones(tmp_path, [ON_GRID, OFF_GRID])
    assert ON_GRID in {n["node_id"] for n in day["nodes"]}
    rows = {r["node_id"]: r for r in day["header"]["marked_through_ai"]}
    assert rows[ON_GRID].get("title") == ON_GRID_TITLE, rows[ON_GRID]
    assert rows[OFF_GRID].get("title") == OFF_GRID_TITLE, rows[OFF_GRID]
    for row in rows.values():
        assert {"event_id", "seq", "node_id", "connection_name", "at"} <= set(row), row
        assert row["connection_name"] == "Claude Code"
