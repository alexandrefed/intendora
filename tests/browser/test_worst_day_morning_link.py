"""GR43 note: the strip's first line moved to the Today Tray's raised key (its Done and its `Even just` line); the link now stands first in the strip, and the minimum line is read on the raised key.

Excellence brief 1, Part B: under the morning strip's first line one quiet link, `Low on energy today? Show only your worst-day list.`, shown only when the worst-day list is not empty;
a tap opens the low-capacity day (the one the menu row opens), and `Restore full day` brings the full day back. The minimum line reads `Even just: [its minimum]. That counts.` in the strip and
in the suggested square's panel (GR43: on the raised key). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -o "pythonpath=tests/service tests/browser tests" tests/browser/test_worst_day_morning_link.py

Words: from the excellence method briefs of 29 Nov, Brief 1, Part B: "Add, under the strip's first line, one quiet link `Low on energy today? Show only your worst-day list.`, shown only
when the list is not empty, never when it is. Change the minimum line to `Even just: [its minimum]. That counts.` in the strip and in the suggested square's panel." Acceptance 3: "Browser test at 390 px: with
a non-empty list the strip shows the link, a tap opens the low day with only those Habits at their minimum, Undo restores the full day; with an empty list the link is absent." Acceptance 4: "The link
adds no count, no mark and no red; nothing says what was not done." The two wordings are the owner's: the tests pin them as the brief gives them.

DOM contract the builder implements (derived; the brief names the words, not the hooks):
  * The link is `button[data-action="strip-low-day"]` inside `section#strip`, first in the strip (GR43: no `#strip-first` any more), outside the folded lines `#strip-lines`, reading exactly
    `Low on energy today? Show only your worst-day list.`, at least 44 px high, within the page's width. It is absent (not merely hidden) when `settings.worst_day` is empty.
  * A tap sends ONE `set_low_capacity` with `{on: true, idempotency_key}` (the menu row's own write) and nothing else; the banner `[data-banner="low-capacity-day"]` appears with
    `button[data-action="restore-full-day"]`; the squares of the worst-day list are active at target 1, the others rest at target 0. Restore sends ONE `reverse_event` and the full day returns.
  * The link adds no count and no mark, and nothing in the strip says what was not done. Painting the link sends nothing by itself.
"""

import re
from datetime import datetime

import pytest
from support_page_steps import (
    BROWSER,
    PHONE,
    TZ,
    Page,
    node_state,
    record,
    service,
    tall_enough,
)

pytest_plugins = ["support_page_steps"]  # the fixture `browser`
pytestmark = [pytest.mark.browser, BROWSER]

LINK = 'section#strip button[data-action="strip-low-day"]'
ACTIVE = '[data-banner="low-capacity-day"]'
WORDS = "Low on energy today? Show only your worst-day list."
WORST, OTHER = "h-cook-supper", "h-prep"
MINIMUM = "Boil an egg and eat it at the table."
REFUSED_TEXT = ("missed", "not done", "skipped", "failed", "streak", "behind", "overdue")


def empty_list(store):
    store.query("MATCH (s:Settings {key:'settings'}) SET s.worst_day = [] RETURN s.key AS k")


def done_yesterday(store):
    """Yesterday has a done, so the app makes no two-quiet-days suggestion: the strip's link is the only way in, as the brief means."""
    record(store, WORST, now=datetime(2026, 12, 6, 10, 0, tzinfo=TZ), key="yesterday-1")


def open_strip(browser, svc):
    p = Page(browser, svc.url, PHONE)
    assert p.poll(
        lambda: (
            p.page.locator("section#strip").count() == 1 and p.page.locator("[data-tray] .is-next .done").count() == 1
        )
    ), "the morning strip is not on the page"
    return p


# ---------------------------------------------------------------- the link: shown with a list, absent without
def test_with_a_worst_day_list_the_strip_shows_the_link_first_and_with_none_it_does_not(browser):
    with service(seed=done_yesterday) as svc:
        p = open_strip(browser, svc)
        try:
            link = p.need(LINK)
            assert link.count() == 1
            assert re.sub(r"\s+", " ", link.first.inner_text()).strip() == WORDS
            assert tall_enough(link.first.bounding_box())
            strip, mine = p.box("section#strip"), link.first.bounding_box()
            assert mine["y"] <= strip["y"] + 8, "the link is not the first thing in the strip"
            assert p.page.locator(f"#strip-lines {LINK}").count() == 0, "the link sits in the folded lines"
            assert p.no_sideways_scroll() and p.errors == []
        finally:
            p.close()
    with service(seed=lambda s: (done_yesterday(s), empty_list(s))) as svc:
        q = open_strip(browser, svc)
        try:
            assert q.page.locator(LINK).count() == 0, "the link is shown with an empty worst-day list"
            assert "Low on energy" not in q.page.locator("section#strip").inner_text()
        finally:
            q.close()


def test_painting_the_link_sends_nothing_and_adds_no_count_no_mark_and_no_red(browser):
    with service(seed=done_yesterday) as svc:
        p = open_strip(browser, svc)
        try:
            link = p.need(LINK).first
            p.settle()
            assert p.writes() == [], "painting the strip sent a write"
            assert p.posts("set_low_capacity") == []
            strip = p.page.locator("section#strip").inner_text().lower()
            assert not any(w in strip for w in REFUSED_TEXT), strip
            assert link.locator("[data-mark], .count").count() == 0
            assert not re.search(r"\d", re.sub(r"\s+", " ", link.inner_text())), "the link carries a number"
            r, g, b = (int(x) for x in re.findall(r"\d+", link.evaluate("e => getComputedStyle(e).color"))[:3])
            assert not (r > g + 60 and r > b + 60), f"the link is red: {(r, g, b)}"
        finally:
            p.close()


# ---------------------------------------------------------------- the tap
def test_a_tap_opens_the_low_day_with_only_the_worst_day_habits_and_restore_brings_the_full_day_back(browser):
    with service(seed=done_yesterday) as svc:
        p = open_strip(browser, svc)
        try:
            before = node_state(p.day(), OTHER)
            assert before["target"] == 2 and before["state"] == "active"
            answer = p.hit_and_wait_for(LINK, "set_low_capacity")
            assert answer["ok"] is True, answer
            p.settle()
            assert len(p.posts("set_low_capacity")) == 1
            sent = p.body_of(p.posts("set_low_capacity")[0])
            assert set(sent) == {"on", "idempotency_key"} and sent["on"] is True and sent["idempotency_key"], sent
            assert p.poll(lambda: p.page.locator(ACTIVE).count() == 1)
            day = p.day()
            assert node_state(day, WORST)["target"] == 1 and node_state(day, WORST)["state"] == "active"
            assert node_state(day, OTHER)["target"] == 0 and node_state(day, OTHER)["state"] == "resting"
            assert p.page.locator(f'{ACTIVE} button[data-action="restore-full-day"]').count() == 1
            answer = p.hit_and_wait_for(f'{ACTIVE} button[data-action="restore-full-day"]', "reverse_event")
            assert answer["ok"] is True, answer
            assert p.poll(lambda: p.page.locator(ACTIVE).count() == 0)
            after = node_state(p.day(), OTHER)
            assert after["target"] == 2 and after["state"] == "active"
            assert len(p.posts("set_low_capacity")) == 1 and len(p.posts("reverse_event")) == 1
            assert p.errors == []
        finally:
            p.close()


# ---------------------------------------------------------------- the minimum line
def test_the_raised_key_says_even_just_its_minimum_that_counts(browser):
    with service(seed=done_yesterday) as svc:
        p = open_strip(browser, svc)
        try:
            assert p.page.locator("#strip-first").count() == 0
            text = re.sub(r"\s+", " ", p.page.locator("[data-tray] .is-next [data-tray-even]").inner_text()).strip()
            assert text == f"Even just: {MINIMUM} That counts.", text
        finally:
            p.close()


def test_the_suggested_squares_panel_says_even_just_its_minimum_that_counts_and_another_panel_does_not(browser):
    with service(seed=done_yesterday) as svc:
        p = open_strip(browser, svc)
        try:
            p.open_panel(WORST)
            line = p.page.locator('[role="dialog"] [data-even-just]')
            assert line.count() == 1
            assert re.sub(r"\s+", " ", line.inner_text()).strip() == f"Even just: {MINIMUM} That counts."
            p.page.keyboard.press("Escape")
            assert p.poll(
                lambda: (
                    p.page.locator('[role="dialog"]').count() == 0
                    or not p.page.locator('[role="dialog"]').first.is_visible()
                )
            )
            p.open_panel(OTHER)
            assert "That counts" not in p.page.locator('[role="dialog"]').inner_text()
        finally:
            p.close()
