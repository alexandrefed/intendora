"""Morning 1 asks 3.2 (the area a success leaned on) once for each success 3.1 holds. Written by the lead (no tester could run on 30 Nov).

The fault, seen in the rehearsal of 30 Nov (part 2a, day 1): 3.2 was asked once, so the second success never got its area, while Keep reads 3.2 by 3.1's
item (_question_mappings: "3.1 by item, each with the area 3.2 gave for the same item") and the month choice shows those areas as the foundations.
"""

from datetime import timedelta

import pytest
from support_keepv2 import Sitting
from support_record_and_patch import NOW_MON
from support_setup_drafts_and_tools import body, read
from support_setup_drafts_and_tools import save as raw_save

from conftest import mod

NOW_TUE = NOW_MON + timedelta(days=1)


@pytest.fixture
def morning(tmp_path):
    s = Sitting(tmp_path / "sitting")
    s.through("routine:new:4.1.1")
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
    yield s
    s.close()


def save_on_tuesday(s, payload):
    out = raw_save(s.store, payload, s.who, now=NOW_TUE)
    assert out.get("ok") is not False, out


def position(s):
    return read(s.store, session="morning-1", who=s.who, now=NOW_TUE)["position"]


def test_with_two_successes_3_2_is_asked_for_the_second_after_the_first(morning):
    save_on_tuesday(morning, body("1.5", "A morning that starts with the grid."))  # morning 1 opens with 1.5
    save_on_tuesday(morning, body("3.1", "Ran my first half marathon", item="1"))
    save_on_tuesday(morning, body("3.1", "Learned to cook for six", item="2"))
    save_on_tuesday(morning, body("3.1", that_is_all=True, item="end"))
    save_on_tuesday(morning, body("3.2", "habits and environment", item="1"))
    at = position(morning)
    assert (at["question_id"], str(at["item"])) == ("3.2", "2"), at  # must-match: the second success's area is asked


def test_with_one_success_3_2_is_done_after_its_one_area(morning):
    save_on_tuesday(morning, body("1.5", "A morning that starts with the grid."))  # morning 1 opens with 1.5
    save_on_tuesday(morning, body("3.1", "Ran my first half marathon", item="1"))
    save_on_tuesday(morning, body("3.1", that_is_all=True, item="end"))
    save_on_tuesday(morning, body("3.2", "habits and environment", item="1"))
    assert position(morning)["question_id"] != "3.2"  # twin: nothing more is asked of 3.2
