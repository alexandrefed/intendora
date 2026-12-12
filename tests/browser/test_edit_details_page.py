"""Step 10a2: he edits a node's fields from its details (Story 9.1, the browser half). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_edit_details_page.py

The server's `edit_node` (step 10a1) is on main and used as it is; this step is the page. The contract of the page (DOM names, what is sent) is in support_edit_and_reason_pages.py. Sources: Story 9.1 ("the square repaints alone", "a changed importance or urgency changes the
start colour", "the test of done cleared: refused with a plain message and the typed text kept", "edited elsewhere: refused as conflict, both versions shown, the typed text kept", "a text field is a pit with 16 px text, the right `inputmode` and
`enterkeyhint`"), AD-10 (patch by id, the board is never rebuilt), the node's check ("editing a Habit's minimum repaints only that square"). At 390 and 1280. Waits are `wait_until` polls between page evaluations, never a bare sleep.
"""

import pytest
from support_edit_and_reason_pages import (
    VIEWPORTS,
    browser_only,
    capture_requests,
    chromium,
    events,
    expect_write,
    node_props,
    open_details,
    open_page,
    post,
    serve_store,
    tap,
    wait_until,
    writes,
)
from support_edit_and_reason_pages import body_of as body

pytestmark = browser_only

OBSERVE = """
(() => {
  const board = document.querySelector('.board');
  window.__board = board;
  window.__muts = [];
  new MutationObserver((list) => {
    for (const m of list) {
      const el = m.target.nodeType === 1 ? m.target : m.target.parentElement;
      const sq = el && el.closest('[data-node]');
      window.__muts.push({ node: sq ? sq.dataset.node : null, inBoard: board.contains(m.target) });
    }
  }).observe(board, { subtree: true, childList: true, attributes: true, characterData: true });
})();
"""


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


@pytest.fixture
def service(tmp_path):
    with serve_store(tmp_path) as pair:
        yield pair


def field(view, name):
    return view.locator(f'[data-field="{name}"]')


def edit_form(page, node_id, phone):
    view = open_details(page, node_id, phone)
    key = view.locator('button[data-action="edit_details"]')
    assert key.count() == 1, f"the details of {node_id} offer no Edit key: {view.inner_text()[:300]!r}"
    tap(page, key.first, phone)
    assert wait_until(lambda: field(view, "title").count() == 1), "Edit opened no form with a title field"
    return view


def save(page, view, phone):
    key = view.locator('button[data-action="save_details"]')
    assert key.count() == 1, "the form has no single Save key"
    return expect_write(page, "edit_node", lambda: tap(page, key.first, phone))


def square_changes(page):
    return page.evaluate("window.__muts")


# ---------------------------------------------------------------- the form
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_form_holds_the_nodes_own_values_as_pits_of_16_px_text(browser, service, viewport):
    url, _store = service
    phone = viewport == "phone"
    context, page = open_page(browser, url, viewport)
    try:
        view = edit_form(page, "h-cook-supper", phone)
        assert field(view, "title").input_value() == "Cook supper"
        assert field(view, "minimum").input_value() == "Boil an egg and eat it at the table."
        assert field(view, "daily_target").input_value() == "1"
        assert field(view, "when_where").input_value().startswith("In the kitchen")
        assert field(view, "important").is_checked() is True and field(view, "urgent").is_checked() is False
        assert field(view, "test_of_done").count() == 0, "a Habit has no test of done"
        assert field(view, "colour").count() == 0, "a Habit offers no colour choice"
        for name in ("title", "minimum", "daily_target", "when_where"):
            assert float(field(view, name).evaluate("e => parseFloat(getComputedStyle(e).fontSize)")) >= 16, name
            assert field(view, name).get_attribute("enterkeyhint"), f"{name} has no enterkeyhint"
        assert field(view, "daily_target").get_attribute("inputmode") == "numeric"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_goal_has_a_test_of_done_and_a_step_has_neither_it_nor_a_colour(
    browser, service, viewport
):  # the twins of each other
    url, _store = service
    phone = viewport == "phone"
    context, page = open_page(browser, url, viewport)
    try:
        goal = edit_form(page, "g-kitchen", phone)  # the centre: a pillar edits its title only
        assert field(goal, "test_of_done").input_value().startswith("I cooked supper at home on five evenings")
        assert field(goal, "minimum").count() == 0
        page.locator('button[data-action="back"], button:has-text("Back")').first.click()
        pillar = edit_form(page, "g-meals", phone)
        assert field(pillar, "title").count() == 1 and field(pillar, "test_of_done").count() == 0
        page.locator('button[data-action="back"], button:has-text("Back")').first.click()
        step = edit_form(page, "s-clean-out", phone)
        assert field(step, "test_of_done").count() == 0 and field(step, "colour").count() == 0
        assert field(step, "title").input_value() == "Clear out the shelf of expired jars"
    finally:
        context.close()


# ---------------------------------------------------------------- a saved edit
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_new_title_is_one_edit_one_changed_event_and_only_that_square_repaints(browser, service, viewport):
    url, store = service
    phone = viewport == "phone"
    context, page = open_page(browser, url, viewport)
    try:
        sent = capture_requests(page)
        before_state = page.evaluate(
            "window.__day = JSON.parse(document.getElementById('day').textContent); window.__day.nodes.find(n => n.node_id === 's-clean-out').seq"
        )
        view = edit_form(page, "s-clean-out", phone)
        page.evaluate(OBSERVE)
        field(view, "title").fill("Clear the shelf of old jars")
        answer = save(page, view, phone)
        assert answer.json()["ok"] is True, answer.text()
        asked = [body(r) for r in writes(sent) if "edit_node" in r.url]
        assert len(asked) == 1, asked
        assert asked[0]["node_id"] == "s-clean-out" and asked[0]["fields"] == {
            "title": "Clear the shelf of old jars"
        }, asked[0]
        assert asked[0]["version"] == before_state and asked[0]["idempotency_key"], asked[0]
        assert node_props(store, "s-clean-out")["title"] == "Clear the shelf of old jars"
        ev = events(store, "edit_node")
        assert (
            len(ev) == 1
            and ev[0]["kind"] == "changed"
            and "Clear out the shelf of expired jars" in ev[0]["before"]
            and "Clear the shelf of old jars" in ev[0]["after"]
        )
        assert wait_until(
            lambda: (
                "Clear the shelf of old jars"
                in (
                    page.evaluate(
                        "document.querySelector('.board [data-node=\"s-clean-out\"]').getAttribute('aria-label')"
                    )
                    or ""
                )
            )
        )
        assert page.evaluate("window.__board === document.querySelector('.board')"), "the board was rebuilt"
        changed = {m["node"] for m in square_changes(page)}
        assert changed <= {"s-clean-out"} and None not in changed, (
            f"something other than the edited square changed: {changed}"
        )
        assert "Clear the shelf of old jars" in view.inner_text(), "the details do not show the new title"
        assert field(view, "title").count() == 0, "the form is still open after a good save"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_editing_a_habits_minimum_repaints_only_that_square(browser, service, viewport):  # the node's own check
    url, store = service
    phone = viewport == "phone"
    context, page = open_page(browser, url, viewport)
    try:
        sent = capture_requests(page)
        view = edit_form(page, "h-cook-supper", phone)
        page.evaluate(OBSERVE)
        field(view, "minimum").fill("Boil an egg.")
        answer = save(page, view, phone)
        assert answer.json()["ok"] is True, answer.text()
        assert [body(r)["fields"] for r in writes(sent) if "edit_node" in r.url] == [{"minimum": "Boil an egg."}]
        assert node_props(store, "h-cook-supper")["minimum"] == "Boil an egg."
        assert wait_until(
            lambda: "Boil an egg." in view.inner_text() and "Boil an egg and eat it" not in view.inner_text()
        )
        assert page.evaluate("window.__board === document.querySelector('.board')")
        changed = {m["node"] for m in square_changes(page)}
        assert changed <= {"h-cook-supper"} and None not in changed, (
            f"a square other than the Habit's changed: {changed}"
        )
    finally:
        context.close()


def test_a_changed_importance_changes_the_squares_start_colour(browser, service):
    url, store = service
    context, page = open_page(browser, url, "phone")
    try:
        before = page.evaluate(
            "(id) => document.querySelector(`.board [data-node=\"${id}\"]`).getAttribute('style')", "h-cook-supper"
        )
        view = edit_form(page, "h-cook-supper", True)
        # important and urgent starts at the reddest step of the ramp; important alone is one step later
        field(view, "urgent").check()
        answer = save(page, view, True)
        assert answer.json()["ok"] is True
        assert (node_props(store, "h-cook-supper")["important"], node_props(store, "h-cook-supper")["urgent"]) == (
            True,
            True,
        )
        assert wait_until(
            lambda: (
                page.evaluate(
                    "(id) => document.querySelector(`.board [data-node=\"${id}\"]`).getAttribute('style')",
                    "h-cook-supper",
                )
                != before
            )
        ), "the start colour did not change"
    finally:
        context.close()


def test_saving_with_nothing_changed_sends_nothing(browser, service):
    url, store = service
    context, page = open_page(browser, url, "phone")
    try:
        sent = capture_requests(page)
        view = edit_form(page, "s-clean-out", True)
        before = len(events(store, "edit_node"))
        key = view.locator('button[data-action="save_details"]')
        if key.count() == 1 and key.first.is_enabled():
            key.first.tap()
            page.evaluate("new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))")
        assert [r for r in writes(sent) if "edit_node" in r.url] == [] and len(events(store, "edit_node")) == before
    finally:
        context.close()


# ---------------------------------------------------------------- refused, and edited elsewhere
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_goal_whose_test_of_done_is_cleared_is_refused_in_plain_words_and_the_typed_text_stays(
    browser, service, viewport
):
    url, store = service
    phone = viewport == "phone"
    context, page = open_page(browser, url, viewport)
    try:
        view = edit_form(page, "g-kitchen", phone)
        field(view, "title").fill("A pantry I can find things in")
        field(view, "test_of_done").fill("")
        answer = save(page, view, phone)
        assert answer.json()["ok"] is False
        message = answer.json()["error"]["message"]
        assert wait_until(
            lambda: (
                message in view.locator('[role="alert"]').inner_text()
                if view.locator('[role="alert"]').count()
                else False
            )
        ), "the server's own words are not shown"
        assert field(view, "title").input_value() == "A pantry I can find things in", "the typed title was lost"
        assert field(view, "test_of_done").input_value() == "", "the cleared field was refilled"
        assert (
            node_props(store, "g-kitchen")["title"] != "A pantry I can find things in"
            and events(store, "edit_node") == []
        )
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_node_edited_elsewhere_is_a_conflict_that_shows_both_versions_and_keeps_the_typed_text(
    browser, service, viewport
):
    url, store = service
    phone = viewport == "phone"
    context, page = open_page(browser, url, viewport)
    try:
        view = edit_form(page, "s-clean-out", phone)
        field(view, "title").fill("My phone's title")
        seq = next(
            n
            for n in __import__("json").loads(page.eval_on_selector("#day", "e => e.textContent"))["nodes"]
            if n["node_id"] == "s-clean-out"
        )["seq"]
        elsewhere = post(
            url,
            "edit_node",
            {
                "node_id": "s-clean-out",
                "version": seq,
                "fields": {"title": "The Mac's title"},
                "idempotency_key": "mac-1",
            },
            {"Origin": url},
        )
        assert elsewhere["ok"] is True
        answer = save(page, view, phone)
        assert answer.json()["ok"] is False and answer.json()["error"]["code"] == "conflict", answer.text()
        alert = view.locator('[role="alert"]')
        assert wait_until(lambda: alert.count() == 1), "a conflict shows nothing"
        shown = view.inner_text()
        assert "The Mac's title" in shown and "My phone's title" in shown, "both versions are not shown"
        assert field(view, "title").input_value() == "My phone's title", "the typed text was lost"
        assert node_props(store, "s-clean-out")["title"] == "The Mac's title" and len(events(store, "edit_node")) == 1
    finally:
        context.close()
