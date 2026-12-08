"""Slice 8a2: the judge chooses how to start on the demo entry screen. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_demo_entry_browser.py

How the entry is reached (the service checks pin the rest, see tests/service/test_demo_entry.py): `intendora demo` with no
`--grid` serves `GET /demo`; choosing is a form POST to `/demo/choose` answered 303 to `/`, which then shows that grid.

DOM contract the builder implements (the test relies on exactly these; wording from the app-face mock-up, view "Demo entry"):
  * A heading reading `Choose how to start`.
  * Three choices, each an element carrying `data-id` = `blank`, `build`, `doug`. The two demos are each an interactive element
    (a button, or a link) or contain one; the blank start is likewise. Reading order (top to bottom, then left to right) puts
    `build` before `doug`; `blank` may sit anywhere.
  * `build` holds `Building Intendora`, `Demo data`, `Open this demo` and `The events in it are synthetic.`; `doug` holds
    `Doug’s grid` (typographic apostrophe), `Demo data`, `Open this demo`, `An invented person, Doug, a claims
    adjuster shipping his first paid app.` and `The events in it are synthetic.`; `blank` holds `Blank start` and no `Demo data`, no `Open this demo`.
  * Every choice's interactive element is at least 44 by 44 px at 390 and at 1280 wide; the page does not scroll sideways at 390.
  * Tab reaches the build choice and then the doug choice; Enter on a focused choice chooses it.
  * Choosing a demo lands on `/`, whose centre square (`data-cell="5-5"`) is that grid's centre goal (`data-node`).
Fixture: a real `intendora demo --no-browser` child process, a fresh copy in a temporary folder.
"""

import os
import pathlib
import sys
from urllib.parse import urlsplit

import pytest

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]


def at_the_root(url):
    """The page's path is `/`: the choice lands on the root, where the shell is."""
    return urlsplit(url).path == "/"


VIEWPORTS = {"phone": (390, 844), "desktop": (1280, 800)}
CENTRE = {"build": "g-released", "doug": "ship-my-estimate-checker"}
TEXT = {
    "heading": "Choose how to start",
    "build": ["Building Intendora", "Demo data", "Open this demo", "The events in it are synthetic."],
    "doug": [
        "Doug’s grid",
        "Demo data",
        "Open this demo",
        "An invented person, Doug, a claims adjuster shipping his first paid app.",
        "The events in it are synthetic.",
    ],
    "blank": ["Try the questions", "not kept", "intendora"],
}


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))
    from support_onecmd import Running  # the child-process helper the service checks share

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


def open_entry(browser, base_url, viewport):
    w, h = VIEWPORTS[viewport]
    context = browser.new_context(viewport={"width": w, "height": h}, has_touch=viewport == "phone")
    page = context.new_page()
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.on("console", lambda m: problems.append(m.text) if m.type == "error" else None)
    page.goto(base_url + "/demo", wait_until="load")
    page.locator("[data-id]").first.wait_for(timeout=5000)
    return context, page, problems


def control(page, key):
    """The interactive element of one choice: the choice itself when it is one, else the first button or link inside it."""
    card = page.locator(f'[data-id="{key}"]').first
    own = page.locator(f'button[data-id="{key}"], a[data-id="{key}"]')
    return own.first if own.count() else card.locator("button, a[href]").first


def at_centre(page):
    return page.locator('[data-cell="5-5"]').first.get_attribute("data-node")


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_entry_offers_the_build_grid_first_and_dougs_grid_second_in_the_story_words(browser, base_url, viewport):
    context, page, problems = open_entry(browser, base_url, viewport)
    try:
        assert page.get_by_role("heading", name=TEXT["heading"]).count() == 1
        assert (
            page.locator("[data-id]").evaluate_all("els => els.map(e => e.getAttribute('data-id'))").count("build") == 1
        )
        for key, words in TEXT.items():
            if key == "heading":
                continue
            inner = page.locator(f'[data-id="{key}"]').first.inner_text()
            for word in words:
                assert word in inner, (key, word, inner)
        assert (
            "Demo data" not in page.locator('[data-id="blank"]').first.inner_text()
        )  # must-refuse beside the two tagged ones
        assert "Open this demo" not in page.locator('[data-id="blank"]').first.inner_text()
        box = {k: page.locator(f'[data-id="{k}"]').first.bounding_box() for k in ("build", "doug")}
        assert (round(box["build"]["y"]), box["build"]["x"]) < (round(box["doug"]["y"]), box["doug"]["x"]), box
        if viewport == "phone":  # stacked: the build grid is above, the page does not scroll sideways
            assert box["build"]["y"] < box["doug"]["y"]
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert problems == []
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_every_choice_is_a_control_of_at_least_44_px(browser, base_url, viewport):
    context, page, _ = open_entry(browser, base_url, viewport)
    try:
        for key in ("blank", "build", "doug"):
            el = control(page, key)
            assert el.count() == 1, f"{key} has no button or link"
            box = el.bounding_box()
            assert box["width"] >= 44 and box["height"] >= 44, (key, box)
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_keyboard_reaches_the_build_choice_before_dougs(browser, base_url, viewport):
    context, page, _ = open_entry(browser, base_url, viewport)
    try:
        seen = []
        for _ in range(14):
            page.keyboard.press("Tab")
            key = page.evaluate(
                "(document.activeElement.closest('[data-id]') || {getAttribute: () => null}).getAttribute('data-id')"
            )
            if key and key not in seen:
                seen.append(key)
        assert "build" in seen and "doug" in seen, seen
        assert seen.index("build") < seen.index("doug"), seen
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_choosing_the_build_grid_opens_it_and_choosing_doug_after_it_switches(browser, base_url, viewport):
    context, page, problems = open_entry(browser, base_url, viewport)
    try:
        control(page, "build").click()
        page.wait_for_url(at_the_root, timeout=10000)
        page.locator('[data-cell="5-5"][data-node]').wait_for(timeout=5000)
        assert at_centre(page) == CENTRE["build"]
        page.goto(
            base_url + "/demo", wait_until="load"
        )  # back to the entry by its own address: the choice is not final
        control(page, "doug").click()
        page.wait_for_url(at_the_root, timeout=10000)
        page.locator('[data-cell="5-5"][data-node]').wait_for(timeout=5000)
        assert at_centre(page) == CENTRE["doug"], "the second choice must replace the first"
        assert problems == []
    finally:
        context.close()


def test_enter_on_the_focused_doug_choice_chooses_it(browser, base_url):
    context, page, _ = open_entry(browser, base_url, "desktop")
    try:
        control(page, "build").focus()
        page.keyboard.press("Tab")
        for _ in range(6):  # walk on until the doug choice holds the focus (the blank start may sit between)
            if (
                page.evaluate(
                    "(document.activeElement.closest('[data-id]') || {getAttribute: () => null}).getAttribute('data-id')"
                )
                == "doug"
            ):
                break
            page.keyboard.press("Tab")
        else:
            pytest.fail("the keyboard never reached the doug choice after the build choice")
        page.keyboard.press("Enter")
        page.wait_for_url(at_the_root, timeout=10000)
        page.locator('[data-cell="5-5"][data-node]').wait_for(timeout=5000)
        assert at_centre(page) == CENTRE["doug"]
    finally:
        context.close()
