"""A part's drafts are served in the order the part asks them: by question, and for a question asked of each thing, in the order of its things
(4.8: the waiting goals in rank order), never in the order of their keys. Written by the lead.

The fault, found on 30 Nov by the Keep screen page test (test_the_answers_stand_in_the_order_they_were_asked): the read served the drafts
`ORDER BY d.key`, so part 6's answers came in goal-id order, not the order the person was asked them.
"""

from datetime import timedelta

import pytest
from support_keepv2 import Sitting
from support_record_and_patch import NOW_MON
from support_setup_drafts_and_tools import body, read
from support_setup_drafts_and_tools import save as raw_save

from conftest import mod

LATER = NOW_MON + timedelta(days=7)


@pytest.fixture
def finished(tmp_path):
    s = Sitting(tmp_path / "sitting")
    s.through("routine:new:4.1.1")
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
    yield s
    s.close()


def test_4_8_is_served_in_the_order_it_was_asked(finished):
    asked = []
    for _ in range(12):
        pos = read(finished.store, session="what-waits", who=finished.who, now=LATER)["position"]
        if pos["question_id"] != "4.8":
            break
        asked.append(pos["item"])
        raw_save(
            finished.store,
            {**body("4.8", f"Not now, so that {len(asked)}.", item=pos["item"]), "session": "what-waits"},
            finished.who,
            now=LATER,
        )
    assert len(asked) >= 2, asked
    if asked == sorted(
        asked
    ):  # the ids are random: on the rare run where rank order is key order, this run could not fail
        pytest.skip("the asked order happens to be the key order in this run")
    served = [
        d["item"]
        for d in read(finished.store, session="what-waits", who=finished.who, now=LATER)["drafts"]
        if d["question"] == "4.8"
    ]
    assert served == asked  # must-match
