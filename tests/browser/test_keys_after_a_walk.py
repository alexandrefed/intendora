# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""The keys of Today after a walk: a key with a count of one shows no count, Zoom out from a 3x3
shows the whole grid. BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_keys_after_a_walk.py

Fixture: as test_today_only_today.py (the demo grid, Monday 2026-12-07, 390x844 with touch), the day changed in flight.

What is pinned:
  1. A key whose square has a count of one (a Step, a Habit once a day) shows no "0/1" and says no "0 of 1 today", also in its accessible name; a Habit twice a day
     keeps "0 of 2 today" and its "0/2"; a weekly Habit keeps its week.
  2. On a phone, Zoom out from a 3x3 shows the whole 9x9 and brings it into view, wherever the page was scrolled.
"""

from test_rhythm_on_the_page import (  # noqa: F401  (fixtures and helpers by their exact names)
    CLEAN,
    PREP,
    SUPPER,
    browser,
    node_of,
    opened,
    unchanged,
    url,
)


# ---------------------------------------------------------------- 1. no count of one
def test_a_key_with_a_count_of_one_shows_no_count_and_a_count_above_one_stays(browser, url):
    with opened(browser, url, "phone", unchanged) as o:
        step = o.key(CLEAN)
        text = step.inner_text()
        assert "of 1 today" not in text and "0/1" not in text
        assert step.locator(".mk-count").count() == 0
        assert "of 1 today" not in (step.locator("[data-tray-key]").get_attribute("aria-label") or "")
        twice = o.key(PREP)
        assert "0 of 2 today" in twice.inner_text()
        assert twice.locator(".mk-count").inner_text().strip() == "0/2"


def weekly(day):
    node_of(day, SUPPER).update(week={"done": 1, "count": 3})


def test_a_weekly_habit_keeps_its_week_count(browser, url):
    with opened(browser, url, "phone", weekly) as o:
        assert "1 of 3 this week" in o.key(SUPPER).inner_text()


# ---------------------------------------------------------------- 2. Zoom out from a 3x3
def test_zoom_out_from_a_3x3_shows_the_whole_grid_in_view(browser, url):
    for scrolled in ("top", "bottom"):
        with opened(browser, url, "phone", unchanged) as o:
            o.tap(o.page.get_by_role("button", name="3×3 view"))
            o.page.wait_for_selector("[data-minimap]:not([hidden])")
            o.page.evaluate(
                "(where) => window.scrollTo(0, where === 'top' ? 0 : document.documentElement.scrollHeight)", scrolled
            )
            o.tap(o.page.get_by_role("button", name="Zoom out"))
            o.page.wait_for_function("() => document.querySelector('[data-minimap]').hidden")
            o.page.wait_for_timeout(400)
            top, bottom = o.page.evaluate(
                "() => { const r = document.querySelector('.board').getBoundingClientRect(); return [r.top, r.bottom]; }"
            )
            assert top < 844 and bottom > 0, f"the 9x9 is not on the screen after Zoom out from the {scrolled}"
            assert o.page.locator(".board [role='gridcell']").first.is_visible()
