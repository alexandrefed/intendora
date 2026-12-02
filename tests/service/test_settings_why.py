"""Slice settings-why: I switch my AI's reading of my why on or off in Settings and it applies at once; no AI or agent can switch it (Story 4.4/4.5, step 12).
Written by the tester; the builder never edits tests/.

Spec wording tested:
    7.5 Settings: "`ai_reads_why` (default true, A-19, A-24) ... one record, unique by key; every change appends a `changed` event on it".
    8.2 `set_settings`: "fields" -> "settings; a day-start or time-zone change becomes `pending_*` from the next day start" (surfaces W and C, no M).
    AD-7 and Appendix C B3: an agent is a caller whose via is `ai:*` or whose actor is `agent:*`; the privacy choice is the person's.
    Node check: "set_settings from the page with ai_reads_why stores it at once with one changed event and no pending_* key; the same call from an agent on the command line
    (ctx.via agent) is refused; day_start and time_zone stay pending as before".

Names (derived): `POST /api/ops/set_settings {ai_reads_why: true|false, idempotency_key}`, alone or together with `day_start`/`time_zone`; a non-boolean is 422 `invalid`.
An agent is refused (HTTP 409, nothing written) whichever door it uses; the rule id is the builder's. The existing day-start and time-zone tests (test_day_settings.py) stay as they are.
"""

import pytest
from support_connector_serve import call_json, connect, live_app, make_store, run_client
from support_readiness_and_acknowledge import AGENT
from support_record_and_patch import NOW_MON, ORIGIN, TZ, FixedClock, counts, good, new_key, post

from conftest import day_grid, mod

CLOCK = FixedClock(2026, 11, 24, 15, 0, tzinfo=TZ)
MARKER = "WHY-MARKER-0f3a91"


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    mod("loader").load_grid(s, day_grid(), now=NOW_MON)
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK)


def settings(store):
    return store.query("MATCH (s:Settings {key: 'settings'}) RETURN properties(s) AS p")[0]["p"]


def settings_events(store):
    return store.query(
        "MATCH (e:Event)-[:ON]->(:Settings) WHERE e.op = 'set_settings' "
        "RETURN e.kind AS kind, e.actor AS actor, e.via AS via ORDER BY e.seq"
    )


def switch(c, value, **more):
    return post(c, "set_settings", {"ai_reads_why": value, "idempotency_key": new_key(), **more})


def refused(response):
    body = response.json()
    assert response.status_code in (409, 422), (response.status_code, response.text)
    assert body["ok"] is False and body["error"]["nothing_written"] is True, body
    assert body["error"]["rule"] not in ("no_such_operation", "an_unknown_field_is_refused"), (
        "the field does not exist yet"
    )
    return body["error"]


def as_agent(store, who, via, value=False, **more):
    return mod("ops.settings").set_settings(
        store, {"ai_reads_why": value, "idempotency_key": new_key(), **more}, actor=who, via=via, now=NOW_MON
    )


# ---------------------------------------------------------------- refusals first, each beside its allowed twin
@pytest.mark.parametrize("value", ["false", "yes", 0, 1, "", [], {}])
def test_a_value_that_is_not_true_or_false_is_refused_beside_both_booleans(page, store, value):
    before = counts(store)
    err = refused(switch(page, value))
    assert err["code"] == "invalid", err
    assert counts(store) == before and "ai_reads_why" not in settings(store)
    good(switch(page, False))
    good(switch(page, True))


def test_an_agent_on_the_command_line_cannot_switch_it_but_the_person_can(page, store):
    before = counts(store)
    err = refused(
        page.post("/api/ops/set_settings", json={"ai_reads_why": False, "idempotency_key": new_key()}, headers=AGENT)
    )
    assert err["code"] == "refused", err
    assert counts(store) == before and "ai_reads_why" not in settings(store)
    good(switch(page, False))
    assert settings(store)["ai_reads_why"] is False


@pytest.mark.parametrize("who, via", [("agent:helper", "cli"), ("agent:walker", "ai:c-test"), ("person", "ai:c-test")])
def test_no_agent_and_no_call_through_an_ai_can_switch_it_whatever_the_door(store, who, via):
    """B3: an agent is a caller whose via is `ai:*` or whose actor is `agent:*`. Even the person's own words relayed through an AI do not switch the privacy choice."""
    before = counts(store)
    with pytest.raises(mod("ops").OpError) as raised:
        as_agent(store, who, via)
    assert raised.value.rule != "an_unknown_field_is_refused", "the field does not exist yet"
    assert counts(store) == before and "ai_reads_why" not in settings(store)
    mod("ops.settings").set_settings(  # twin: the person on the command line may (8.2: W and C)
        store, {"ai_reads_why": False, "idempotency_key": new_key()}, actor="person", via="cli", now=NOW_MON
    )
    assert settings(store)["ai_reads_why"] is False


def test_an_agent_cannot_slip_the_switch_in_beside_a_day_start(page, store):
    before = counts(store)
    refused(
        page.post(
            "/api/ops/set_settings",
            json={"ai_reads_why": False, "day_start": "05:00", "idempotency_key": new_key()},
            headers=AGENT,
        )
    )
    assert counts(store) == before and "pending_day_start" not in settings(store)


def test_the_connector_has_no_set_settings_tool(tmp_path):
    """guard, green today and to stay green: 8.2 gives `set_settings` W and C, no M."""
    s = make_store(tmp_path / "c")
    token, _ = connect(s)
    live = live_app(s)
    try:
        names = [t.name for t in run_client(live, token, lambda c: c.list_tools())]
    finally:
        live.stop()
        s.close()
    assert "read_settings" in names and "set_settings" not in names, names


# ---------------------------------------------------------------- the person's switch applies at once
def test_switching_it_off_and_on_stores_it_at_once_with_one_changed_event_and_no_pending_key(page, store):
    assert "ai_reads_why" not in settings(store)  # absent means true (7.5)
    before = counts(store)
    body = good(switch(page, False))
    assert [e["kind"] for e in body["events"]] == ["changed"] and counts(store) == (before[0] + 1, before[1] + 1)
    s = settings(store)
    assert s["ai_reads_why"] is False
    assert not [k for k in s if k.startswith("pending_")], s
    assert [(e["kind"], e["actor"], e["via"]) for e in settings_events(store)] == [("changed", "person", "web")]
    good(switch(page, True))
    assert settings(store)["ai_reads_why"] is True and len(settings_events(store)) == 2


def test_switching_it_to_the_value_it_has_writes_nothing(page, store):
    good(switch(page, False))
    before = counts(store)
    assert good(switch(page, False))["events"] == [] and counts(store) == before


def test_the_switch_is_read_back_by_the_connectors_settings_read_at_once(tmp_path):
    s = make_store(tmp_path / "r")
    token, _ = connect(s)
    live = live_app(s)
    try:
        assert call_json(live, token, "read_settings")["settings"].get("ai_reads_why", True) is True
        mod("ops.settings").set_settings(
            s, {"ai_reads_why": False, "idempotency_key": new_key()}, actor="person", via="web", now=NOW_MON
        )
        assert call_json(live, token, "read_settings")["settings"]["ai_reads_why"] is False
    finally:
        live.stop()
        s.close()


def test_day_start_and_time_zone_stay_pending_while_the_switch_applies_at_once(page, store):
    body = good(switch(page, False, day_start="05:00", time_zone="Europe/Lisbon"))
    assert len(body["events"]) == 1, "one call, one event"
    s = settings(store)
    assert s["ai_reads_why"] is False
    assert s["day_start"] == "04:00" and s["time_zone"] == "Europe/Paris"  # in force, unchanged
    assert (s["pending_day_start"], s["pending_time_zone"]) == ("05:00", "Europe/Lisbon")
    assert str(s["pending_from_day"])[:10] == "2026-11-25"
