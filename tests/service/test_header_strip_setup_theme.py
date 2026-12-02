"""On days 1 to 3 the morning strip carries the setup theme waiting that morning (04-daily-use.md line 18). Written by the lead (no tester could run
on 30 Nov).

The gap, seen in the rehearsal of 30 Nov: the strip had no field for the theme, so the page could not say "What has worked before" on day 1.
`morning_strip.setup_theme` is `{session, label}` of the waiting part when that part is a morning theme (moment morning_day_1_to_3), by the same
waiting_part rule as the header's setup line; None on any other day.
"""

from datetime import timedelta

import pytest
from support_keepv2 import Sitting
from support_record_and_patch import NOW_MON
from support_setup_drafts_and_tools import body
from support_setup_drafts_and_tools import save as raw_save

from conftest import mod

NOW_TUE = NOW_MON + timedelta(days=1)


@pytest.fixture
def finished(tmp_path):
    s = Sitting(tmp_path / "sitting")
    s.through("routine:new:4.1.1")
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
    yield s
    s.close()


def strip_on(store, now):
    return mod("ops.day").read_day(store, now=now)["header"]["morning_strip"]


def test_the_day_after_the_first_sitting_the_strip_names_morning_1(finished):
    strip = strip_on(finished.store, NOW_TUE)
    assert strip is not None and strip.get("setup_theme"), strip
    theme = strip["setup_theme"]
    assert theme["session"] == "morning-1" and theme["label"], theme  # must-match: the theme of day 1, with its label
    assert theme["title"] == "What has worked before", (
        theme
    )  # the part's own title from the script, so the strip needs no read of its own


def test_a_strip_with_no_morning_part_waiting_names_no_theme(finished):
    """Twin: four days on, with no morning part kept, morning 1 is still the one waiting; mark the three kept and nothing is a morning theme."""
    props = finished.store.query("MATCH (n:Settings) RETURN properties(n) AS p")[0]["p"]
    kept = [*(props.get("setup_kept") or []), "morning-1", "morning-2", "morning-3"]
    finished.store.query("MATCH (n:Settings) SET n.setup_kept = $k RETURN count(n) AS n", {"k": kept})
    strip = strip_on(finished.store, NOW_TUE)
    assert strip is None or strip.get("setup_theme") is None, strip
