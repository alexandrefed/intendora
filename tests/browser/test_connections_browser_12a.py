"""Slice 12a: connected AIs on the plain page, in a real browser at 390 by 844 and 1280 by 800. BROWSER TEST MACHINE ONLY. Written by the
tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run on the browser test machine:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_connections_browser_12a.py

Pins acceptance checks 3, 4 and 5 (all but the History link) and 11 (its disconnect half). The service runs `create_app` over a store with
connections seeded through the operations' own functions (a waiting `oauth` one by `ensure_oauth_connection`, private-token ones by
`connect_ai`), under uvicorn in a thread on a free port; every write is read back from the store, not from the page.

What the builder must implement (the words are the plan's; the hooks marked "derived" are the tester's, because the plan gives none):
    #ai-waiting          banner inside #modules, hidden unless an AI waits; one `[data-connection="<id>"]` block per waiting AI holding
                         `<name> wants to connect`, the privacy sentence with the provider filled, and the buttons `Approve` and
                         `Approve, read only` (exact names; both call approve_connection with read_only false / true)
    #connections         section inside #modules; `Connect your AI` (a heading, or a button that opens the form: the tests tap it when the
                         form is not shown), exactly one text field with an accessible name, the choice as two buttons `Can save answers`
                         (the default) and `Read only`, the button `Make a key`, the two addresses with their lines
    each connection      an element `[data-connection="<id>"]` in #connections (derived) with its name, a `<time datetime="<ISO stamp>">`
                         for when it was connected and a second one for when it last wrote (derived; none while it never wrote), the text
                         `Read only` when it is, and a button `Disconnect`; a disconnected AI is offered no `Disconnect` again (derived)
    Disconnect           asks `Disconnect <name>?` with buttons `Disconnect` and `Keep`; only the second `Disconnect` calls revoke_ai
    Make a key           shows `itd_...` once with `Copy this key now. It is shown only once.` and `<origin>/mcp`; a refusal of the server
                         (an empty name, a name already used) is shown in its own words (derived); no token in storage or after a reload
    no module button carries `data-action` (derived: slice 3f's empty store offers nothing to act on); no text of the module contains `None`
    every write sends `idempotency_key` in its body
"""

import os
import re
import socket
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from cryptography.fernet import Fernet
from conftest import mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

TZ = ZoneInfo("Europe/Lisbon")
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
WROTE = "2026-12-07T10:05:00+00:00"
PHONE, DESKTOP = (390, 844), (1280, 800)
CHATGPT_CLIENT = "https://chatgpt.com/oauth/client.json"
OTHER_CLIENT = "https://example.org/cimd/client.json"
PUBLIC = "https://connector.example.org"
TOKEN = re.compile(r"itd_[A-Za-z0-9_-]{43}")
EMPTY_SENTENCE = "Your grid is empty. It fills after your goal-setting session."
ONCE = "Copy this key now. It is shown only once."
PRIVATE_LINE = "For an AI on your own computer or phone, such as Claude Code."
PUBLIC_LINE = "For ChatGPT: add it in ChatGPT as a connector and sign in with GitHub."


def privacy(provider):
    return (
        f"Everything this AI reads from Intendora, your why and your look back included, goes to {provider} under its terms. "
        f"What you say in the chat stays with {provider} too; Intendora keeps only what the AI sends through the connector."
    )


def squash(text):
    return " ".join(text.split())


# ---------------------------------------------------------------- the service
def sign_in_env(tmp_path):
    return {
        "INTENDORA_PUBLIC_BASE_URL": PUBLIC,
        "INTENDORA_OWNER_GITHUB_ID": "4242",
        "INTENDORA_OAUTH_STATE_DIR": str(tmp_path / "oauth-state"),
        "INTENDORA_GITHUB_CLIENT_ID": "fake-client-id-0001",
        "INTENDORA_GITHUB_CLIENT_SECRET": "fake-client-secret-DO-NOT-LEAK-7f3a",
        "INTENDORA_JWT_SIGNING_KEY": "fake-jwt-signing-key-DO-NOT-LEAK-" + "x" * 40,
        "INTENDORA_STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    }


SEVEN = tuple(sign_in_env(__import__("pathlib").Path("/nonexistent")))


def waiting(store, name="ChatGPT", client=CHATGPT_CLIENT, subject="sub-1", provider=None):
    provider = provider or mod("ops.connections").provider_for(client, name)
    return mod("ops.connections").ensure_oauth_connection(
        store, client_id=client, subject=subject, name=name, provider=provider, now=NOW
    )


def token_connection(store, name, read_only=False):
    out = mod("ops.connections").connect_ai(
        store, {"name": name, "read_only": read_only}, actor="person", via="web", now=NOW
    )["result"]
    return out["connection"], out["token"]


def disconnect(store, connection_id):
    mod("ops.connections").revoke_ai(store, {"connection_id": connection_id}, actor="person", via="web", now=NOW)


def stored(store):
    """Every connection as the store holds it, by name."""
    return {c["name"]: c for c in mod("ops.connections").list_connections(store)}


@pytest.fixture
def service(tmp_path, monkeypatch, demo):
    """`make(sign_in=False, grid=True, seed=None)` -> (url, store, seeded); `seed(store)` runs before the first request."""
    uvicorn = pytest.importorskip("uvicorn")
    started = []

    def make(sign_in=False, grid=True, seed=None):
        for name in SEVEN:
            monkeypatch.delenv(name, raising=False)
        if sign_in:
            for name, value in sign_in_env(tmp_path).items():
                monkeypatch.setenv(name, value)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        store = mod("store").open_store(str(tmp_path / f"store-{len(started)}"))
        if grid:
            mod("loader").load_grid(store, demo, now=NOW)
        else:
            mod("schema").ensure(store)
        mod("schema").ensure(store)  # the constraints of the connection slices
        seeded = seed(store) if seed else None
        app = mod("web.app").create_app(store, allowed_origins=[url], clock=lambda: NOW)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
        thread.start()
        deadline = time.time() + 15
        while not server.started and time.time() < deadline:
            time.sleep(0.05)
        assert server.started, "the service did not start"
        started.append((server, thread, store))
        return url, store, seeded

    yield make
    for server, thread, store in started:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


# ---------------------------------------------------------------- the page
class Page:
    """A page that records every request (method, path, body), console error and page error from before its first load."""

    def __init__(self, sync_api, url, size):
        self.pw = sync_api.sync_playwright().start()
        self.browser = self.pw.chromium.launch()
        context = self.browser.new_context(
            viewport={"width": size[0], "height": size[1]}, has_touch=True, is_mobile=size == PHONE
        )
        self.page = context.new_page()
        self.page.set_default_timeout(10000)
        self.expect = sync_api.expect
        self.requests, self.console_errors = [], []
        self.page.on(
            "request", lambda r: self.requests.append((r.method, r.url.split("?")[0].removeprefix(url), r.post_data))
        )
        self.page.on("console", lambda m: self.console_errors.append(m.text) if m.type == "error" else None)
        self.page.on("pageerror", lambda e: self.console_errors.append(str(e)))
        self.url = url
        self.page.goto(url + "/")
        self.page.wait_for_load_state("networkidle")

    def close(self):
        self.browser.close()
        self.pw.stop()

    def writes(self, operation):
        import json

        return [json.loads(b) for m, p, b in self.requests if m == "POST" and p == f"/api/ops/{operation}"]

    def reads(self, path):
        return [1 for m, p, _b in self.requests if m == "GET" and p == path]

    @property
    def banner(self):
        return self.page.locator("#ai-waiting")

    @property
    def box(self):
        return self.page.locator("#connections")

    def row(self, connection_id):
        return self.page.locator(f'#connections [data-connection="{connection_id}"]')

    def waiting_block(self, connection_id):
        return self.page.locator(f'#ai-waiting [data-connection="{connection_id}"]')

    def open_form(self):
        """`Connect your AI` shows its form: at once, or after a tap on it when it is a button."""
        name = self.box.get_by_role("textbox")
        if not name.first.is_visible():
            self.box.get_by_role("button", name="Connect your AI", exact=True).click()
        self.expect(name).to_have_count(1)
        self.expect(name).to_be_visible()
        return name

    def button(self, scope, name):
        return scope.get_by_role("button", name=name, exact=True)

    def token_anywhere(self):
        """Every `itd_` token the page holds: in its text, its markup, a field's value or any storage."""
        found = set(TOKEN.findall(self.page.content()))
        found |= set(TOKEN.findall(self.page.locator("body").inner_text()))
        values = self.page.evaluate(
            "() => [...document.querySelectorAll('input,textarea')].map(e => e.value)"
            ".concat(Object.values(localStorage), Object.values(sessionStorage), [document.cookie])"
        )
        for v in values:
            found |= set(TOKEN.findall(v or ""))
        return found


@pytest.fixture(params=[PHONE, DESKTOP], ids=["390x844", "1280x800"])
def size(request):
    return request.param


@pytest.fixture
def pages():
    sync_api = pytest.importorskip("playwright.sync_api")
    made = []

    def open_page(url, size=PHONE):
        p = Page(sync_api, url, size)
        made.append(p)
        return p

    yield open_page
    for p in made:
        p.close()


def no_module_button_carries_data_action(p):
    assert p.page.locator("#ai-waiting button[data-action], #connections button[data-action]").count() == 0


# ================================================================ the AI that waits (checks 3 and 4)
def test_an_ai_waiting_is_shown_with_its_name_the_privacy_sentence_and_both_choices(service, pages, size):
    url, store, seeded = service(
        seed=lambda s: (waiting(s), token_connection(s, "walker")[0], waiting(s, "Old AI", subject="sub-9"))
    )
    chatgpt, walker, old = seeded
    disconnect(store, old["id"])  # a disconnected one that never got approved is not waiting any more
    p = pages(url, size)
    p.expect(p.banner).to_be_visible()
    block = p.waiting_block(chatgpt["id"])
    p.expect(block).to_have_count(1)
    p.expect(block).to_contain_text("ChatGPT wants to connect")
    assert privacy("OpenAI") in squash(block.inner_text()), block.inner_text()
    p.expect(p.button(block, "Approve")).to_have_count(1)
    p.expect(p.button(block, "Approve, read only")).to_have_count(1)
    assert p.banner.locator("[data-connection]").count() == 1, (
        "only the one that waits"
    )  # must-refuse: a token AI, a disconnected AI
    assert "walker" not in p.banner.inner_text() and "Old AI" not in p.banner.inner_text()
    no_module_button_carries_data_action(p)
    assert p.console_errors == [], p.console_errors


def test_the_privacy_sentence_names_the_provider_of_that_ai(service, pages):
    url, _store, seeded = service(seed=lambda s: waiting(s, "Claude Code", client=OTHER_CLIENT, subject="sub-2"))
    p = pages(url)
    block = p.waiting_block(seeded["id"])
    p.expect(block).to_contain_text("Claude Code wants to connect")
    text = squash(block.inner_text())
    assert privacy("Claude Code") in text, text  # the provider of an unknown client is the name itself
    assert "OpenAI" not in text and "[provider]" not in text


def test_the_name_of_an_ai_is_shown_as_text_never_read_as_markup(service, pages):
    url, _store, seeded = service(
        seed=lambda s: (waiting(s, '<b id="pwn">x</b>', subject="sub-3"), waiting(s, "ChatGPT", subject="sub-4"))
    )
    p = pages(url)
    p.expect(p.banner).to_contain_text('<b id="pwn">x</b> wants to connect')
    p.expect(p.banner).to_contain_text("ChatGPT wants to connect")  # twin: a plain name reads the same way
    assert p.page.locator("#pwn").count() == 0
    assert p.console_errors == [], p.console_errors


@pytest.mark.parametrize("label,read_only", [("Approve", False), ("Approve, read only", True)])
def test_approving_an_ai_works_from_the_page_and_the_next_call_sees_it(service, pages, size, label, read_only):
    url, store, seeded = service(seed=lambda s: waiting(s))
    p = pages(url, size)
    p.expect(p.banner).to_be_visible()
    before = stored(store)["ChatGPT"]
    assert not before.get("approved_at") and before["waiting_for_approval"] is True  # it did wait
    p.button(p.waiting_block(seeded["id"]), label).click()
    p.expect(p.banner).to_be_hidden()
    after = stored(store)["ChatGPT"]
    assert after["approved_at"] and after["read_only"] is read_only and after["waiting_for_approval"] is False, after
    (sent,) = p.writes("approve_connection")
    assert sent["connection_id"] == seeded["id"] and bool(sent.get("read_only", False)) is read_only, sent
    assert isinstance(sent.get("idempotency_key"), str) and sent["idempotency_key"], sent
    # the very next AI call: a write by this connection is allowed after Approve and refused, in the plan's words, after Approve, read only
    if read_only:
        with pytest.raises(mod("ops").Refused) as caught:
            mod("ops.connections").writer_check(store.query, seeded["id"])
        assert caught.value.rule == "this_connection_is_read_only"
        p.expect(p.row(seeded["id"])).to_contain_text("Read only")
    else:
        mod("ops.connections").writer_check(store.query, seeded["id"])  # raises when it may not write
        p.expect(p.row(seeded["id"])).to_be_visible()
        assert "Read only" not in p.row(seeded["id"]).inner_text()
    assert p.console_errors == [], p.console_errors


def test_the_banner_stays_while_another_ai_waits_and_hides_with_the_last_one(service, pages):
    url, store, seeded = service(
        seed=lambda s: (waiting(s, "ChatGPT"), waiting(s, "Claude Code", client=OTHER_CLIENT, subject="sub-2"))
    )
    first, second = seeded
    p = pages(url)
    p.expect(p.banner.locator("[data-connection]")).to_have_count(2)
    p.button(p.waiting_block(first["id"]), "Approve").click()
    p.expect(p.waiting_block(first["id"])).to_have_count(0)
    p.expect(p.banner).to_be_visible()  # the second still waits
    p.expect(p.waiting_block(second["id"])).to_contain_text("Claude Code wants to connect")
    p.button(p.waiting_block(second["id"]), "Approve, read only").click()
    p.expect(p.banner).to_be_hidden()
    now = stored(store)
    assert (now["ChatGPT"]["read_only"], now["Claude Code"]["read_only"]) == (False, True), now
    assert p.console_errors == [], p.console_errors


# ================================================================ disconnecting (check 11, its disconnect half)
def test_disconnect_then_keep_changes_nothing(service, pages, size):
    url, store, seeded = service(seed=lambda s: (token_connection(s, "walker"), token_connection(s, "second")))
    (walker, token), _second = seeded
    p = pages(url, size)
    row = p.row(walker["id"])
    p.expect(row).to_contain_text("walker")
    p.button(row, "Disconnect").click()
    p.expect(p.box.get_by_text("Disconnect walker?")).to_be_visible()
    p.expect(p.button(p.box, "Keep")).to_have_count(1)
    p.button(p.box, "Keep").click()
    p.expect(p.box.get_by_text("Disconnect walker?")).to_have_count(0)
    p.expect(p.button(row, "Disconnect")).to_have_count(1)  # offered again, as before
    assert p.writes("revoke_ai") == [], "asking is not disconnecting"
    assert not stored(store)["walker"].get("revoked_at")
    assert mod("ops.connections").connection_for_token(store, token) is not None  # its key still works
    assert p.console_errors == [], p.console_errors


def test_disconnect_then_disconnect_ends_that_ai_at_once_and_only_that_one(service, pages, size):
    url, store, seeded = service(seed=lambda s: (token_connection(s, "walker"), token_connection(s, "second")))
    (walker, token), (second, second_token) = seeded
    p = pages(url, size)
    p.button(p.row(walker["id"]), "Disconnect").click()
    p.expect(p.box.get_by_text("Disconnect walker?")).to_be_visible()
    p.button(p.box, "Disconnect").last.click()  # the second `Disconnect`: the answer to the question
    p.expect(p.button(p.row(walker["id"]), "Disconnect")).to_have_count(0)  # no live Disconnect for a disconnected AI
    assert stored(store)["walker"]["revoked_at"], "revoked_at is set"
    assert not stored(store)["second"].get("revoked_at")
    (sent,) = p.writes("revoke_ai")
    assert sent["connection_id"] == walker["id"] and sent.get("idempotency_key"), sent
    assert (
        mod("ops.connections").connection_for_token(store, token) is None
    )  # the very next call with its key is refused
    assert mod("ops.connections").connection_for_token(store, second_token) is not None  # must-allow twin
    p.expect(p.button(p.row(second["id"]), "Disconnect")).to_have_count(1)
    assert p.console_errors == [], p.console_errors


# ================================================================ a private token: once, and never again (check 3)
@pytest.mark.parametrize(
    "choice,read_only",
    [("Can save answers", False), ("Read only", True), (None, False)],
    ids=["can-save", "read-only", "default"],
)
def test_make_a_key_shows_the_token_once_and_a_reload_shows_it_nowhere(service, pages, size, choice, read_only):
    url, store, _ = service()
    p = pages(url, size)
    name = p.open_form()
    p.expect(name).to_have_accessible_name(re.compile(r"\S"))
    name.fill("walker")
    if choice:
        p.button(p.box, choice).click()
    p.button(p.box, "Make a key").click()
    p.expect(p.box).to_contain_text(ONCE)
    tokens = p.token_anywhere()
    assert len(tokens) == 1, tokens
    (token,) = tokens
    assert f"{url}/mcp" in squash(p.box.inner_text())
    made = mod("ops.connections").connection_for_token(store, token)  # it is the key of the connection that was made
    assert made is not None and made["name"] == "walker" and made["read_only"] is read_only, made
    (sent,) = p.writes("connect_ai")
    assert (
        sent["name"] == "walker" and bool(sent.get("read_only", False)) is read_only and sent.get("idempotency_key")
    ), sent
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    p.expect(p.row(made["id"])).to_contain_text("walker")  # the AI is listed; its key is not
    assert p.token_anywhere() == set(), "a reload never shows the key again"
    p.expect(p.box).not_to_contain_text(ONCE)
    assert p.console_errors == [], p.console_errors


def test_the_choice_can_be_changed_back_before_the_key_is_made(service, pages):
    url, store, _ = service()
    p = pages(url)
    p.open_form().fill("walker")
    p.button(p.box, "Read only").click()
    p.button(p.box, "Can save answers").click()
    p.button(p.box, "Make a key").click()
    p.expect(p.box).to_contain_text(ONCE)
    assert stored(store)["walker"]["read_only"] is False


def test_a_key_is_refused_for_an_empty_name_and_for_a_name_already_used_and_shows_the_servers_words(service, pages):
    url, store, seeded = service(seed=lambda s: token_connection(s, "walker"))
    p = pages(url)
    p.open_form()
    p.button(p.box, "Make a key").click()  # the name is empty
    p.expect(p.box).to_contain_text("1 to 40 characters")
    assert p.token_anywhere() == set() and set(stored(store)) == {"walker"}
    p.box.get_by_role("textbox").fill("walker")  # the name of the one already there
    p.button(p.box, "Make a key").click()
    p.expect(p.box).to_contain_text("already has this name")
    assert p.token_anywhere() == set() and len(stored(store)) == 1
    p.box.get_by_role("textbox").fill("walker two")  # must-allow twin: a free name
    p.button(p.box, "Make a key").click()
    p.expect(p.box).to_contain_text(ONCE)
    assert set(stored(store)) == {"walker", "walker two"}
    # Chromium itself logs `Failed to load resource ... 409` for each refusal this test caused; a script cannot hide it. Only those two
    # lines are let through: any other console error, a JavaScript exception included, still fails.
    other = [e for e in p.console_errors if not re.match(r"Failed to load resource.*\b409\b", e)]
    assert other == [], p.console_errors
    assert len(p.console_errors) - len(other) <= 2, p.console_errors


# ================================================================ the list (check 5)
def test_the_list_shows_name_when_connected_read_only_and_when_it_last_wrote(service, pages, size):
    def seed(s):
        walker, _t = token_connection(s, "walker")
        reader, _t = token_connection(s, "reader", read_only=True)
        quiet, _t = token_connection(s, "quiet")
        s.transaction(
            lambda tx: mod("ops.connections").mark_write(tx, walker["id"], WROTE)
        )  # what a write by that AI leaves
        return walker, reader, quiet

    url, store, (walker, reader, quiet) = service(seed=seed)
    p = pages(url, size)
    stamps = {c["name"]: c for c in mod("ops.connections").list_connections(store)}
    assert stamps["walker"]["last_write_at"] == WROTE and not stamps["quiet"].get("last_write_at")
    for conn in (walker, reader, quiet):
        p.expect(p.row(conn["id"])).to_have_count(1)
        p.expect(p.row(conn["id"])).to_contain_text(conn["name"])
        connected = p.row(conn["id"]).locator(f'time[datetime="{stamps[conn["name"]]["created_at"]}"]')
        p.expect(connected).to_have_count(1)  # when it was connected
    p.expect(p.row(walker["id"]).locator(f'time[datetime="{WROTE}"]')).to_have_count(1)  # when it last wrote
    p.expect(p.row(walker["id"]).locator("time")).to_have_count(2)
    p.expect(p.row(quiet["id"]).locator("time")).to_have_count(1)  # twin: never wrote, so no last-write time
    p.expect(p.row(reader["id"]).locator("time")).to_have_count(1)
    p.expect(p.row(reader["id"])).to_contain_text("Read only")
    assert "Read only" not in p.row(walker["id"]).inner_text() and "Read only" not in p.row(quiet["id"]).inner_text()
    for conn in (walker, reader, quiet):
        p.expect(p.button(p.row(conn["id"]), "Disconnect")).to_have_count(1)
    assert p.console_errors == [], p.console_errors


# ================================================================ the two addresses (ruling 11)
def test_with_the_sign_in_on_both_addresses_show_each_with_its_line(service, pages, size):
    url, _store, _ = service(sign_in=True)
    p = pages(url, size)
    p.open_form()
    text = squash(p.box.inner_text())
    assert f"{url}/mcp" in text and PRIVATE_LINE in text, text
    assert f"{PUBLIC}/mcp" in text and PUBLIC_LINE in text, text
    assert "/mcp/mcp" not in text, text  # the address is the one the server gave, with `/mcp` once
    assert text.count(f"{PUBLIC}/mcp") == 1 and text.count(f"{url}/mcp") == 1, text
    assert text.index(PRIVATE_LINE) < text.index(PUBLIC_LINE), "the private address first"
    assert p.console_errors == [], p.console_errors


def test_with_the_sign_in_off_only_the_private_address_shows(service, pages, size):
    url, _store, _ = service(sign_in=False)
    p = pages(url, size)
    p.open_form()
    text = squash(p.box.inner_text())
    assert f"{url}/mcp" in text and PRIVATE_LINE in text, text  # the twin: this one is always there
    assert "For ChatGPT" not in text and "connector.example.org" not in text, text
    assert "connector.example.org" not in squash(p.page.locator("body").inner_text())
    assert p.console_errors == [], p.console_errors


# ================================================================ the page around it
def test_with_no_connection_the_banner_stays_hidden_and_the_list_is_read_once_without_error(service, pages, size):
    url, _store, _ = service()
    p = pages(url, size)
    p.expect(p.box).to_be_visible()
    assert p.banner.count() == 1 and not p.banner.is_visible()
    assert p.box.locator("[data-connection]").count() == 0
    assert len(p.reads("/api/connections")) == 1, p.requests  # once on load
    assert p.console_errors == [], p.console_errors
    assert p.page.locator("#err").inner_text() == ""


def test_the_empty_store_shows_the_empty_state_and_the_connections_section_beside_it(service, pages, size):
    url, store, _ = service(grid=False)
    p = pages(url, size)
    p.expect(p.page.locator("#empty-state")).to_have_text(EMPTY_SENTENCE)
    p.expect(
        p.box
    ).to_be_visible()  # connecting an AI comes before the goal-setting session, so it works on an empty store
    p.open_form()
    assert p.banner.count() == 1 and not p.banner.is_visible()
    assert p.page.locator("#modules").locator("#connections, #ai-waiting").count() == 2
    no_module_button_carries_data_action(p)
    assert "None" not in p.page.locator("body").inner_text()  # slice 3f's own guard on the empty store's text
    assert p.page.locator("#err").inner_text() == "" and p.console_errors == [], p.console_errors
    name = p.box.get_by_role("textbox")  # the section works there: make a key on a store with no grid
    name.fill("walker")
    p.button(p.box, "Make a key").click()
    p.expect(p.box).to_contain_text(ONCE)
    assert set(stored(store)) == {"walker"}
    p.expect(p.page.locator("#empty-state")).to_have_text(EMPTY_SENTENCE)  # still the empty store


def test_a_store_with_a_grid_shows_the_grid_and_the_connections_section(
    service, pages, size
):  # the twin of the empty store
    url, _store, _ = service(grid=True)
    p = pages(url, size)
    p.expect(p.page.locator('[data-node="g-kitchen"]').first).to_be_visible()
    p.expect(p.box).to_be_visible()
    state = p.page.locator("#empty-state")
    assert state.count() == 0 or not state.is_visible()
    assert p.page.locator("#modules").locator("#connections, #ai-waiting").count() == 2


def test_at_390_every_button_is_at_least_44_px_and_nothing_runs_off_the_side(service, pages):
    long_name = "LongNameAI" * 4  # 40 characters, no space to break at

    def seed(s):
        return waiting(s, long_name, subject="sub-5"), token_connection(s, "Q" * 40)[0]

    url, _store, (w, t) = service(seed=seed)
    p = pages(url, PHONE)
    p.expect(p.banner).to_be_visible()
    p.open_form()
    p.button(p.row(t["id"]), "Disconnect").click()  # the question with its two buttons is open too
    p.expect(p.box.get_by_text(f"Disconnect {'Q' * 40}?")).to_be_visible()
    buttons = p.page.locator("#ai-waiting button:visible, #connections button:visible")
    count = buttons.count()
    assert count >= 7, (
        count
    )  # Approve, Approve read only, two choices, Make a key, Disconnect, Keep: it could have failed
    small = []
    for i in range(count):
        box = buttons.nth(i).bounding_box()
        if box["height"] < 43.5 or box["width"] < 43.5:
            small.append((buttons.nth(i).inner_text(), box["width"], box["height"]))
    assert small == [], small
    assert p.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), "no sideways scroll at 390"
    p.expect(p.waiting_block(w["id"])).to_contain_text(long_name)
    assert p.console_errors == [], p.console_errors


# ================================================================ fix-12a: the address once, the heading the instructions name
def address_texts(p):
    return [squash(t) for t in p.box.locator(".ai-address code").all_inner_texts()]


def test_the_public_address_is_shown_exactly_as_the_server_gave_it_and_the_private_one_beside_it(service, pages, size):
    url, _store, _ = service(sign_in=True)
    p = pages(url, size)
    p.open_form()
    api = p.page.request.get(url + "/api/connector").json()
    assert api["public_address"] == f"{PUBLIC}/mcp", api  # the premise: the server already ends it with /mcp
    assert address_texts(p) == [f"{url}/mcp", api["public_address"]], address_texts(p)  # twin: private first, once
    assert "/mcp/mcp" not in p.page.locator("body").inner_text()


def test_the_connections_section_has_the_heading_connected_ais_the_instructions_name(service, pages, size):
    url, _store, _ = service()
    p = pages(url, size)
    heading = p.box.get_by_role("heading", name="Connected AIs", exact=True)
    p.expect(heading).to_have_count(1)
    heading.scroll_into_view_if_needed()
    p.expect(heading).to_be_visible()
    assert p.console_errors == [], p.console_errors


def test_the_heading_is_reachable_while_an_ai_waits(service, pages, size):
    url, _store, waiting_id = service(seed=lambda store: waiting(store)["id"])
    p = pages(url, size)
    p.expect(p.waiting_block(waiting_id)).to_be_visible()
    heading = p.box.get_by_role("heading", name="Connected AIs", exact=True)
    p.expect(heading).to_have_count(1)
    heading.scroll_into_view_if_needed()
    p.expect(heading).to_be_visible()


def test_on_an_empty_store_the_heading_shows_and_the_empty_state_still_holds_only_its_sentence(service, pages, size):
    url, _store, _ = service(grid=False)  # the heading belongs to the connections section, which 3f lets share the page
    p = pages(url, size)
    p.expect(p.page.locator("#empty-state")).to_have_text(EMPTY_SENTENCE)  # the twin: nothing added to the sentence
    p.expect(p.box.get_by_role("heading", name="Connected AIs", exact=True)).to_be_visible()
    assert p.page.locator("#empty-state").get_by_role("heading").count() == 0


def test_the_private_address_is_shown_once_before_a_key_is_made_and_once_after(service, pages, size):
    url, _store, _ = service()
    p = pages(url, size)
    p.open_form()
    private = f"{url}/mcp"
    assert p.page.locator("body").inner_text().count(private) == 1  # the twin: before the key
    p.box.get_by_role("textbox").fill("walker")
    p.button(p.box, "Make a key").click()
    p.expect(p.box).to_contain_text(ONCE)
    assert p.page.locator("body").inner_text().count(private) == 1, p.page.locator("body").inner_text()
    assert len(p.token_anywhere()) == 1  # the key itself is still shown
