"""Slice 12a2, the service half: the switch `Let connected AIs read my why and my look back` is written by the one Settings write, at once. Written by the
tester; the builder never edits tests/. The screen is tests/browser/test_connect_ai_app.py.

Names the tests expect (derived: the plan names the switch and its filter, not the write; the one write the page already has for Settings is `set_settings`):
    POST /api/ops/set_settings {ai_reads_why: true|false, idempotency_key}  the success of 8.1, HTTP 200. It stores `Settings.ai_reads_why` AT ONCE (a day
        start or a time zone is pending until the next day; a privacy choice is not: there is no `pending_ai_reads_why`), writes ONE `changed` event on
        Settings whose op is `set_settings`, and changes nothing else. A value that is not a boolean is HTTP 422 `invalid` and writes nothing. A call that
        names only `ai_reads_why` does not touch the day start or the time zone; a call that names only those does not touch `ai_reads_why`.
    The filter of Story 4.5 reads `Settings.ai_reads_why` on every AI read (`view.ai_filter`), so the next read after the write already follows it:
    `read_session_script` for an AI reports `ai_reads_why` as stored.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_record_and_patch import ORIGIN, good, new_key, post
from support_setup_drafts_and_tools import connect_who, loaded_store, settings_events

from conftest import mod

NOW = datetime(2026, 12, 7, 10, 0, tzinfo=ZoneInfo("Europe/Paris"))


@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def app(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=lambda: NOW)


def stored(store):
    return store.query("MATCH (s:Settings {key:'settings'}) RETURN properties(s) AS p")[0]["p"]


def events(store):
    return len(settings_events(store, "set_settings"))


def test_a_new_store_has_the_switch_on_and_off_is_stored_at_once(app, store):
    assert stored(store).get("ai_reads_why") in (None, True), "unset means on"
    before = events(store)
    out = good(post(app, "set_settings", {"ai_reads_why": False, "idempotency_key": new_key()}))
    assert out["result"]["changed"] is True
    after = stored(store)
    assert after["ai_reads_why"] is False
    assert not any(k.startswith("pending_") for k in after), "a privacy choice never waits for the next day"
    assert events(store) == before + 1


def test_the_next_ai_read_follows_the_switch_at_once(app, store):
    who = connect_who(store, "ChatGPT")

    def reported():
        return mod("ops.setup_read").read_session_script(store, session="centre", scope=None, now=NOW, **who.kw)[
            "ai_reads_why"
        ]

    assert reported() is True
    good(post(app, "set_settings", {"ai_reads_why": False, "idempotency_key": new_key()}))
    assert reported() is False
    good(post(app, "set_settings", {"ai_reads_why": True, "idempotency_key": new_key()}))
    assert reported() is True


def test_turning_it_on_again_is_one_event_and_a_repeat_changes_nothing(app, store):
    good(post(app, "set_settings", {"ai_reads_why": False, "idempotency_key": new_key()}))
    before = events(store)
    again = good(post(app, "set_settings", {"ai_reads_why": False, "idempotency_key": new_key()}))
    assert again["result"]["changed"] is False and events(store) == before, "off while off writes nothing"
    good(post(app, "set_settings", {"ai_reads_why": True, "idempotency_key": new_key()}))
    assert stored(store)["ai_reads_why"] is True and events(store) == before + 1


@pytest.mark.parametrize("value", ["no", 0, None, "false"])
def test_a_value_that_is_not_a_boolean_is_refused_and_writes_nothing(app, store, value):
    before = events(store)
    response = post(app, "set_settings", {"ai_reads_why": value, "idempotency_key": new_key()})
    assert response.status_code == 422, (response.status_code, response.text)
    assert response.json()["ok"] is False and response.json()["error"]["code"] == "invalid"
    assert response.json()["error"]["rule"] != "an_unknown_field_is_refused", (
        "the field is known; it is the value that is refused"
    )
    assert response.json()["error"]["field"] == "ai_reads_why"
    assert stored(store).get("ai_reads_why") in (None, True) and events(store) == before


def test_the_two_kinds_of_setting_do_not_touch_each_other(app, store):
    good(post(app, "set_settings", {"ai_reads_why": False, "idempotency_key": new_key()}))
    good(post(app, "set_settings", {"day_start": "05:00", "idempotency_key": new_key()}))
    after = stored(store)
    assert after["ai_reads_why"] is False, "a day start change leaves the privacy choice alone"
    assert after["pending_day_start"] == "05:00", "and the day start still waits for tomorrow"
    good(post(app, "set_settings", {"ai_reads_why": True, "idempotency_key": new_key()}))
    again = stored(store)
    assert again["pending_day_start"] == "05:00" and again["ai_reads_why"] is True
