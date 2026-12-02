"""The worst-day list (part quiet-day) is offered after the first quiet day, by the script's trigger first_quiet_day. Written by the lead (no tester
could run on 30 Nov).

The fault, seen in the rehearsal of 30 Nov (part 2a, day 5): quiet-day's moment is on_trigger and its trigger is defined in the script ("the first
local day after the first sitting on which at least one square had a target and no Done was recorded"), but no code read it, so the list was never
offered, and without a worst-day list the low-capacity suggestion can never fire. The waiting part (one rule for the header and the AI's read) now
offers it once the mornings are done.
"""

from datetime import timedelta

import pytest
from support_keepv2 import Sitting
from support_record_and_patch import NOW_MON
from support_setup_drafts_and_tools import body
from support_setup_drafts_and_tools import save as raw_save

from conftest import mod
from intendora import content


@pytest.fixture
def finished(tmp_path):
    s = Sitting(tmp_path / "sitting")
    s.through("routine:new:4.1.1")
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
    yield s
    s.close()


def settings_with(store, *kept):
    props = store.query("MATCH (n:Settings) RETURN properties(n) AS p")[0]["p"]
    return {**props, "setup_kept": [*(props.get("setup_kept") or []), *kept]}


MORNINGS = ("morning-1", "morning-2", "morning-3")


def waiting(store, settings, days_after):
    part = mod("ops.setup_read").waiting_part(
        content.load_script(), settings, store.query, NOW_MON.date() + timedelta(days=days_after)
    )
    return part["id"] if part else None


def test_after_quiet_days_with_the_mornings_done_the_worst_day_list_is_offered(finished):
    assert (
        waiting(finished.store, settings_with(finished.store, *MORNINGS), 3) == "quiet-day"
    )  # must-match: days 1 and 2 had no Done


def test_the_day_after_the_first_sitting_nothing_is_quiet_yet(finished):
    assert waiting(finished.store, settings_with(finished.store, *MORNINGS), 1) is None  # twin: no whole day has passed


def test_a_kept_worst_day_list_is_not_offered_again(finished):
    assert waiting(finished.store, settings_with(finished.store, *MORNINGS, "quiet-day"), 3) is None


def test_the_mornings_still_come_first(finished):
    assert waiting(finished.store, settings_with(finished.store), 3) == "morning-1"
