# ruff: noqa: F811  (the fixtures `world` and `pages` come from test_connect_ai_app and support_setup_app and are used by name)
"""Three faults the ChatGPT rehearsal of 30 Nov 2026 found on the page. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_rehearsal_page_faults.py

  1. Settings opened fresh shows no error line and makes no failed request; an error line appears only after a real refusal.
  2. The notice above the grid after a Done marked through an AI names the AI ("ChatGPT"), never the connection's code, and names it once in the row.
  3. After Approve, Connect your AI's done line also says to start a new chat (the words "start a new chat").
Phone 390 by 844 and desktop 1280 by 800.
"""

import re
import socket
import threading
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest
from support_polling import poll_until
from support_setup_app import DESKTOP, PHONE, pages, squash  # noqa: F401
from test_connect_ai_app import (  # noqa: F401  (the fixture `world` and its helpers)
    NOW,
    open_settings,
    row,
    stored,
    waiting,
    world,
)

from conftest import mod

SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
WENT_WRONG = "Something went wrong inside Intendora. Nothing was written."
STEP, STEP_TITLE = "s-clean-out", "Clear out the shelf of expired jars"
TZ = ZoneInfo("Europe/Lisbon")
LIST = '[data-list="marked-through-ai"]'


def watch_failures(p):
    """Every response the page got with a status of 400 or more, as (status, path)."""
    failed = []
    p.page.on(
        "response",
        lambda r: failed.append((r.status, r.url.removeprefix(p.url).split("?")[0])) if r.status >= 400 else None,
    )
    return failed


def connected(store):
    """A ChatGPT that signed in by OAuth and was approved (as in the rehearsal), which has already written once."""
    made = waiting(store)
    mod("ops.connections").approve_connection(
        store, {"connection_id": made["id"], "read_only": False}, actor="person", via="web", now=NOW
    )
    return made


def done_through(store, connection):
    out = mod("ops.record").record_event(
        store,
        {"kind": "done", "node_id": STEP, "idempotency_key": "rehearsal-2-ai"},
        actor="person",
        via=f"ai:{connection['id']}",
        now=datetime(2026, 12, 7, 9, 5, tzinfo=TZ),
    )
    assert out["ok"], out
    return out


# ================================================================ 1. Settings opens without an error
# Cause (found by running the real service with no fixed clock): the service started the way `intendora serve` starts it has no clock set, and the
# Settings screen's read (GET /api/settings/screen, src/intendora/web/routes/settings_rest.py `_clock`) then hands `now=None` to ops/settings_screen.py, whose
# `_when` calls day_of(None, ...) as soon as a backup folder holds a backup: a 500 "Something went wrong inside Intendora. Nothing was written.", which
# the page (features/settings_rest.js `build`) shows under the title. Every other test serves the app with a fixed clock, so none met it. The fix is
# on the server: the route must use the real time when the app has no clock.
@pytest.fixture
def real_clock_world(tmp_path, monkeypatch, demo):  # noqa: ARG001
    """`make(with_backup)` -> (url, store, folder, connection): the demo grid served as `intendora serve` serves it (NO clock given), a ChatGPT
    connected by OAuth and approved, and, when asked, one backup in the service's backup folder."""
    uvicorn = pytest.importorskip("uvicorn")
    started = []

    def make(with_backup):
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        store = mod("store").open_store(str(tmp_path / f"store-{len(started)}"))
        mod("loader").load_grid(store, demo, now=NOW)
        mod("schema").ensure(store)
        connection = connected(store)
        folder = tmp_path / f"backups-{len(started)}"
        if with_backup:
            mod("ops.backup").backup(store, folder, keep=5, now=datetime.now(UTC))
        app = mod("web.app").create_app(
            store, allowed_origins=[url], backup_dir=str(folder)
        )  # no `clock`, as `serve` makes it
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
        thread.start()
        poll_until(lambda: server.started, 15)
        assert server.started, "the service did not start"
        started.append((server, thread, store))
        return url, store, folder, connection

    yield make
    for server, thread, store in started:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


def settings_opened(p):
    failed = watch_failures(p)
    open_settings(p)
    p.page.wait_for_load_state("networkidle")
    return failed


@pytest.mark.parametrize("size", SIZES)
def test_settings_opened_fresh_with_a_backup_made_shows_no_error_line_and_makes_no_failed_request(
    real_clock_world, pages, size
):
    url, store, folder, made = real_clock_world(with_backup=True)
    p = pages(url, size=size)
    failed = settings_opened(p)
    assert failed == [], ("a read failed while Settings opened", failed)
    assert WENT_WRONG not in squash(p.page.locator("body").inner_text()), (
        "the error line stands on a Settings nobody has touched"
    )
    p.expect(row(p, made["id"])).to_contain_text("ChatGPT")  # the screen did load the connected AI
    p.expect(
        p.page.get_by_text("Last backup: today.")
    ).to_be_visible()  # and the screen's own part, with the backup it found


@pytest.mark.parametrize("size", SIZES)
def test_settings_opened_fresh_with_no_backup_yet_shows_no_error_line(real_clock_world, pages, size):
    # must-allow beside the must-refuse: with no backup the same service already answers, so a fix that hides the line or the screen cannot pass both
    url, store, folder, made = real_clock_world(with_backup=False)
    p = pages(url, size=size)
    failed = settings_opened(p)
    assert failed == [], failed
    assert WENT_WRONG not in squash(p.page.locator("body").inner_text())
    p.expect(row(p, made["id"])).to_contain_text("ChatGPT")
    p.expect(p.page.get_by_role("button", name="Back up now")).to_be_visible()


@pytest.mark.parametrize("size", SIZES)
def test_back_up_now_on_the_service_with_no_fixed_clock_says_it_wrote_the_backup(real_clock_world, pages, size):
    # the same cause on the write side of the screen: `Back up now` met the same `now=None`
    url, store, folder, made = real_clock_world(with_backup=False)
    p = pages(url, size=size)
    open_settings(p)
    p.tap(p.page.get_by_role("button", name="Back up now"))
    p.expect(p.page.get_by_text("Backup written.")).to_be_visible()
    assert WENT_WRONG not in squash(p.page.locator("body").inner_text())
    assert len([d for d in folder.iterdir() if d.is_dir()]) == 1


@pytest.mark.parametrize("size", SIZES)
def test_the_error_line_still_appears_after_a_real_refusal(world, pages, size):
    # must-allow beside the must-refuse: a refusal of the person's own tap still says its words
    url, store, made = world(seed=lambda s: waiting(s))
    p = pages(url, size=size)
    open_settings(p)
    assert p.page.get_by_text("An AI's name is 1 to 40 characters.").count() == 0, "nothing is said before a tap"
    p.tap(p.button("Make a key"))
    p.expect(p.page.get_by_text("An AI's name is 1 to 40 characters.")).to_be_visible()
    assert len(p.writes("connect_ai")) == 1, "the tap was sent"


# ================================================================ 2. The notice names the AI
@pytest.mark.parametrize("size", SIZES)
def test_the_notice_after_a_done_through_an_ai_names_the_ai_not_the_connection_code(world, pages, size):
    holder = {}

    def seed(store):
        holder["c"] = connected(store)
        done_through(store, holder["c"])
        return holder["c"]

    url, store, made = world(seed=seed)
    p = pages(url, size=size)
    region = p.page.locator(LIST)
    p.expect(region).to_be_visible()
    text = squash(region.inner_text())
    assert made["id"] not in text, ("the connection's code is on the notice", text)
    assert not re.search(r"\bc-[a-z0-9]{6,}\b", text), ("a connection code is on the notice", text)
    line = squash(p.page.locator(f"{LIST} [data-ai-event]").inner_text())
    assert line.startswith(f"Marked through ChatGPT: {STEP_TITLE}, 09:05"), line
    assert text.count("ChatGPT") == 1, ("the AI is named once", text)


@pytest.mark.parametrize("size", SIZES)
def test_a_done_through_a_private_key_ai_is_named_by_its_name_too(world, pages, size):
    # the same fault for a key made on the page: its Done carries its connection's code as well; a fix that always writes "ChatGPT" fails here
    def seed(store):
        out = mod("ops.connections").connect_ai(
            store, {"name": "walker", "read_only": False}, actor="person", via="web", now=NOW
        )["result"]
        done_through(store, out["connection"])
        return out["connection"]

    url, store, made = world(seed=seed)
    p = pages(url, size=size)
    line = squash(p.page.locator(f"{LIST} [data-ai-event]").inner_text())
    assert line.startswith(f"Marked through walker: {STEP_TITLE}, 09:05"), line


@pytest.mark.parametrize("size", SIZES)
def test_a_done_through_a_name_that_is_no_connection_keeps_that_name(world, pages, size):
    # must-allow beside the must-refuse: the older step's way (a Done whose door is `ai:<a name>` with no such connection) still reads as that name
    def seed(store):
        mod("ops.record").record_event(
            store,
            {"kind": "done", "node_id": STEP, "idempotency_key": "rehearsal-2-name"},
            actor="person",
            via="ai:Claude Code",
            now=datetime(2026, 12, 7, 9, 5, tzinfo=TZ),
        )

    url, store, _ = world(seed=seed)
    p = pages(url, size=size)
    line = squash(p.page.locator(f"{LIST} [data-ai-event]").inner_text())
    assert line.startswith(f"Marked through Claude Code: {STEP_TITLE}, 09:05"), line


# ================================================================ 3. The done line says to start a new chat
@pytest.mark.parametrize("size", SIZES)
def test_approving_says_to_refresh_the_tools_and_to_start_a_new_chat(world, pages, size):
    url, store, made = world(seed=lambda s: waiting(s))
    p = pages(url, size=size)
    open_settings(p)
    p.tap(p.button("Approve", row(p, made["id"])))
    status = p.page.get_by_role("status").filter(has_text="Done.")
    p.expect(status.first).to_be_visible()
    line = squash(status.first.inner_text())
    assert "refresh this connector's tools" in line and "ChatGPT" in line, ("the old meaning is kept", line)
    assert "start a new chat" in line, ("the new chat is not asked for", line)


@pytest.mark.parametrize("size", SIZES)
def test_approving_read_only_does_not_promise_saving_or_a_new_chat(world, pages, size):
    # must-allow beside the must-refuse: the read-only approval says nothing about saving, so it must not grow the new sentence
    url, store, made = world(seed=lambda s: waiting(s))
    p = pages(url, size=size)
    open_settings(p)
    p.tap(p.button("Approve, read only", row(p, made["id"])))
    p.expect(p.page.get_by_text("ChatGPT wants to connect")).to_have_count(0)
    assert "start a new chat" not in squash(p.page.locator("body").inner_text())
