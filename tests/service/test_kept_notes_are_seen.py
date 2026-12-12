"""A thing an AI keeps for later through the setup's own save is seen on the page and in the weekly review.

A Note that answers a setup question is the person's answer, not a thing kept aside: only the Notes that answer none are kept for later. The setup keeps a Note with the label Note only; the page and the review read it from the same query, so a Note kept through the save must come out of both.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_kept_notes_are_seen.py -q -p no:cacheprovider
"""

import pytest
from support_header import header_of_door
from support_record_and_patch import ORIGIN
from support_setup_end import WEDNESDAY, sitting

from conftest import mod

PROBLEM = "I still have not answered the accountant about the VAT letter"
BATTERY = "my laptop battery is dying and I need a new one before the holidays"


@pytest.fixture
def made(tmp_path):
    sat = sitting(tmp_path, pillars=2)
    yield sat.world
    sat.world.close()


def notes(world):
    return [
        r["title"]
        for r in world.store.query("MATCH (n:Note) WHERE NOT (n)-[:ANSWERS]->() RETURN n.title AS title ORDER BY n.id")
    ]


def test_a_note_kept_through_the_save_is_on_the_days_header_and_in_the_weekly_review(made, client):
    made.ai({"type": "Note", "fields": {"title": PROBLEM}})
    assert notes(made) == [PROBLEM]
    day = client(made.store, allowed_origins=[ORIGIN], clock=lambda: WEDNESDAY)
    assert header_of_door(day)["kept_for_later"] == [PROBLEM]
    week = made.needs("ai")["guide"]["for_you"]["week"]
    assert week["kept_notes"] == [PROBLEM]


def test_a_note_made_by_hand_with_both_labels_is_still_listed(made):
    made.store.query("CREATE (n:Node:Note {id: 'a-note', title: 'Ask about the oars'})")
    made.ai({"type": "Note", "fields": {"title": PROBLEM}})
    assert mod("ops.header").kept_for_later(made.store.query) == ["Ask about the oars", PROBLEM]


def test_a_let_go_or_archived_note_kept_through_the_save_is_not_listed(made):
    made.ai({"type": "Note", "fields": {"title": PROBLEM}})
    made.store.query("MATCH (n:Note) SET n.let_go_at = '2026-12-01' RETURN n.id AS id")
    assert mod("ops.header").kept_for_later(made.store.query) == []
