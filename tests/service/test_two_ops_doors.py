"""Slice 2m, review finding 4: two operations take only the doors architecture 8.2 allows. Written by the tester; the builder never edits tests/.

8.2: `mark_ai_list_seen` is W only (the person in the app); `set_low_capacity` is W and M (an agent, whose actor is `agent:*`, is neither).
Names the tests expect, all 409 `refused`, `nothing_written`:
    marking_the_ai_list_seen_happens_in_the_app   (DERIVED name: the architecture names no id; it mirrors `acknowledging_happens_in_the_app`,
                                                   `ops/acknowledge.py:20`, which is specific to acknowledging, so it is not reused)
    an_agent_does_not_set_the_low_capacity_day    (DERIVED name, same reason)
The guard comes before the work, so even a call that would change nothing is refused (through_seq 0, `on: false` with nothing to switch off).
A refusal writes nothing: the event count and `seq` do not move, and the settings keep their value.
"""

import pytest
from support_readiness_and_acknowledge import AGENT, CLI, OTHER_AGENT, mark_seen
from support_record_and_patch import CLOCK_MON, ORIGIN, bad, counts, good, new_key
from support_two_doors import open_grid, p11_grid

from conftest import mod

SEEN = "marking_the_ai_list_seen_happens_in_the_app"
LOW = "an_agent_does_not_set_the_low_capacity_day"


@pytest.fixture
def store(tmp_path):
    s = open_grid(tmp_path / "s", p11_grid())
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def seen_through(store):
    return store.query("MATCH (s:Settings {key:'settings'}) RETURN s.ai_seen_through_seq AS v")[0]["v"]


def low_marks(store):
    return store.query("MATCH (e:Event {kind:'low_capacity'}) RETURN count(e) AS n")[0]["n"]


def seen_as(c, through, headers):
    return c.post(
        "/api/ops/mark_ai_list_seen", json={"through_seq": through, "idempotency_key": new_key()}, headers=headers
    )


def low_as(c, on, headers):
    return c.post("/api/ops/set_low_capacity", json={"on": on, "idempotency_key": new_key()}, headers=headers)


# ---------------------------------------------------------------- mark_ai_list_seen
@pytest.mark.parametrize("through", [1, 0])
@pytest.mark.parametrize("who", [AGENT, OTHER_AGENT, CLI])
def test_only_the_person_in_the_app_marks_the_ai_list_seen(mon, store, who, through):
    n0, mark0 = counts(store), seen_through(store)
    bad(seen_as(mon, through, who), 409, SEEN)
    assert counts(store) == n0 and seen_through(store) == mark0


def test_the_person_in_the_app_still_marks_the_ai_list_seen(mon, store):  # the twin of the refusals above
    n0 = counts(store)
    body = good(mark_seen(mon, 1))
    assert body["result"]["changed"] is True and counts(store)[0] == n0[0] + 1 and seen_through(store) == 1
    assert good(mark_seen(mon, 1))["result"]["changed"] is False  # moving it back or sideways writes nothing, as before


@pytest.mark.parametrize("actor,via", [("person", "ai:c-test"), ("agent:x", "cli"), ("person", "cli")])
def test_the_operation_itself_refuses_a_caller_that_is_not_the_person_in_the_app(store, actor, via):
    from intendora.ops import Refused

    with pytest.raises(Refused) as caught:
        mod("ops.settings").mark_ai_list_seen(
            store, {"through_seq": 1, "idempotency_key": new_key()}, actor=actor, via=via
        )
    assert caught.value.rule == SEEN
    assert seen_through(store) is None


# ---------------------------------------------------------------- set_low_capacity
@pytest.mark.parametrize("on", [True, False])
@pytest.mark.parametrize("who", [AGENT, OTHER_AGENT])
def test_an_agent_does_not_set_the_low_capacity_day(mon, store, who, on):
    n0 = counts(store)
    bad(low_as(mon, on, who), 409, LOW)
    assert counts(store) == n0 and low_marks(store) == 0


def test_the_person_in_the_app_still_switches_low_capacity_on_and_off(mon, store):  # the twin
    assert good(low_as(mon, True, {"Origin": ORIGIN}))["result"]["changed"] is True and low_marks(store) == 1
    assert good(low_as(mon, False, {"Origin": ORIGIN}))["result"]["changed"] is True
    assert good(low_as(mon, True, {"Origin": ORIGIN}))["result"]["changed"] is True and low_marks(store) == 2


@pytest.mark.parametrize("via", ["cli", "web", "ai:c-test"])
def test_the_operation_itself_refuses_an_agent_at_any_door(store, via):
    from intendora.ops import Refused

    with pytest.raises(Refused) as caught:
        mod("ops.low_capacity").set_low_capacity(
            store, {"on": True, "idempotency_key": new_key()}, actor="agent:x", via=via
        )
    assert caught.value.rule == LOW and low_marks(store) == 0
