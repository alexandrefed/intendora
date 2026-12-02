"""History says plainly why a finished Step left today's grid, offers no Reverse for it, and never ends a sentence with two full stops.
Written by the lead (night plan F2, 30 Nov; the words are a draft for his veto).

Before: the day roll's event read "Intendora changed <step>." and History offered Reverse on it; a title ending in a full stop gave "..".
"""

from test_roll import app, done_on_monday, roll_events, roll_tuesday, store  # noqa: F401  (the fixtures)

from conftest import mod


def history_rows(db, node_id):
    return mod("ops.history").read_history(db, node_id=node_id)["events"]


def roll_row(db, node_id):
    rolled = {e["id"] for e in roll_events(db) if e["on"] == node_id and e["op"] == "roll_day"}
    rows = [r for r in history_rows(db, node_id) if r["id"] in rolled]
    assert len(rows) == 1, rows
    return rows[0]


def test_the_roll_says_why_the_step_left_todays_grid(store, app):  # noqa: F811
    done_on_monday(store, app, "s-r2")
    roll_tuesday(store)
    row = roll_row(store, "s-r2")
    assert "off today's grid" in row["wording"] and "finished on an earlier day" in row["wording"], row[
        "wording"
    ]  # must-match
    assert "changed" not in row["wording"]


def test_the_roll_offers_no_reverse(store, app):  # noqa: F811
    done_on_monday(store, app, "s-r2")
    roll_tuesday(store)
    row = roll_row(store, "s-r2")
    assert row["cannot_reverse"], row  # the page offers Reverse only where cannot_reverse is empty


def test_a_title_ending_in_a_full_stop_gives_one_full_stop(store, app):  # noqa: F811
    store.query("MATCH (n:Node {id:'s-r2'}) SET n.title = 'Sand the hull.' RETURN n.id AS id")
    done_on_monday(store, app, "s-r2")
    roll_tuesday(store)
    wordings = [r["wording"] for r in history_rows(store, "s-r2")]
    assert wordings and not [w for w in wordings if ".." in w], wordings
    assert any("Sand the hull" in w for w in wordings)
