"""Walk F6 and F7: a date that is a month (September 2028) must not be asked in a control that cannot hold it, and must reach the save as that month, never blanked.
The setup screen asks a date in a month control; `Pick a day instead` turns it into a day control. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).
"""

import json

import pytest
from support_setup_app import BROWSER, blank, eventually

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]


def with_a_main_goal(path):
    """A store whose only draft is the main goal, so the next question is the day it is to be reached."""
    store = blank(path)
    out = mod("ops.setup_save").save(
        store,
        {
            "type": "Goal",
            "fields": {"title": "Sail round the island", "role": "centre", "told_as": "Sail round the island."},
        },
        actor="person",
        via="web",
    )
    assert out["ok"], out
    store.query(
        "MERGE (s:Settings {key:'settings'}) SET s.path = 'direction_and_dated_line', s.path_kept_on = '2026-12-07'"
    )  # GR9: the centre's own words, then the path, come before its date
    return store


def test_a_date_is_asked_as_a_month_and_saved_as_the_month(service, pages):
    url, _store, _ = service(with_a_main_goal)
    p = pages(url)
    field = p.page.locator("#setup-home input[type=month]").first
    field.wait_for(state="visible")
    assert field.get_attribute("type") == "month"
    field.fill("2028-09")
    p.tap(p.page.get_by_role("button", name="Next", exact=True))
    assert eventually(lambda: any("2028-09" in json.dumps(w) for w in p.writes("save")))
    sent = [w for w in p.writes("save") if "2028-09" in json.dumps(w)][0]
    assert "2028-09-" not in json.dumps(sent)
    assert sent["fields"]["target_date"] == "2028-09"
