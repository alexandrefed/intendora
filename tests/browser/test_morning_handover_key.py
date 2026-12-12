# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""On the two guided mornings the page sends the person to their AI, and the folded setup line says how to bring a drifting AI back. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Pinned, on a phone (390x844, touch): with the header's `morning_ai` the line "Yesterday: ... Today, one thing: ..." is followed by one key "Copy a message for your AI" that puts
"Good morning. Open Intendora, tell me where we are and what is next." on the clipboard; it takes the place of the "Prepare the next steps" row when both are due; without `morning_ai` there is
no key; opening a sheet moves no square of the board; the folded setup line holds a second sentence, "If your AI drifts, say: refocus.", and nowhere else on the page says it.

Run: mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_morning_handover_key.py -q -p no:cacheprovider
"""

from support_page_steps import Page
from test_morning_after_setup import FOLD, going_on
from test_rhythm_on_the_page import (  # noqa: F401  (fixtures and helpers by their exact names)
    browser,
    fresh_url,
    opened,
    unchanged,
)
from test_setup_goals_choice import served

KEY = "[data-tray-handover] button"
MESSAGE = "Good morning. Open Intendora, tell me where we are and what is next."
DRIFT = "If your AI drifts, say: refocus."


def guided_with_open_questions(day):
    day["header"]["guided"] = {"yesterday_done": ["Clean the shelf"], "first": "Walk to the shop"}
    day["header"]["morning_ai"] = True


def guided_only(day):
    day["header"]["guided"] = {"yesterday_done": ["Clean the shelf"], "first": "Walk to the shop"}


def guided_and_prepare_due(day):
    guided_with_open_questions(day)
    day["pillars_ready"] = [{"node_id": "g-b", "title": "Walking", "steps": 1, "minutes": 15, "days": 1}]


def test_the_key_follows_the_guided_line_and_a_press_puts_the_sentence_on_the_clipboard(browser, fresh_url):
    with opened(browser, fresh_url, "phone", guided_with_open_questions) as o:
        o.context.grant_permissions(["clipboard-read", "clipboard-write"])
        key = o.page.locator(KEY)
        assert key.inner_text().strip() == "Copy a message for your AI" and key.bounding_box()["height"] >= 44
        line, box = o.page.locator("[data-tray-guided]").bounding_box(), key.bounding_box()
        assert 0 <= box["y"] - (line["y"] + line["height"]) < 80, "the key is not under the line"
        o.tap(key)
        o.page.wait_for_function(f"() => document.querySelector('{KEY}').textContent === 'Copied'")
        assert o.page.evaluate("() => navigator.clipboard.readText()") == MESSAGE
        o.page.wait_for_function(
            f"() => document.querySelector('{KEY}').textContent === 'Copy a message for your AI'", timeout=5000
        )


def test_without_morning_ai_there_is_no_key(browser, fresh_url):
    with opened(browser, fresh_url, "phone", guided_only) as o:
        assert o.page.locator("[data-tray-handover]").is_hidden()
    with opened(browser, fresh_url, "phone", unchanged) as o:
        assert o.page.locator("[data-tray-handover]").is_hidden()


def test_when_the_prepare_row_is_also_due_only_this_key_shows(browser, fresh_url):
    with opened(browser, fresh_url, "phone", guided_and_prepare_due) as o:
        assert o.page.locator(KEY).is_visible()
        assert o.page.locator("[data-tray-prepare]").is_hidden()


def test_opening_a_sheet_moves_no_square_of_the_board(browser, fresh_url):
    # In the page's own coordinates: tapping a key below the fold scrolls the page, which is not a square moving.
    js = "[...document.querySelectorAll('[role=gridcell]')].map(e => {const r = e.getBoundingClientRect(); return [r.left + scrollX, r.top + scrollY, r.width, r.height]})"
    with opened(browser, fresh_url, "phone", guided_with_open_questions) as o:
        before = o.page.evaluate(js)
        o.sheet_of(o.keys()[0])
        o.page.wait_for_timeout(700)
        after = o.page.evaluate(js)
        assert len(before) == 81 and all(
            all(abs(a - b) < 0.6 for a, b in zip(x, y, strict=True)) for x, y in zip(before, after, strict=True)
        )


def test_the_folded_setup_line_holds_the_second_sentence_and_nothing_else_does(browser, tmp_path):
    with served(tmp_path) as (url, world, _needs):
        going_on(world)
        page = Page(browser, url)
        try:
            page.need(FOLD)
            assert " ".join(page.page.locator(FOLD).first.inner_text().split()) == (
                f"Your setup goes on with your AI, whenever you next talk. {DRIFT}"
            )
            assert page.page.locator("body").inner_text().count("refocus") == 1
            assert page.errors == []
        finally:
            page.close()
