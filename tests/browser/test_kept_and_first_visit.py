# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""Today on a phone: the Notes kept for later, and the first visit when the grid holds one open Step. BROWSER TEST MACHINE ONLY.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_kept_and_first_visit.py

Fixture: the demo grid on a fixed clock, its day changed in flight (as test_today_only_today.py does); 390x844 with touch.

What is pinned:
  1. With Notes kept (`header.kept_for_later`), one closed quiet line "Kept for later" stands under Today after "Coming up"; a tap unfolds the words,
     read-only (no key in the list). With none, the line is not there.
  2. With exactly one open Step on the grid, its square on the 9x9 carries the first-visit ring and its key on Today says "Tap to see why" until the
     first press on it; one tap opens its sheet with the reason on top. After that press the line and the ring are gone, also after a reload.
  3. With two open Steps neither the ring nor the line shows.
"""

from test_rhythm_on_the_page import (  # noqa: F401  (fixtures and helpers by their exact names)
    CLEAN,
    KNIFE,
    browser,
    node_of,
    opened,
    unchanged,
    url,
)

HINT = "Tap to see why"


def kept(day):
    day["header"]["kept_for_later"] = ["paint again", "learn the cello"]


def one_open_step(day):
    for n in day["nodes"]:
        n["suggested_next"] = False
        if isinstance(n.get("day_order"), int):
            n["day_order"] += 10
        if n["type"] == "step" and n["node_id"] != CLEAN:
            n.update(target=0, state="resting")
    node_of(day, CLEAN).update(suggested_next=True, day_order=1, later=False, held=False)


def two_open_steps(day):
    one_open_step(day)
    node_of(day, KNIFE).update(type="step", target=1, state="active", done_today=0, later=False, held=False)


def board_square(o, node_id):
    return o.page.locator(f'[role="gridcell"][data-node="{node_id}"]').first


# ---------------------------------------------------------------- 1. kept for later
def test_kept_notes_wait_under_one_closed_line_and_unfold_read_only(browser, url):
    with opened(browser, url, "phone", kept) as o:
        box = o.page.locator("[data-tray-kept]")
        key = box.locator("button", has_text="Kept for later")
        assert key.get_attribute("aria-expanded") == "false"
        assert not box.locator("li").first.is_visible()
        o.tap(key)
        assert key.get_attribute("aria-expanded") == "true"
        words = [t.strip() for t in box.locator("li").all_inner_texts()]
        assert words == ["paint again", "learn the cello"]
        assert box.locator("li button, li input, li a").count() == 0
        assert key.bounding_box()["height"] >= 44


def test_with_no_kept_notes_there_is_no_line(browser, url):
    with opened(browser, url, "phone", unchanged) as o:
        assert o.page.locator("[data-tray-kept]").is_hidden()


# ---------------------------------------------------------------- 2. the first visit
def test_a_lone_open_step_is_ringed_on_the_grid_and_says_tap_to_see_why_until_pressed(browser, url):
    with opened(browser, url, "phone", one_open_step) as o:
        assert o.next_key() == CLEAN
        assert o.key(CLEAN).locator("[data-tray-hint]").inner_text().strip() == HINT
        assert board_square(o, CLEAN).get_attribute("data-first-visit") == "true"
        sheet = o.sheet_of(CLEAN)
        first = sheet.inner_text()
        assert "Why it matters" in first and first.index("Why it matters") < first.index("Done"), (
            first
        )  # the card says why before its key
        o.page.keyboard.press("Escape")
        o.page.reload()
        o.page.wait_for_selector("[data-tray] [data-tray-node]")
        assert (
            o.key(CLEAN).locator("[data-tray-hint]").count() == 0
            or not o.key(CLEAN).locator("[data-tray-hint]").is_visible()
        )
        assert board_square(o, CLEAN).get_attribute("data-first-visit") is None


def test_with_two_open_steps_there_is_no_first_visit_line(browser, url):
    with opened(browser, url, "phone", two_open_steps) as o:
        assert o.page.locator("[data-tray-hint]:visible").count() == 0
        assert o.page.locator('[data-first-visit="true"]').count() == 0
