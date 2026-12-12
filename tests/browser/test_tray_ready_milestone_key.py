"""A Milestone with no Step left is `Ready to confirm`; its key in today's tray holds one whole, pressable `Reached?` key (the tray's wide green key), the card's own action and words, and pressing it opens the same confirmation the card's `Reached?` opens. BROWSER TEST MACHINE ONLY.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_tray_ready_milestone_key.py

Fixture: a real `intendora demo --grid doug --no-browser` child process on a faked clock, as test_today_tray.py. Doug's Milestone "Checkout works live" has one Step left ("Send the live link"); `Done next step` on its tray key does it, and the Milestone is ready.
Screens: 390x844 (touch) and 1280x800; the key is checked after the press and after a reload.
"""

import contextlib
import os
import pathlib
import sys

import pytest

sync_error = pytest.importorskip("playwright.sync_api").Error

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

SCREENS = {"phone": (390, 844), "desktop": (1280, 800)}
FAKE = "2030-03-15T20:00:00+00:00"
MILESTONE = "Checkout works live"


def _support():
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))
    import support_demo_clock

    return support_demo_clock


def _tap(locator, phone):
    locator.tap() if phone else locator.click()


def _ready_key(page):
    cell = page.locator("[data-tray-node]").filter(has=page.locator("[data-tray-title]", has_text=MILESTONE))
    return cell, cell.get_by_role("button", name="Reached?", exact=True)


def _assert_whole_key(page, width):
    cell, key = _ready_key(page)
    with contextlib.suppress(sync_error):
        key.wait_for(timeout=4000)
    assert key.count() == 1, "the tray holds no Reached? key for the ready Milestone"
    box = key.bounding_box()
    assert box and box["height"] >= 44 and box["width"] >= 120, box
    assert box["x"] >= 0 and box["x"] + box["width"] <= width, "the key is cut at the side"
    # a whole, pressable key: the one at its middle is the key itself
    hit = page.evaluate(
        "([x, y]) => document.elementFromPoint(x, y)?.closest('button')?.dataset.action",
        [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2],
    )
    assert hit == "confirm_achieved", hit
    assert key.evaluate("e => e.classList.contains('done')"), "not the tray's primary (green) key style"
    assert cell.locator("[data-action='done']").count() == 0
    return key


@pytest.mark.parametrize("screen", list(SCREENS))
def test_a_ready_milestone_has_a_reached_key_in_the_tray(tmp_path, screen):
    sync_api = pytest.importorskip("playwright.sync_api")
    width, height = SCREENS[screen]
    phone = screen == "phone"
    run = _support().Clocked(
        tmp_path / "home", FAKE, "demo", "--no-browser", "--grid", "doug", INTENDORA_DEMO_VAR=str(tmp_path / "var")
    )
    try:
        base = f"http://127.0.0.1:{run.wait_for_page()}"
        with sync_api.sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(viewport={"width": width, "height": height}, has_touch=phone, is_mobile=phone)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(base + "/app")
            page.wait_for_selector("[data-tray] [data-tray-node]")
            _tap(page.get_by_role("button", name="Done next step").first, phone)
            _assert_whole_key(page, width)
            page.reload()
            page.wait_for_selector("[data-tray] [data-tray-node]")
            key = _assert_whole_key(page, width)
            _tap(key, phone)
            page.wait_for_selector(".sheet[open], .sheet:not([hidden])", timeout=8000)
            sheet = page.locator(".sheet:visible").first.inner_text()
            assert MILESTONE in sheet, sheet
            assert not errors, errors
            browser.close()
    finally:
        run.kill()


def test_the_tray_follows_a_new_day_when_the_page_comes_back(tmp_path, monkeypatch):
    """The page was left open over midnight: when it becomes visible again the tray shows the new day's counts, not yesterday's (no reload)."""
    import datetime
    import socket
    import threading
    from zoneinfo import ZoneInfo

    from support_polling import poll_until

    from intendora import day as day_mod
    from intendora import demo
    from intendora.ops import guide_graph
    from intendora.store import open_store
    from intendora.web import app as web_app

    sync_api = pytest.importorskip("playwright.sync_api")
    uvicorn = pytest.importorskip("uvicorn")
    zone = ZoneInfo("UTC")
    clock = {"now": datetime.datetime(2026, 12, 9, 8, 30, tzinfo=zone)}
    monkeypatch.setattr(day_mod, "now_in", lambda z: clock["now"].astimezone(ZoneInfo(z)))
    var = tmp_path / "var"
    store = open_store(str(demo.make_copy("doug", clock["now"].date(), var)))
    guide_graph.bind(store)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    app = web_app.create_app(
        store,
        allowed_origins=[url],
        allowed_hosts=["127.0.0.1"],
        backup_dir=tmp_path / "backups",
        local_peers=("127.0.0.1", "::1"),
        demo="doug",
        demo_var=var,
        clock=lambda: clock["now"],
    )
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    poll_until(lambda: server.started, 15)
    try:
        with sync_api.sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_context(
                viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True
            ).new_page()
            page.goto(url + "/app")
            page.wait_for_selector("[data-tray] [data-tray-node]")
            page.get_by_role("button", name="Done next step").first.tap()
            _, key = _ready_key(page)
            key.wait_for(timeout=4000)
            clock["now"] += datetime.timedelta(days=1)
            page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
            cell, _ = _ready_key(page)
            cell.wait_for(state="detached", timeout=6000)
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()
