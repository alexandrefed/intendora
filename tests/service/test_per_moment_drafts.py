"""A part asked at each moment (the ring check) reads its answers from the run they were saved under. Written by the lead (no tester could run
on 30 Nov).

The fault, seen in the rehearsal of 30 Nov (part 2b, day 7): ChatGPT saved 4.10 in the script's own shape under the run the position named
(scope "1": {"choice": "Add one", "title": "my body", "position": 6}, then `That is all`, then 4.3's reason), and Keep keeps that run's drafts,
but the read looked for the part's answers under `centre`, so the position stayed on 4.10 and the page showed nothing chosen.
"""

from datetime import timedelta

import pytest
from support_keepv2 import Sitting
from support_record_and_patch import NOW_MON
from support_setup_drafts_and_tools import body, read
from support_setup_drafts_and_tools import save as raw_save

from conftest import mod


@pytest.fixture
def ring(tmp_path):
    s = Sitting(tmp_path / "sitting")
    s.through("routine:new:4.1.1")
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
    yield s
    s.close()


def test_a_ring_check_answered_under_its_run_moves_on(ring):
    later = NOW_MON + timedelta(days=7)
    before = read(ring.store, session="ring-check", who=ring.who, now=later)["position"]
    run = before["scope"]
    assert before["question_id"] == "4.10", before
    raw_save(
        ring.store,
        body("4.10", {"choice": "Add one", "title": "my body", "position": 6}, item="1", scope=run),
        ring.who,
        now=later,
    )
    raw_save(ring.store, body("4.10", that_is_all=True, item="end", scope=run), ring.who, now=later)
    after = read(ring.store, session="ring-check", who=ring.who, now=later)["position"]
    assert after["question_id"] != "4.10", after  # must-match: the run's own answers count
    served = read(ring.store, session="ring-check", who=ring.who, now=later)["drafts"]
    assert any(d["question"] == "4.10" and d["item"] == "1" for d in served)  # the page sees what was chosen
