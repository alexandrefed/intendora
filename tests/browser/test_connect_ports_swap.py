# ruff: noqa: F811  (the fixture `world` comes from another test file's screen and is used by name)
"""The old page's `Connected AIs` tests, ported to the shell at `/` (Menu, then Settings). BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_connect_ports_swap.py

Ported from the retired `test_connections_browser_12a.py` (an AI's name is text; two AIs waiting; a refused key shows the server's words; one address when the
sign-in is off; the keys at 390 px), `test_connections_refresh_fixreh1.py` (the sentence that says to refresh the connector's tools after `Approve`, all five
tests) and `test_page_fixes_browser_fixpage2.py` (the times in en-GB with the 24-hour clock; the `datetime` attribute keeps the stored stamp). The shell holds
the screen in Settings: an AI that waits is `[data-connection="<id>"]` with `<name> wants to connect`, `Approve` and `Approve, read only`; the sentence
after `Approve` is the screen's status line. The service and the helpers are those of `test_connect_ai_app.py`, which stays.
"""

import re
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from support_setup_app import BROWSER, PHONE, blank, squash
from test_connect_ai_app import (  # noqa: F401  (the service and the helpers of the screen's own tests)
    CHATGPT_CLIENT,
    NOW,
    ONCE,
    TOKEN,
    name_field,
    open_settings,
    row,
    stored,
    token_connection,
    tokens,
    waiting,
    world,
)

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

OTHER_CLIENT = "https://example.org/cimd/client.json"
ZONE = ZoneInfo("Europe/Lisbon")  # UTC+0 in December
WROTE = "2026-12-07T13:12:00+00:00"
SENTENCE = "Done. In {}, refresh this connector's tools so it can save your answers."


def waiting_other(store, name, subject):
    """An AI of another client than ChatGPT, waiting for approval."""
    provider = mod("ops.connections").provider_for(OTHER_CLIENT, name)
    with patch.object(mod("signin"), "PAIRING_APPROVES_WRITES", False):  # GR30: an old record, read-only and waiting
        return mod("ops.connections").ensure_oauth_connection(
            store, client_id=OTHER_CLIENT, subject=subject, name=name, provider=provider, now=NOW
        )


def screen_text(p):
    return squash(p.page.locator("body").inner_text())


# ---------------------------------------------------------------- an AI's name is text, never markup
def test_the_name_of_an_ai_is_shown_as_text_never_read_as_markup(world, pages):
    url, _store, _ = world(
        seed=lambda s: (waiting(s, '<b id="pwn">x</b>', subject="sub-3"), waiting(s, "ChatGPT", subject="sub-4"))
    )
    p = pages(url, path="/")
    open_settings(p)
    p.expect(p.page.get_by_text('<b id="pwn">x</b> wants to connect')).to_be_visible()
    p.expect(p.page.get_by_text("ChatGPT wants to connect")).to_be_visible()  # twin: a plain name reads the same way
    assert p.page.locator("#pwn").count() == 0
    assert p.console_errors == [], p.console_errors


# ---------------------------------------------------------------- two AIs waiting
def test_the_other_ai_still_waits_after_one_is_approved_and_none_waits_after_the_last(world, pages):
    url, store, seeded = world(
        seed=lambda s: (waiting(s, "ChatGPT"), waiting_other(s, "Claude Code", "sub-2")),
    )
    first, second = seeded
    p = pages(url, path="/")
    open_settings(p)
    p.expect(p.page.get_by_text("wants to connect")).to_have_count(2)
    p.tap(p.button("Approve", row(p, first["id"])))
    p.expect(p.page.get_by_text("ChatGPT wants to connect")).to_have_count(0)
    p.expect(p.page.get_by_text("Claude Code wants to connect")).to_have_count(1)  # the second still waits
    p.tap(p.button("Approve, read only", row(p, second["id"])))
    p.expect(p.page.get_by_text("wants to connect")).to_have_count(0)
    now = stored(store)
    assert (now["ChatGPT"]["read_only"], now["Claude Code"]["read_only"]) == (False, True), now
    assert p.console_errors == [], p.console_errors


# ---------------------------------------------------------------- a refused key shows the server's own words
def test_a_key_for_a_name_already_used_is_refused_with_the_servers_words_and_shows_no_token(world, pages):
    url, store, _ = world(seed=lambda s: token_connection(s, "walker"))
    p = pages(url, path="/")
    open_settings(p)
    name_field(p).fill("walker")  # the name of the one already there
    p.tap(p.button("Make a key"))
    p.expect(p.page.get_by_text("already has this name")).to_be_visible()
    assert tokens(p) == set() and set(stored(store)) == {"walker"}, "a refused name made nothing"
    name_field(p).fill("walker two")  # must-allow twin: a free name
    p.tap(p.button("Make a key"))
    p.expect(p.page.get_by_text(ONCE)).to_be_visible()
    assert set(stored(store)) == {"walker", "walker two"}
    other = [e for e in p.console_errors if not re.match(r"Failed to load resource.*\b4\d\d\b", e)]
    assert other == [], p.console_errors


# ---------------------------------------------------------------- the sign-in is off: one address
def test_with_the_sign_in_off_only_the_private_address_shows(world, pages):
    url, _store, _ = world(sign_in=False)
    p = pages(url, path="/")
    open_settings(p)
    text = screen_text(p)
    assert f"{url}/mcp" in text, text  # the twin: this one is always there
    assert "For ChatGPT" not in text and "connector.example.org" not in text, text
    assert p.console_errors == [], p.console_errors


# ---------------------------------------------------------------- 390 px: every key 44 by 44, nothing off the side
def test_at_390_every_key_is_at_least_44_by_44_and_nothing_runs_off_the_side(world, pages):
    long_name = "LongNameAI" * 4  # 40 characters, no space to break at

    def seed(s):
        return waiting(s, long_name, subject="sub-5"), token_connection(s, "Q" * 40)[0]

    url, _store, (w, t) = world(seed=seed)
    p = pages(url, size=PHONE, path="/")
    open_settings(p)
    p.expect(row(p, w["id"])).to_contain_text(long_name)
    p.tap(p.button("Disconnect", row(p, t["id"])))  # the question with its two keys is open too
    p.expect(p.page.get_by_text(f"Disconnect {'Q' * 40}?")).to_be_visible()
    buttons = p.page.locator("button:visible")
    count = buttons.count()
    assert count >= 7, (
        count
    )  # Approve, Approve read only, two tiles, Make a key, Disconnect, Keep: it could have failed
    small = []
    for i in range(count):
        box = buttons.nth(i).bounding_box()
        if box["height"] < 43.5 or box["width"] < 43.5:
            small.append((buttons.nth(i).inner_text(), box["width"], box["height"]))
    assert small == [], small
    assert p.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "no sideways scroll at 390"
    assert p.console_errors == [], p.console_errors


# ---------------------------------------------------------------- an empty store: Menu, then Settings opens `Connect your AI`
def test_on_an_empty_store_menu_then_settings_opens_connect_your_ai(service, pages):
    url, _store, _ = service(blank)
    p = pages(url, path="/")
    open_settings(p)
    p.expect(p.page.get_by_role("heading", name="Connect your AI")).to_be_visible()
    p.expect(name_field(p)).to_have_count(1)
    assert "None" not in p.page.locator("body").inner_text()
    assert p.console_errors == [], p.console_errors


# ---------------------------------------------------------------- after Approve: refresh the connector's tools in that AI
def test_approving_an_ai_tells_the_person_to_refresh_the_tools_in_that_ai(world, pages):
    url, _store, seeded = world(seed=lambda s: waiting(s))
    p = pages(url, path="/")
    open_settings(p)
    p.tap(p.button("Approve", row(p, seeded["id"])))
    p.expect(p.page.get_by_text(SENTENCE.format("ChatGPT"))).to_be_visible()
    assert screen_text(p).count("refresh") == 1, "said once, in one sentence"
    assert p.console_errors == [], p.console_errors


def test_the_sentence_names_the_ai_that_was_approved_not_always_chatgpt(world, pages):
    url, _store, seeded = world(seed=lambda s: waiting_other(s, "Claude Code", "sub-2"))
    p = pages(url, path="/")
    open_settings(p)
    p.tap(p.button("Approve", row(p, seeded["id"])))
    p.expect(p.page.get_by_text(SENTENCE.format("Claude Code"))).to_be_visible()
    assert "In ChatGPT" not in screen_text(p)


def test_approving_read_only_says_nothing_about_refreshing_the_tools(world, pages):
    """The twin of the first: a read-only AI gains no tool, so the sentence would be false."""
    url, store, seeded = world(seed=lambda s: waiting(s))
    p = pages(url, path="/")
    open_settings(p)
    p.tap(p.button("Approve, read only", row(p, seeded["id"])))
    p.expect(p.page.get_by_text("ChatGPT wants to connect")).to_have_count(0)
    assert stored(store)["ChatGPT"]["read_only"] is True  # the click landed before we read the page
    assert "refresh" not in screen_text(p).lower()


def test_nothing_says_to_refresh_before_any_approval(world, pages):
    url, _store, seeded = world(seed=lambda s: waiting(s))
    p = pages(url, path="/")
    open_settings(p)
    p.expect(row(p, seeded["id"])).to_contain_text("ChatGPT wants to connect")
    assert "refresh" not in screen_text(p).lower()


def test_the_name_in_the_sentence_is_text_never_markup(world, pages):
    url, _store, seeded = world(seed=lambda s: waiting(s, '<b id="pwn">x</b>', subject="sub-3"))
    p = pages(url, path="/")
    open_settings(p)
    p.tap(p.button("Approve", row(p, seeded["id"])))
    p.expect(p.page.get_by_text(SENTENCE.format('<b id="pwn">x</b>'))).to_be_visible()
    assert p.page.locator("#pwn").count() == 0


# ---------------------------------------------------------------- the times: en-GB, 24-hour clock; the attribute keeps the stored stamp
def en_gb(iso):
    d = datetime.fromisoformat(iso).astimezone(ZONE)
    return re.compile(rf"^{d.day} {d:%b}\.? {d.year},? {d:%H:%M}$")


def two_connected(store):
    ops = mod("ops.connections")
    walker = ops.connect_ai(store, {"name": "walker", "read_only": False}, actor="person", via="web", now=NOW)[
        "result"
    ]["connection"]
    quiet = ops.connect_ai(store, {"name": "quiet", "read_only": False}, actor="person", via="web", now=NOW)["result"][
        "connection"
    ]
    store.transaction(lambda tx: ops.mark_write(tx, walker["id"], WROTE))
    return walker, quiet


def test_the_connected_list_writes_connected_and_last_write_times_en_gb_with_the_24_hour_clock(world, pages):
    url, store, _ = world(seed=two_connected)
    p = pages(url, path="/")
    open_settings(p)
    by_name = {c["name"]: c for c in mod("ops.connections").list_connections(store)}
    assert by_name["walker"]["last_write_at"] == WROTE and not by_name["quiet"].get("last_write_at")
    mine = row(p, by_name["walker"]["id"])
    p.expect(mine.locator("time")).to_have_count(2)
    connected = mine.locator(f'time[datetime="{by_name["walker"]["created_at"]}"]')
    wrote = mine.locator(f'time[datetime="{WROTE}"]')  # the attribute keeps the stored ISO stamp
    p.expect(connected).to_have_count(1)
    p.expect(wrote).to_have_count(1)
    shown_connected, shown_wrote = connected.inner_text().strip(), wrote.inner_text().strip()
    assert en_gb(by_name["walker"]["created_at"]).match(shown_connected), shown_connected  # e.g. `7 Dec 2026, 10:00`
    assert en_gb(WROTE).match(shown_wrote), shown_wrote  # e.g. `7 Dec 2026, 13:12`: 13, not 1 PM
    for text in (shown_connected, shown_wrote):
        assert not re.search(r"\b[AP]M\b", text, re.I), text


def test_twin_a_connection_that_never_wrote_has_one_time_in_the_same_form(world, pages):
    url, store, _ = world(seed=two_connected)
    p = pages(url, path="/")
    open_settings(p)
    quiet = {c["name"]: c for c in mod("ops.connections").list_connections(store)}["quiet"]
    mine = row(p, quiet["id"])
    p.expect(mine.locator("time")).to_have_count(1)
    shown = mine.locator("time").inner_text().strip()
    assert en_gb(quiet["created_at"]).match(shown), shown
    assert mine.locator("time").get_attribute("datetime") == quiet["created_at"]
