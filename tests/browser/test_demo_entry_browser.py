"""The demo opens straight on Doug's grid (no chooser), with one quiet line and two keys, and the replay steps (day/demo-path).

* No chooser: `/` and `/demo` both land on the grid, whose centre is Doug's main goal; nothing says `Building Intendora` or `Try the questions`.
* The line says who Doug is and carries `See how his AI built it` and `Start your own` (each a key of 44 px or more).
* `Start your own` shows `uvx intendora` and copies it on press; there is no questions page.
* The replay opens on step 1 (`1 / N`), steps with the keys and the arrow keys, shows the saved square rising in the grid, shows the reason on a link
  once, closes on Esc, and the browser's Back closes it too. From the last step `Open his grid` returns to the grid. At 390 and 1280 wide, nothing
  scrolls sideways and the chat and the grid do not overlap.
"""

import os
import pathlib
import sys

import pytest

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

VIEWPORTS = {"phone": (390, 844), "desktop": (1280, 800)}


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))
    from support_onecmd import Running

    tmp = tmp_path_factory.mktemp("entry")
    r = Running(tmp / "home", "demo", "--no-browser", INTENDORA_DEMO_VAR=str(tmp / "var"))
    port = r.wait_for_page()
    yield f"http://127.0.0.1:{port}"
    r.kill()


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def open_demo(browser, base_url, viewport, path="/"):
    w, h = VIEWPORTS[viewport]
    context = browser.new_context(viewport={"width": w, "height": h}, has_touch=viewport == "phone")
    context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base_url)
    page = context.new_page()
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.goto(base_url + path, wait_until="load")
    page.locator(".demo-mark").first.wait_for(timeout=8000)
    return context, page, problems


@pytest.mark.parametrize("path", ["/", "/demo"])
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_there_is_no_chooser_the_demo_opens_on_dougs_grid_with_two_keys(browser, base_url, viewport, path):
    context, page, problems = open_demo(browser, base_url, viewport, path)
    try:
        assert page.url.rstrip("/") == base_url
        body = page.inner_text("body")
        assert (
            "Building Intendora" not in body and "Try the questions" not in body and "Choose how to start" not in body
        )
        assert "Doug is an invented claims adjuster" in page.locator(".demo-mark").first.inner_text()
        for name in ("See how his AI built it", "Start your own"):
            box = page.get_by_role("button", name=name).bounding_box()
            assert box["height"] >= 44 and box["width"] >= 44, (name, box)
        assert problems == []
    finally:
        context.close()


def test_start_your_own_opens_a_sheet_with_the_one_command_and_a_copy_key(browser, base_url):
    context, page, _ = open_demo(browser, base_url, "desktop")
    try:
        opener = page.get_by_role("button", name="Start your own")
        opener.click()
        sheet = page.locator(".own-sheet")
        assert sheet.is_visible() and "uvx intendora" in sheet.inner_text()
        page.get_by_role("button", name="Copy", exact=True).click()
        sheet.filter(has_text="Copied").wait_for()
        assert page.evaluate("navigator.clipboard.readText()") == "uvx intendora"
        page.keyboard.press("Escape")
        assert page.locator(".own-sheet").count() == 0
    finally:
        context.close()


def test_the_two_keys_share_a_row_and_do_not_push_the_grid_down_on_a_phone(browser, base_url):
    context, page, _ = open_demo(browser, base_url, "phone")
    try:
        a = page.get_by_role("button", name="See how his AI built it").bounding_box()
        b = page.get_by_role("button", name="Start your own").bounding_box()
        assert abs(a["y"] - b["y"]) < 2, (a, b)
        assert page.locator(".demo-mark").bounding_box()["height"] < 130
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_replay_steps_with_keys_and_arrows_and_the_grid_gains_squares(browser, base_url, viewport):
    context, page, problems = open_demo(browser, base_url, viewport)
    try:
        page.get_by_role("button", name="See how his AI built it").click()
        replay = page.locator("#replay")
        replay.wait_for()
        pos = page.locator(".replay-pos")
        total = int(pos.inner_text().split("/")[1])
        assert pos.inner_text().startswith("1 /") and total >= 8
        assert page.get_by_role("button", name="Previous").is_disabled()

        def squares():
            return page.locator("#replay .tile:not(.empty)").count()

        assert "invented person" in page.locator("#replay").inner_text()
        assert page.locator("#replay .bubble").count() == 0  # the first sitting is one step, with no chat
        assert squares() == 9  # the main goal and the eight pillars, as the grid names them
        assert "10 paying users" in page.locator("#replay").inner_text()
        page.get_by_role("button", name="Next", exact=True).click()
        assert pos.inner_text().startswith("2 /")
        assert page.locator("#replay .bubble").count() >= 2  # the next evening opens as a conversation
        page.keyboard.press("ArrowRight")
        assert "as the reason" not in page.locator("#replay").inner_text()
        page.keyboard.press("ArrowRight")  # step 4 holds the reason on the link
        assert pos.inner_text().startswith("4 /")
        assert "as the reason" in page.locator("#replay").inner_text()
        page.keyboard.press("ArrowRight")
        assert "as the reason" not in page.locator("#replay").inner_text()  # shown once
        page.keyboard.press("ArrowLeft")
        assert pos.inner_text().startswith("4 /")
        sideways = page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
        assert not sideways
        chat, grid = page.locator(".replay-chat").bounding_box(), page.locator(".replay-board").bounding_box()
        apart = chat["y"] + chat["height"] <= grid["y"] + 1 or chat["x"] + chat["width"] <= grid["x"] + 1
        assert apart, (chat, grid)
        for _ in range(total - 4):
            page.keyboard.press("ArrowRight")
        assert pos.inner_text() == f"{total} / {total}"
        assert page.locator("#replay .rcell").count() == 81  # the last step is Doug's whole grid as the demo holds it
        page.get_by_role("button", name="Open his grid").click()
        assert replay.count() == 0
        assert problems == []
    finally:
        context.close()


def test_the_sitting_keys_jump_between_sittings(browser, base_url):
    context, page, _ = open_demo(browser, base_url, "desktop")
    try:
        page.get_by_role("button", name="See how his AI built it").click()
        page.locator("#replay").wait_for()
        assert "invented person" in page.locator("#replay").inner_text()  # the one quiet line on the first step
        keys = page.locator(".replay-sittings button")
        assert keys.count() >= 5 and keys.first.get_attribute("aria-pressed") == "true"
        page.get_by_role("button", name="Old dates", exact=True).click()
        assert not page.locator(".replay-pos").inner_text().startswith("1 /")
        assert "Switch checkout out of test mode" in page.locator("#replay").inner_text()
        assert page.get_by_role("button", name="Old dates", exact=True).get_attribute("aria-pressed") == "true"
        assert page.locator("#replay .tile:not(.empty)").count() >= 5  # the milestone's 3x3 with the steps under it
        page.get_by_role("button", name="First sitting", exact=True).click()
        assert page.locator(".replay-pos").inner_text().startswith("1 /")
    finally:
        context.close()


def test_escape_and_the_browsers_back_close_the_replay(browser, base_url):
    context, page, _ = open_demo(browser, base_url, "desktop")
    try:
        opener = page.get_by_role("button", name="See how his AI built it")
        opener.click()
        page.locator("#replay").wait_for()
        page.keyboard.press("Escape")
        assert page.locator("#replay").count() == 0
        opener.click()
        page.locator("#replay").wait_for()
        page.go_back()
        page.wait_for_function("!document.querySelector('#replay')")
        assert page.url.rstrip("/") == base_url  # Back closed the replay and did not leave the demo
    finally:
        context.close()
