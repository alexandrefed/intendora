"""The day header names the morning part due after the first sitting, as the AI's read does. Written by the lead (no tester could run on 30 Nov).

The fault, seen in the rehearsal of 30 Nov (part 2a, day 1): ChatGPT knew morning 1 was due, the page did not: the header's setup line asked only the
first sitting's order (position.next_session), while the read also asks the part waiting at its moment (setup_read's waiting part). One rule now.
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


def next_session(store, now):
    return mod("ops.day").read_day(store, now=now)["header"]["setup"]["next_session"]


def test_the_day_after_the_first_sitting_the_header_names_morning_1(finished):
    assert next_session(finished.store, NOW_TUE) == "morning-1"  # must-match: what the AI's read gives


def test_the_same_day_the_header_names_nothing(finished):
    assert next_session(finished.store, NOW_MON) is None  # twin: nothing is due the day the sitting finished
