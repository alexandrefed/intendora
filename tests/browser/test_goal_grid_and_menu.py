"""Slice 7d: he opens a goal's own 9x9 and the main menu.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1. The service half (which Goals offer the row) is tests/service/test_open_goal_grid.py.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_goal_grid_and_menu.py

Sources: Story 5.6; the plan note on what waits for the real page ("Building a nested 9x9 from `read_day`'s `cells`, and
applying `patch.cells` there"; "The menu row and its count, from `agent_work_waiting`"); EXPERIENCE.md "Main menu" and
"Orientation elements" (backticked words are product copy, verbatim).

Depends on: the one test marked "needs 7a2" does a Done through the panel, which slice 7a2 builds.

DOM contract the builder implements (the overview, block and panel are slices 6a3, 7a1 and 7b):
  * `Open goal grid` is a panel row (text exactly that) on the Goal's panel, after `Open block`. Choosing it makes the page read
    `GET /api/day?centre=<goal id>` and show a 9x9 `[role=grid][data-view="overview"]` with `data-centre="<goal id>"` (the main
    grid has no `data-centre`): the Goal at 5-5 and its children as the related goals, each cell holding what the read says.
    Exactly one view is visible, so the main grid is hidden while the nested one shows.
  * A `button` named `Back` is visible on a nested grid (and only there) and returns to the main grid. A breadcrumb
    `[data-breadcrumb]` reads `Overview / <the Goal's title>`: `Overview` is a button at least 44 px tall on a phone that
    returns to the main grid; the Goal's title is the current part (`aria-current="page"`). (The breadcrumb is a Should.)
  * In the nested grid a write goes to `POST /api/ops/<operation>?centre=<goal id>` and the page applies the response's
    `patch.cells` to that grid's squares.
  * The top bar holds one native `button` whose accessible name is `Menu`, or `Menu, 2 proposals waiting` with two proposals
    waiting; it comes before the grid in the document and in the Tab order and is not inside the grid; there is no bottom tab bar.
  * The menu button follows the WAI-ARIA menu button pattern: `aria-haspopup="menu"`, `aria-expanded` false then true; the list is
    `[role=menu]` with `[role=menuitem]` rows; opening it by Enter, Space or ArrowDown puts the focus on its first row; ArrowDown and
    ArrowUp move between rows, Home and End go to the first and last, Esc closes it and returns the focus to the button.
  * The rows are, in this order and only those, the ones among `History`, `Deep dive`, `Traceability`, `Proposals`,
    `Awaiting your acknowledgement`, `Weekly review`, `Monthly revision`, `Glance view`, `Low-capacity day`, `Settings` whose
    screens exist so far (amended after the step 7 review: `Awaiting your acknowledgement` waits for 9a and `Settings` for 12a2; both show now that their screens exist).
    One more row is allowed, anywhere: `Setup questions` (step 12's setup parts are reached from it; EXPERIENCE.md does not list it).
    `Settings`, when its screen exists, is a `[role=menuitem]` whose text is exactly `Settings`; the `Menu` button is found by its name.
  * Desktop (1280 px): the list is a narrow side list beside the grid, in space reserved before the menu opens: opening it moves no
    square and covers none.
"""

import json
import re

import pytest
from support_grid_pages import (
    at_view,
    browser_only,
    choose,
    chromium,
    dialogs,
    get_day,
    open_page,
    open_panel,
    panel_buttons,
    rects,
    same_rects,
    sel,
    serve,
    wait_until,
)
from support_panel_and_notice_pages import open_goal_panel, press_key
from support_polling import let_the_page_idle

pytestmark = browser_only

FULL_ORDER = [
    "History", "Deep dive", "Traceability", "Proposals", "Awaiting your acknowledgement", "Weekly review",
    "Monthly revision", "Glance view", "Low-capacity day", "Settings",
]  # fmt: skip
EXTRA_ROWS = [
    "Setup questions"
]  # step 12 opens the setup parts from this row (`[data-part]` list, each with `Do this now`)
MENU = '[role="menu"]'


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve(tmp_path_factory.mktemp("s7d")) as url:
        yield url


@pytest.fixture(scope="module")
def waiting_url(tmp_path_factory):
    """Two proposals waiting and one agent Done waiting for the person's acknowledgement."""
    with serve(tmp_path_factory.mktemp("s7dw"), proposals=2, agent_done_on="s-clean-out") as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def open_goal_grid(page, node_id="g-meals", phone=True):
    """Press the Goal (it travels to its 3x3), open its panel from the key beside the arrows, choose `Open goal grid`.
    (Changed after the step 7 review, finding 11: a press on a Goal no longer opens its panel.)"""
    open_goal_panel(page, node_id, phone)
    press_key(page, "open_goal_grid", phone)


# ------------------------------------------------------------------ Open goal grid


def test_open_goal_grid_is_a_row_of_the_panel_of_a_goal_with_a_grandchild_and_absent_elsewhere(browser, base_url):
    """Changed after the step 7 review, finding 11: the Goal's panel opens from inside its 3x3, and `Open block` is no longer the
    row it starts with (the block is where the press leads), so the row is pinned by what it is, not by its place."""
    context, page = open_page(browser, base_url)
    try:
        open_goal_panel(page, "g-meals")
        assert "Open goal grid" in panel_buttons(page), panel_buttons(page)
        for node_id in (
            "g-pantry",
            "g-health",
            "g-kitchen",
        ):  # must-refuse: no grandchild, or the centre Goal at its own grid already
            page.keyboard.press("Escape")
            assert wait_until(lambda: dialogs(page) == 0)
            page.locator("[data-action=overview]").click()
            at_view(page, "overview")
            open_goal_panel(page, node_id)
            assert "Open goal grid" not in panel_buttons(page), (node_id, panel_buttons(page))
        page.keyboard.press("Escape")
        assert wait_until(lambda: dialogs(page) == 0)
        page.locator("[data-action=overview]").click()
        at_view(page, "overview")
        open_panel(page, f'{sel("overview")} [data-node="m-cook-three"]')  # not a Goal
        assert "Open goal grid" not in panel_buttons(page), panel_buttons(page)
    finally:
        context.close()


def test_open_goal_grid_reads_the_day_centred_on_the_goal_and_draws_its_9x9(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        requests = []
        page.on("request", lambda r: requests.append((r.method, r.url)))
        at_view(page, "overview")
        assert page.locator(f"{sel('overview')}[data-centre]").count() == 0  # the main grid is not centred on a Goal
        open_goal_grid(page)
        at_view(page, "overview")
        assert page.locator(f"{sel('overview')}").get_attribute("data-centre") == "g-meals"
        reads = [u for m, u in requests if m == "GET" and "/api/day" in u]
        assert len(reads) == 1 and "centre=g-meals" in reads[0], reads
        want = {c["cell"]: c["node_id"] for c in get_day(base_url, "g-meals")["cells"]}
        got = page.eval_on_selector_all(
            f'{sel("overview")} [role="gridcell"]', "els => els.map(e => [e.dataset.cell, e.dataset.node || null])"
        )
        assert len(got) == 81 and {c: n for c, n in got} == want
        assert want["5-5"] == "g-meals"
        # the related goals are its children, drawn like the main grid's squares (a Goal is a goal, a Habit a Habit)
        types = page.eval_on_selector_all(
            f'{sel("overview")} [role="gridcell"][data-node]', "els => els.map(e => [e.dataset.node, e.dataset.type])"
        )
        assert dict(types)["g-meals"] == "goal" and dict(types)["h-prep"] == "habit"
        assert (
            page.locator(f'{sel("overview")} [role="gridcell"][data-cell="5-5"]')
            .get_attribute("aria-label")
            .startswith("Cooking suppers")
        )
    finally:
        context.close()


def test_the_back_control_returns_to_the_main_grid_and_exists_only_on_a_nested_one(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        at_view(page, "overview")
        assert page.get_by_role("button", name="Back").count() == 0  # must-refuse: nothing to go back from
        open_goal_grid(page)
        at_view(page, "overview")
        assert page.locator(f"{sel('overview')}").get_attribute("data-centre") == "g-meals"
        back = page.get_by_role("button", name="Back")
        assert back.count() == 1
        back.click()
        at_view(page, "overview")
        assert page.locator(f"{sel('overview')}[data-centre]").count() == 0
        assert page.locator(f'{sel("overview")} [data-cell="5-5"]').get_attribute("data-node") == "g-kitchen"
    finally:
        context.close()


def test_the_breadcrumb_reads_overview_slash_the_goal_with_44_px_parts_on_a_phone(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        at_view(page, "overview")
        assert page.locator("[data-breadcrumb]:visible").count() == 0  # nothing to trail on the main grid
        open_goal_grid(page)
        at_view(page, "overview")
        crumb = page.locator("[data-breadcrumb]:visible")
        assert crumb.count() == 1
        text = crumb.inner_text()
        assert "Overview" in text and "Cooking suppers" in text and "/" in text, text
        overview = crumb.get_by_role("button", name="Overview")
        assert overview.count() == 1 and overview.bounding_box()["height"] >= 43.5
        assert crumb.locator('[aria-current="page"]').inner_text().strip() == "Cooking suppers"
        overview.click()
        at_view(page, "overview")
        assert page.locator(f"{sel('overview')}[data-centre]").count() == 0
    finally:
        context.close()


def test_a_write_in_the_nested_grid_goes_to_its_centre_and_its_patch_is_applied_there_needs_7a2(browser, tmp_path):
    with serve(tmp_path) as url:
        context, page = open_page(browser, url)
        try:
            posts = []
            page.on("request", lambda r: posts.append((r.method, r.url)) if r.method == "POST" else None)
            open_goal_grid(page)
            at_view(page, "overview")
            before = get_day(url, "g-meals")["seq"]
            open_panel(page, f'{sel("overview")}[data-centre="g-meals"] [data-node="h-cook-supper"]')
            choose(page, "Done")
            assert wait_until(lambda: any("/api/ops/record_event" in u for m, u in posts)), posts
            writes = [u for m, u in posts if "/api/ops/record_event" in u]
            assert len(writes) == 1 and "centre=g-meals" in writes[0], writes
            assert wait_until(
                lambda: get_day(url, "g-meals")["seq"] > before, seconds=10.0
            )  # wait for the server's answer, not the sent POST
            squares = page.locator(f'{sel("overview")}[data-centre="g-meals"] [data-node="h-cook-supper"]')
            assert squares.count() >= 1
            assert wait_until(
                lambda: all("1 of 1 today" in (e.get_attribute("aria-label") or "") for e in squares.all())
            )
            # only what the patch names changed: the counted square h-prep still reads 0; a Milestone's name carries no count (6c)
            label = page.locator(f'{sel("overview")}[data-centre="g-meals"] [data-node="h-prep"]').first.get_attribute(
                "aria-label"
            )
            assert "0 of" in label, ("h-prep", label)
            milestone = page.locator(f'{sel("overview")}[data-centre="g-meals"] [data-node="m-cook-three"]')
            assert milestone.count() >= 1
        finally:
            context.close()


# ------------------------------------------------------------------ the menu


def menu_button(page):
    return page.locator('button[aria-haspopup="menu"]')


def test_one_menu_button_before_the_grid_in_the_tab_order_with_no_bottom_tab_bar(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        at_view(page, "overview")
        btn = page.get_by_role("button", name=re.compile(r"^Menu"))
        assert btn.count() == 1
        assert page.get_by_role("button", name="Menu", exact=True).count() == 1  # no proposals waiting: plain "Menu"
        before = page.evaluate(
            """() => { const b = document.querySelector('button[aria-haspopup]'); const g = document.querySelector('[role=grid]');
              return {first: !!(b.compareDocumentPosition(g) & Node.DOCUMENT_POSITION_FOLLOWING), inside: !!b.closest('[role=grid]'),
                      native: b.tagName === 'BUTTON'}; }"""
        )
        assert before == {"first": True, "inside": False, "native": True}, before
        page.evaluate("document.activeElement && document.activeElement.blur()")
        seen = []
        for _ in range(6):
            page.keyboard.press("Tab")
            seen.append(
                page.evaluate(
                    "document.activeElement.getAttribute('aria-haspopup') ? 'menu' : (document.activeElement.closest('[role=grid]') ? 'grid' : 'other')"
                )
            )
        assert "menu" in seen and ("grid" not in seen or seen.index("menu") < seen.index("grid")), seen
        bar = page.evaluate(
            """() => [...document.querySelectorAll('body *')].filter((e) => {
                const s = getComputedStyle(e); const r = e.getBoundingClientRect();
                return ['fixed', 'sticky'].includes(s.position) && r.width > 0 && r.bottom >= innerHeight - 2 && r.top > innerHeight / 2
                  && !e.closest('[role=dialog]') && e.querySelectorAll('button, a[href], [role=tab]').length >= 3;
              }).length + document.querySelectorAll('[role=tablist]').length"""
        )
        assert bar == 0, "there is a bottom tab bar"
    finally:
        context.close()


def test_the_menu_names_how_many_proposals_wait(browser, waiting_url):
    context, page = open_page(browser, waiting_url)
    try:
        assert page.get_by_role("button", name="Menu, 2 proposals waiting", exact=True).count() == 1
        assert page.get_by_role("button", name="Menu", exact=True).count() == 0  # the twin: the plain name is not shown
    finally:
        context.close()


def test_the_menu_button_pattern_open_with_the_keyboard_move_by_arrows_and_close_with_escape(browser, base_url):
    context, page = open_page(browser, base_url, viewport="desktop")
    try:
        btn = menu_button(page)
        assert btn.count() == 1 and btn.get_attribute("aria-haspopup") in ("menu", "true")
        assert btn.get_attribute("aria-expanded") == "false"
        assert page.locator(f"{MENU}:visible").count() == 0
        btn.focus()
        page.keyboard.press("Enter")
        assert wait_until(lambda: page.locator(f"{MENU}:visible").count() == 1)
        assert btn.get_attribute("aria-expanded") == "true"
        items = page.locator(f"{MENU}:visible [role=menuitem]")
        n = items.count()
        assert n >= 1
        first = page.evaluate("document.activeElement.getAttribute('role')")
        assert first == "menuitem", "the focus did not move to the first row"
        names = items.evaluate_all("e => e.map(x => x.textContent.replace(/\\s+/g, ' ').trim())")
        assert page.evaluate("document.activeElement.textContent.replace(/\\s+/g, ' ').trim()") == names[0]
        if n >= 2:
            page.keyboard.press("ArrowDown")
            assert page.evaluate("document.activeElement.textContent.replace(/\\s+/g, ' ').trim()") == names[1]
            page.keyboard.press("ArrowUp")
            assert page.evaluate("document.activeElement.textContent.replace(/\\s+/g, ' ').trim()") == names[0]
        page.keyboard.press("End")
        assert page.evaluate("document.activeElement.textContent.replace(/\\s+/g, ' ').trim()") == names[-1]
        page.keyboard.press("Home")
        assert page.evaluate("document.activeElement.textContent.replace(/\\s+/g, ' ').trim()") == names[0]
        page.keyboard.press("Escape")
        assert wait_until(lambda: page.locator(f"{MENU}:visible").count() == 0)
        assert btn.get_attribute("aria-expanded") == "false"
        assert page.evaluate("document.activeElement.getAttribute('aria-haspopup')") in ("menu", "true"), (
            "the focus did not return"
        )
    finally:
        context.close()


def test_the_menu_lists_only_rows_whose_screens_exist_in_order_with_awaiting_and_settings(browser, waiting_url):
    context, page = open_page(browser, waiting_url)
    try:
        menu_button(page).click()
        assert wait_until(lambda: page.locator(f"{MENU}:visible").count() == 1)
        names = page.locator(f"{MENU}:visible [role=menuitem]").evaluate_all(
            "e => e.map(x => x.textContent.replace(/\\s+/g, ' ').trim())"
        )
        heads = []
        for text in names:
            match = [w for w in [*FULL_ORDER, *EXTRA_ROWS] if text.startswith(w)]
            assert match, f"a row that is not one of the menu's: {text!r}"
            heads.append(match[0])
        listed = [h for h in heads if h in FULL_ORDER]
        assert listed == [w for w in FULL_ORDER if w in listed], f"the rows are out of order: {heads}"
        assert len(set(heads)) == len(heads)
        # Changed after step 9a: `Awaiting your acknowledgement` has its screen now (test_acknowledge_page reads its row), so its row is in the list, in its place;
        # `Settings` (12a2) has its screen now: exactly one row, last among the rows of the product's order; the row that works (`Setup questions`) stays.
        awaiting = [t for t in names if t.startswith("Awaiting your acknowledgement")]
        assert len(awaiting) == 1, names
        assert names.count("Settings") == 1, names
        assert heads.index("Settings") > heads.index("Awaiting your acknowledgement"), heads
        assert [h for h in heads if h in FULL_ORDER][-1] == "Settings", heads
        assert any(t.startswith("Setup questions") for t in names), names  # must-allow: a row whose screen exists
        if "Proposals" in heads:  # its row shows how many are waiting
            assert re.search(r"\b2\b", next(t for t in names if t.startswith("Proposals")))
    finally:
        context.close()


def test_on_desktop_the_menu_is_a_narrow_side_list_in_reserved_space_and_the_grid_does_not_move(browser, waiting_url):
    context, page = open_page(browser, waiting_url, viewport="desktop")
    try:
        before = rects(page, '[role="grid"] [role="gridcell"]')
        assert len(before) == 81
        menu_button(page).click()
        assert wait_until(lambda: page.locator(f"{MENU}:visible").count() == 1)
        let_the_page_idle(page)
        assert same_rects(before, rects(page, '[role="grid"] [role="gridcell"]')), "opening the menu moved a square"
        m = page.locator(f"{MENU}:visible").bounding_box()
        g = page.evaluate(
            "(() => { const r = document.querySelector('[role=grid]').getBoundingClientRect(); return {l: r.left, r: r.right, t: r.top, b: r.bottom}; })()"
        )
        assert m["width"] <= 380, f"the menu is {m['width']:.0f} px wide: not a narrow side list"
        assert m["x"] >= g["r"] - 1 or m["x"] + m["width"] <= g["l"] + 1, (m, g)  # beside the grid, never over it
        assert m["x"] >= 0 and m["x"] + m["width"] <= 1280
    finally:
        context.close()


def test_on_a_phone_the_menu_opens_as_a_list_from_the_top_bar_and_escape_closes_it(browser, base_url):
    context, page = open_page(browser, base_url)
    try:
        btn = menu_button(page)
        box = btn.bounding_box()
        assert box["y"] < 140 and box["height"] >= 43.5, box  # in the top bar, a 44 px target
        btn.tap()
        assert wait_until(lambda: page.locator(f"{MENU}:visible").count() == 1)
        m = page.locator(f"{MENU}:visible").bounding_box()
        assert m["x"] >= -0.5 and m["x"] + m["width"] <= 390.5 and m["y"] >= box["y"] + box["height"] - 4, (m, box)
        page.keyboard.press("Escape")
        assert wait_until(lambda: page.locator(f"{MENU}:visible").count() == 0)
        assert json.dumps(btn.get_attribute("aria-expanded")) == '"false"'
    finally:
        context.close()
