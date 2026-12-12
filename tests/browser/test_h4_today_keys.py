# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""The keys of Today: "Not today" on every key but the raised one, the row that asks for more steps, and the line of the two mornings after the setup.
BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_h4_today_keys.py

Fixture: as test_rhythm_on_the_page.py (the demo grid served by the real service on Monday 2026-12-07), so "Not today" is a real write answered by the real service.

What is pinned:
  1. Every open key but the raised first one has a "Not today" key (44 px); the first has none. One press moves the square under "Also possible today", the notice says
     "Not today." with an Undo, and Undo puts it back. "Another day" is said nowhere.
  2. Under two days of steps ready for a live pillar Today ends with "Prepare the next steps for <pillar>: about 5 minutes with your AI." and a key that copies
     "Prepare my next steps for <pillar> in Intendora."; with two days or more, no row.
  3. On the two mornings after the setup the page opens with one line: what was done yesterday (when something was) and the one thing for today; with no `guided` it has no line.
"""

from test_rhythm_on_the_page import (  # noqa: F401  (fixtures and helpers by their exact names)
    browser,
    fresh_url,
    opened,
    unchanged,
)


def the_notice(o):
    return " ".join(o.page.locator("#notice").inner_text().split())


# ---------------------------------------------------------------- 1. Not today
def test_every_key_but_the_raised_one_has_not_today_and_a_press_moves_it_under_also_possible_and_undo_brings_it_back(
    browser, fresh_url
):
    with opened(browser, fresh_url, "desktop", unchanged) as o:
        keys = o.keys()
        first = o.next_key()
        assert first == keys[0] and len(keys) > 1
        assert o.key(first).locator("[data-tray-off]").count() == 0
        for other in keys[1:]:
            off = o.key(other).locator("[data-tray-off] button")
            assert off.count() == 1 and off.inner_text().strip() == "Not today"
            assert off.bounding_box()["height"] >= 44
        target = keys[-1]
        assert o.key(target).get_attribute("data-also") is None
        o.tap(o.key(target).locator("[data-tray-off] button"))
        o.page.wait_for_selector(f'[data-tray] [data-tray-node="{target}"][data-also]')
        assert the_notice(o) == "Not today. Undo"
        assert o.key(target).locator("[data-tray-off]").count() == 0  # already off: nothing to press again
        assert "Another day" not in o.page.inner_text("body")
        o.tap(o.page.locator("#notice button"))
        o.page.wait_for_function(
            "(id) => !document.querySelector(`[data-tray] [data-tray-node='${id}']`)?.hasAttribute('data-also') || false",
            arg=target,
        )
        assert o.key(target).locator("[data-tray-off] button").count() == 1
        assert o.next_key() == first


def test_putting_the_raised_key_off_raises_the_next_one(browser, fresh_url):
    with opened(browser, fresh_url, "desktop", unchanged) as o:
        first = o.next_key()
        second = o.keys()[1]
        # the raised key has no "Not today" of its own on the page: it is put off from its sheet's own write, here sent as the page sends it
        o.page.evaluate(
            """async (id) => {
                const r = await fetch('/api/ops/record_event', {method: 'POST', headers: {'content-type': 'application/json'},
                  body: JSON.stringify({kind: 'not_today', node_id: id, idempotency_key: 'h4-' + id})});
                return r.status;
            }""",
            first,
        )
        o.page.reload()
        o.page.wait_for_selector("[data-tray] [data-tray-node]")
        assert o.next_key() == second
        assert o.key(first).get_attribute("data-also") is not None


# ---------------------------------------------------------------- 2. the row that asks for more steps
def one_day_of_steps(day):
    day["pillars_ready"] = [
        {"node_id": "g-a", "title": "Cooking suppers", "steps": 3, "minutes": 40, "days": 3},
        {"node_id": "g-b", "title": "Walking", "steps": 1, "minutes": 15, "days": 1},
    ]


def two_days_of_steps(day):
    day["pillars_ready"] = [{"node_id": "g-a", "title": "Walking", "steps": 2, "minutes": 40, "days": 2}]


def test_under_two_days_of_steps_today_asks_to_prepare_more_and_its_key_copies_the_message(browser, fresh_url):
    with opened(browser, fresh_url, "desktop", one_day_of_steps) as o:
        o.context.grant_permissions(["clipboard-read", "clipboard-write"])
        row = o.page.locator("[data-tray-prepare]")
        assert " ".join(row.inner_text().split()).startswith(
            "Prepare the next steps for Walking: about 5 minutes with your AI."
        )
        assert row.locator(".done").count() == 0 and not row.get_attribute("data-tray-node")
        key = row.locator("button")
        assert key.inner_text().strip() == "Copy the message" and key.bounding_box()["height"] >= 44
        o.tap(key)
        o.page.wait_for_function("() => document.querySelector('[data-tray-prepare] button').textContent === 'Copied'")
        assert (
            o.page.evaluate("() => navigator.clipboard.readText()") == "Prepare my next steps for Walking in Intendora."
        )
        o.page.wait_for_function(
            "() => document.querySelector('[data-tray-prepare] button').textContent === 'Copy the message'",
            timeout=5000,
        )


def test_with_two_days_of_steps_or_more_there_is_no_row(browser, fresh_url):
    with opened(browser, fresh_url, "desktop", two_days_of_steps) as o:
        assert o.page.locator("[data-tray-prepare]").is_hidden()


# ---------------------------------------------------------------- 3. days two and three
def guided_day(day):
    day["header"]["guided"] = {"yesterday_done": ["Clean the shelf", "Cook supper."], "first": "Walk to the shop"}


def guided_without_yesterday(day):
    day["header"]["guided"] = {"yesterday_done": [], "first": "Walk to the shop"}


def test_the_first_two_mornings_open_with_one_line(browser, fresh_url):
    with opened(browser, fresh_url, "desktop", guided_day) as o:
        assert (
            o.page.locator("[data-tray-guided]").inner_text().strip()
            == "Yesterday: Clean the shelf, Cook supper. Today, one thing: Walk to the shop."
        )


def test_with_nothing_done_yesterday_the_line_says_only_the_day(browser, fresh_url):
    with opened(browser, fresh_url, "desktop", guided_without_yesterday) as o:
        text = o.page.locator("[data-tray-guided]").inner_text().strip()
        assert text == "Today, one thing: Walk to the shop." and "nothing" not in text.lower()


def test_without_the_guided_key_there_is_no_line(browser, fresh_url):
    with opened(browser, fresh_url, "desktop", unchanged) as o:
        assert o.page.locator("[data-tray-guided]").is_hidden()
