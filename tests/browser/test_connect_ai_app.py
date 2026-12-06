"""Slice 12a2: `Connect your AI` in Settings of the `/app` shell, in the real look: `Read only` as tiles, the why switch as a tray with a sliding tile, a
key shown once. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_connect_ai_app.py tests/service/test_ai_reads_why_switch.py

Story 7.1, screen `lists-and-states.html` view 7. The hooks of the old page's screen (`test_connections_browser_12a.py`) carry over word for word, now on the
screen `Menu` then `Settings` opens (derived: the main menu is slice 7d's; `Menu` is a button, `Settings` a button, link or menu item in it):
    Connect your AI      a heading; the two addresses with their one line each; exactly one text field with an accessible name; the choice as two TILES
                         (buttons with aria-pressed) `Can save answers` (pressed by default) and `Read only`; `Make a key`; for a waiting AI
                         `[data-connection="<id>"]` with `<name> wants to connect`, the privacy sentence with the provider, `Approve` and `Approve, read only`;
                         each connection `[data-connection="<id>"]` with its name, `<time datetime>` stamps, `Read only` when it is, `Disconnect`
                         (asks `Disconnect <name>?` with `Disconnect` and `Keep`)
    the switch           role `switch`, named `Let connected AIs read my why and my look back`, aria-checked true on a new store; drawn as a tray (56 by 36 px,
                         DESIGN.md's `switch`) with ONE child tile `[data-tile]` that slides and changes colour (off: pale and low; on: green and higher);
                         tapping writes `set_settings {ai_reads_why}` at once: no Save key; the state survives a reload
One material (design skill): text fields are pits, tiles not checkboxes, no bare select, checkbox or radio, keys at least 44 px, no overflow.
The service half of the switch (the write itself) is tests/service/test_ai_reads_why_switch.py.
"""

import re
import socket
import threading
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from cryptography.fernet import Fernet
from support_polling import poll_until
from support_setup_app import BROWSER, DESKTOP, settings_of, squash

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

TZ = ZoneInfo("Europe/Lisbon")
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
CHATGPT_CLIENT = "https://chatgpt.com/oauth/client.json"
PUBLIC = "https://connector.example.org"
TOKEN = re.compile(r"itd_[A-Za-z0-9_-]{43}")
ONCE = "Copy this key now. It is shown only once."
PRIVATE_LINE = "For an AI on your own computer or phone, such as Claude Code."
PUBLIC_LINE = "For ChatGPT: add it in ChatGPT as a connector and sign in with GitHub."
SWITCH = "Let connected AIs read my why and my look back"


def privacy(provider):
    return (
        f"Everything this AI reads from Intendora, your why and your look back included, goes to {provider} under its terms. "
        f"What you say in the chat stays with {provider} too; Intendora keeps only what the AI sends through the connector."
    )


def sign_in_env(tmp_path):
    return {
        "INTENDORA_PUBLIC_BASE_URL": PUBLIC,
        "INTENDORA_OWNER_GITHUB_ID": "4242",
        "INTENDORA_OAUTH_STATE_DIR": str(tmp_path / "oauth-state"),
        "INTENDORA_GITHUB_CLIENT_ID": "fake-client-id-0001",
        "INTENDORA_GITHUB_CLIENT_SECRET": "fake-client-secret-not-real-7f3a",
        "INTENDORA_JWT_SIGNING_KEY": "fake-jwt-signing-key-not-real-" + "x" * 40,
        "INTENDORA_STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    }


SEVEN = tuple(sign_in_env(Path("/nonexistent")))


def waiting(store, name="ChatGPT", subject="sub-1"):
    provider = mod("ops.connections").provider_for(CHATGPT_CLIENT, name)
    with patch.object(mod("signin"), "PAIRING_APPROVES_WRITES", False):  # GR30: an old record, read-only and waiting
        return mod("ops.connections").ensure_oauth_connection(
            store, client_id=CHATGPT_CLIENT, subject=subject, name=name, provider=provider, now=NOW
        )


def token_connection(store, name, read_only=False):
    out = mod("ops.connections").connect_ai(
        store, {"name": name, "read_only": read_only}, actor="person", via="web", now=NOW
    )["result"]
    return out["connection"], out["token"]


def stored(store):
    return {c["name"]: c for c in mod("ops.connections").list_connections(store)}


@pytest.fixture
def world(tmp_path, monkeypatch, demo):
    """`make(sign_in=True, seed=None)` -> (url, store, seeded): the demo grid, with sign-in settings so both addresses show; `seed(store)` runs first."""
    uvicorn = pytest.importorskip("uvicorn")
    started = []

    def make(sign_in=True, seed=None):
        for name in SEVEN:
            monkeypatch.delenv(name, raising=False)
        if sign_in:
            for name, value in sign_in_env(tmp_path).items():
                monkeypatch.setenv(name, value)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        store = mod("store").open_store(str(tmp_path / f"store-{len(started)}"))
        mod("loader").load_grid(store, demo, now=NOW)
        mod("schema").ensure(store)
        seeded = seed(store) if seed else None
        app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: NOW)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
        thread.start()
        poll_until(lambda: server.started, 15)
        assert server.started, "the service did not start"
        started.append((server, thread, store))
        return url, store, seeded

    yield make
    for server, thread, store in started:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


def role_named(p, name):
    page = p.page
    return (
        page.get_by_role("button", name=name, exact=True)
        .or_(page.get_by_role("link", name=name, exact=True))
        .or_(page.get_by_role("menuitem", name=name, exact=True))
    )


def open_settings(p):
    p.tap(p.button("Menu"))
    p.tap(role_named(p, "Settings"))
    p.expect(p.page.get_by_role("heading", name="Connect your AI")).to_be_visible()


def row(p, connection_id):
    return p.page.locator(f'[data-connection="{connection_id}"]')


def tokens(p):
    found = set(TOKEN.findall(p.page.content())) | set(TOKEN.findall(p.page.locator("body").inner_text()))
    for value in p.page.evaluate(
        "() => [...document.querySelectorAll('input,textarea')].map(e => e.value).concat(Object.values(localStorage), Object.values(sessionStorage), [document.cookie])"
    ):
        found |= set(TOKEN.findall(value or ""))
    return found


def name_field(p):
    # The AI's name field by its accessible name: the Settings screen also holds other fields (day start, routine pits), so a bare textbox count is not this section's.
    return p.page.get_by_role("textbox", name="Name of the AI")


def connect_box(p):
    """The `Connect your AI` section alone (the innermost block holding its heading), so whole-screen counts of other controls do not reach it."""
    return p.page.locator("section, div").filter(has=p.page.get_by_role("heading", name="Connect your AI")).last


# ================================================================ the screen and its one material
def test_connect_your_ai_opens_from_the_menu_with_both_addresses_one_field_and_a_pit(world, pages):
    url, _store, _ = world()
    p = pages(url)
    open_settings(p)
    text = squash(p.page.locator("body").inner_text())
    assert f"{url}/mcp" in text and PRIVATE_LINE in text, "the private address with the line saying who it is for"
    assert f"{PUBLIC}/mcp" in text and PUBLIC_LINE in text, "the public address with its line"
    p.expect(name_field(p)).to_have_count(1)
    p.expect(name_field(p)).to_have_accessible_name(re.compile(r"\S"))
    look = name_field(p).evaluate(
        "e => { const c = getComputedStyle(e); return {size: parseFloat(c.fontSize), shadow: c.boxShadow}; }"
    )
    assert look["size"] >= 16 and "inset" in look["shadow"], ("a pit at 16 px or more", look)
    assert (
        connect_box(p).locator('select:visible, input[type="checkbox"]:visible, input[type="radio"]:visible').count()
        == 0
    )
    heights = p.page.locator("button:visible").evaluate_all("(els) => els.map(e => e.getBoundingClientRect().height)")
    assert all(h >= 44 for h in heights), heights
    assert p.page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    assert p.console_errors == [], p.console_errors


def test_read_only_is_a_choice_of_two_tiles_and_the_chosen_one_is_raised(world, pages):
    url, _store, _ = world()
    p = pages(url)
    open_settings(p)
    save, read = p.button("Can save answers"), p.button("Read only")
    p.expect(save).to_have_attribute("aria-pressed", "true")
    p.expect(read).to_have_attribute("aria-pressed", "false")
    flush = read.evaluate("e => getComputedStyle(e).boxShadow")
    raised = save.evaluate("e => getComputedStyle(e).boxShadow")
    assert raised != flush, ("the chosen tile is raised, the other flush", raised, flush)
    p.tap(read)
    p.expect(read).to_have_attribute("aria-pressed", "true")
    p.expect(save).to_have_attribute("aria-pressed", "false")
    # The raise moves with the design's motion: wait until it has reached the raised shadow and no animation runs on it.
    p.page.wait_for_function(
        "([e, want]) => getComputedStyle(e).boxShadow === want && e.getAnimations({subtree: true}).length === 0",
        arg=[read.element_handle(), raised],
    )
    assert read.evaluate("e => getComputedStyle(e).boxShadow") == raised, "the raise moved with the choice"
    p.tap(save)
    p.expect(save).to_have_attribute("aria-pressed", "true")  # it can be changed back before a key is made
    assert p.console_errors == [], p.console_errors


# ================================================================ a private key: once
@pytest.mark.parametrize("choice,read_only", [("Can save answers", False), ("Read only", True)])
def test_approving_a_private_ai_shows_its_key_once_and_never_again(world, pages, choice, read_only):
    url, store, _ = world()
    p = pages(url)
    open_settings(p)
    name_field(p).fill("walker")
    p.tap(p.button(choice))
    p.tap(p.button("Make a key"))
    p.expect(p.page.get_by_text(ONCE)).to_be_visible()
    found = tokens(p)
    assert len(found) == 1, found
    (token,) = found
    made = mod("ops.connections").connection_for_token(store, token)
    assert made is not None and made["name"] == "walker" and made["read_only"] is read_only, made
    (sent,) = p.writes("connect_ai")
    assert (
        sent["name"] == "walker" and bool(sent.get("read_only", False)) is read_only and sent.get("idempotency_key")
    ), sent
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    open_settings(p)
    p.expect(row(p, made["id"])).to_contain_text("walker")
    assert tokens(p) == set(), "a reload never shows the key again"
    assert ONCE not in p.text()
    assert p.console_errors == [], p.console_errors


def test_a_key_is_refused_for_an_empty_name_and_shows_no_token(world, pages):
    url, store, _ = world()
    p = pages(url)
    open_settings(p)
    p.tap(p.button("Make a key"))
    p.expect(p.page.get_by_text("1 to 40 characters")).to_be_visible()
    assert tokens(p) == set() and stored(store) == {}
    name_field(p).fill("walker")  # must-allow twin: a name
    p.tap(p.button("Make a key"))
    p.expect(p.page.get_by_text(ONCE)).to_be_visible()
    other = [e for e in p.console_errors if not re.match(r"Failed to load resource.*\b4\d\d\b", e)]
    assert other == [], p.console_errors


# ================================================================ an AI that waits, and the connected ones
@pytest.mark.parametrize("label,read_only", [("Approve", False), ("Approve, read only", True)])
def test_a_signed_in_ai_waits_with_its_name_and_the_privacy_sentence_until_approved(world, pages, label, read_only):
    url, store, seeded = world(seed=lambda s: waiting(s))
    p = pages(url)
    open_settings(p)
    block = row(p, seeded["id"])
    p.expect(block).to_contain_text("ChatGPT wants to connect")
    assert privacy("OpenAI") in squash(block.inner_text()), block.inner_text()
    p.tap(p.button(label, block))
    p.expect(p.page.get_by_text("ChatGPT wants to connect")).to_have_count(0)
    after = stored(store)["ChatGPT"]
    assert after["approved_at"] and after["read_only"] is read_only and after["waiting_for_approval"] is False, after
    (sent,) = p.writes("approve_connection")
    assert (
        sent["connection_id"] == seeded["id"]
        and bool(sent.get("read_only", False)) is read_only
        and sent.get("idempotency_key")
    ), sent
    assert p.console_errors == [], p.console_errors


def test_an_ai_that_is_already_approved_is_not_offered_approval_again(world, pages):
    url, _store, seeded = world(seed=lambda s: token_connection(s, "walker"))
    walker, _token = seeded
    p = pages(url)
    open_settings(p)
    p.expect(row(p, walker["id"])).to_contain_text("walker")
    assert p.button("Approve").count() == 0 and p.button("Approve, read only").count() == 0
    assert p.page.locator("time").count() >= 1, "when it was connected"


def test_disconnect_asks_first_and_keep_changes_nothing_while_disconnect_ends_that_one_ai(world, pages):
    url, store, seeded = world(seed=lambda s: (token_connection(s, "walker"), token_connection(s, "second")))
    (walker, token), (second, second_token) = seeded
    p = pages(url)
    open_settings(p)
    p.tap(p.button("Disconnect", row(p, walker["id"])))
    p.expect(p.page.get_by_text("Disconnect walker?")).to_be_visible()
    p.tap(p.button("Keep"))
    assert p.writes("revoke_ai") == [] and not stored(store)["walker"].get("revoked_at"), "asking is not disconnecting"
    p.tap(p.button("Disconnect", row(p, walker["id"])))
    p.tap(p.page.get_by_role("button", name="Disconnect", exact=True).last)
    p.expect(p.button("Disconnect", row(p, walker["id"]))).to_have_count(0)
    assert stored(store)["walker"]["revoked_at"] and not stored(store)["second"].get("revoked_at")
    assert mod("ops.connections").connection_for_token(store, token) is None
    assert mod("ops.connections").connection_for_token(store, second_token) is not None
    (sent,) = p.writes("revoke_ai")
    assert sent["connection_id"] == walker["id"] and sent.get("idempotency_key")
    assert p.console_errors == [], p.console_errors


# ================================================================ the why switch, a tray with a sliding tile
def test_the_switch_is_on_in_a_new_store_and_drawn_as_a_tray_with_a_tile(world, pages):
    url, store, _ = world()
    assert settings_of(store).get("ai_reads_why") in (None, True)
    p = pages(url)
    open_settings(p)
    switch = p.page.get_by_role("switch", name=SWITCH)
    p.expect(switch).to_have_count(1)
    p.expect(switch).to_have_attribute("aria-checked", "true")
    box_ = switch.bounding_box()
    assert 53 <= box_["width"] <= 59 and 33 <= box_["height"] <= 40, ("DESIGN.md's switch is 56 by 36", box_)
    assert switch.locator("[data-tile]").count() == 1, "one tile in the tray"
    assert connect_box(p).locator('input[type="checkbox"]:visible').count() == 0, "a switch, not a checkbox"
    assert p.console_errors == [], p.console_errors


def test_turning_it_off_slides_the_tile_and_applies_the_filter_at_once_without_a_save_key(world, pages):
    url, store, _ = world()
    p = pages(url)
    open_settings(p)
    switch = p.page.get_by_role("switch", name=SWITCH)
    tile = switch.locator("[data-tile]")
    on = tile.evaluate(
        "e => { const r = e.getBoundingClientRect(), t = e.parentElement.getBoundingClientRect(); return {x: r.x + r.width / 2 - t.x, y: r.y - t.y, bg: getComputedStyle(e).backgroundColor}; }"
    )
    p.tap(switch)
    p.expect(switch).to_have_attribute("aria-checked", "false")
    poll_until(lambda: settings_of(store).get("ai_reads_why") is False, 5, 0.1)
    assert settings_of(store)["ai_reads_why"] is False, "the filter applies at once: the store already says off"
    # Positions are read inside the tray (tapping may scroll the page). The tile slides (the design's motion): wait for the slide's own end, never a fixed sample. Under load the transition can
    # start late, so wait until the tile has taken its off colour and no animation runs on it any more.
    on_bg = on["bg"]
    p.page.wait_for_function(
        "([e, onBg]) => getComputedStyle(e).backgroundColor !== onBg && e.getAnimations({subtree: true}).length === 0",
        arg=[tile.element_handle(), on_bg],
    )
    off = tile.evaluate(
        "e => { const r = e.getBoundingClientRect(), t = e.parentElement.getBoundingClientRect(); return {x: r.x + r.width / 2 - t.x, y: r.y - t.y, bg: getComputedStyle(e).backgroundColor}; }"
    )
    assert abs(off["x"] - on["x"]) >= 14, ("the tile slid", on, off)
    assert off["y"] >= on["y"], ("off is low in the tray, on stands higher", on, off)
    assert off["bg"] != on["bg"], ("pale when off, green when on", on, off)
    (sent,) = p.writes("set_settings")
    assert sent["ai_reads_why"] is False and sent.get("idempotency_key"), sent
    assert p.button("Save").count() == 0 and p.button("Save settings").count() == 0, "no Save key"
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    open_settings(p)
    p.expect(p.page.get_by_role("switch", name=SWITCH)).to_have_attribute("aria-checked", "false")
    p.tap(p.page.get_by_role("switch", name=SWITCH))
    p.expect(p.page.get_by_role("switch", name=SWITCH)).to_have_attribute("aria-checked", "true")
    poll_until(lambda: settings_of(store).get("ai_reads_why") is True, 5, 0.1)
    assert settings_of(store)["ai_reads_why"] is True
    assert p.console_errors == [], p.console_errors


def test_the_screen_fits_a_desktop(world, pages):
    url, _store, _ = world()
    p = pages(url, size=DESKTOP)
    open_settings(p)
    assert p.page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    p.expect(p.page.get_by_role("switch", name=SWITCH)).to_be_visible()
    assert p.console_errors == [], p.console_errors
