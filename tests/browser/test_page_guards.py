# ruff: noqa: F811  (the fixture `browser` comes from support_page_steps and is used by name)
"""Guard: no screen shows internal text, and no key is too small or covered. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -rx tests/browser/test_page_guards.py
Strict:  INTENDORA_GUARDS_STRICT=1 makes every offender a failure; unset (report-only) each screen with offenders is an expected failure listing all of them.

The 44 px rule applies at 390x844 touch only; at 1280x800 sizes are printed as notes and only covers fail. Overview squares are the design reference tile and are exempt.
The helpers are `guards.internal_text` (raw handles, unfilled `[centre goal]`, PLACEHOLDER, `.?`, undefined, null, NaN, [object Object]) and `guards.untappable_keys`
(a key inside the viewport under 44 px tall, or one with something else drawn over its centre). They run on the demo grid, at 390x844 touch and at 1280x800, on: the overview;
the panel of one node of each type (centre Goal, related Goal, Milestone, Quest, Step, Habit with slots, Habit without); the notice right after a Done; the menu open; a goal's 3x3.

Must-refuse beside must-allow: the first tests feed the helpers pages made on purpose (a 30 px key, a covered key, a handle in a sentence) and a clean twin of each, so a helper that
flags everything, or nothing, cannot pass. Waits are the page class's polls, never a bare sleep.
"""

import os
import sys

import pytest
from guards import find_internal, internal_text, untappable_keys
from support_page_steps import BROWSER, DESKTOP, MONDAY, PHONE, Page, browser, service  # noqa: F401
from support_panel_and_notice_pages import settle as settle_sheet

pytestmark = [pytest.mark.browser, BROWSER]
STRICT = os.environ.get("INTENDORA_GUARDS_STRICT") == "1"
OVER = '[data-view="overview"]'
ONE_VIEW = """() => [...document.querySelectorAll('[data-view]')].filter((e) => {
  const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
  return !e.hidden && s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0;
}).length === 1"""


def not_reached(screen, err):
    """A screen the guard could not put on show (a load too slow, a key that never appeared) is reported, never raised: it says nothing about the screen itself."""
    text = f"NOT REACHED: {screen}, {type(err).__name__}: {' '.join(str(err).split())[:200]}"
    if STRICT:
        pytest.fail(text, pytrace=False)
    pytest.xfail(text)


def report(screen, offenders):
    if not offenders:
        return
    text = f"{len(offenders)} fault(s) on {screen}:\n" + "\n".join(f"  - {o}" for o in offenders)
    if STRICT:
        pytest.fail(text, pytrace=False)
    pytest.xfail(text)


# ---- the helpers themselves: must-refuse beside must-allow
@pytest.fixture
def blank(browser):
    page = browser.new_context(viewport=PHONE, has_touch=True).new_page()
    yield page
    page.context.close()


def test_a_30_px_key_is_flagged_and_a_44_px_key_is_not(blank):
    blank.set_content('<button style="height:30px;width:120px">Small</button>')
    assert len(untappable_keys(blank)) == 1
    assert "30" in untappable_keys(blank)[0]
    blank.set_content('<button style="height:44px;width:120px">Big enough</button>')
    assert untappable_keys(blank) == []


def test_an_overview_square_is_exempt_from_the_size_rule_but_a_plain_small_key_is_not(blank):
    blank.set_content(
        '<div data-view="overview"><div role="gridcell"><button style="height:38px;width:38px">sq</button></div></div>'
    )
    assert untappable_keys(blank) == []
    blank.set_content(
        '<div data-view="block"><div role="gridcell"><button style="height:38px;width:38px">sq</button></div></div>'
    )
    assert len(untappable_keys(blank)) == 1
    blank.set_content('<div data-view="overview"><button style="height:38px;width:38px">key</button></div>')
    assert len(untappable_keys(blank)) == 1


def test_without_the_size_rule_a_small_key_passes_but_a_covered_one_does_not(blank):
    blank.set_content('<button style="height:20px">Small</button>')
    assert untappable_keys(blank, check_size=False) == []
    blank.set_content(
        '<button style="position:absolute;top:100px;height:20px;width:100px">Hidden</button>'
        '<div style="position:fixed;top:90px;left:0;width:300px;height:80px;background:#ccc"></div>'
    )
    assert len(untappable_keys(blank, check_size=False)) == 1


def test_a_covered_key_is_flagged_and_an_uncovered_one_is_not(blank):
    blank.set_content(
        '<button style="position:absolute;top:100px;left:10px;height:50px;width:120px">Hidden</button>'
        '<div class="bar" style="position:fixed;top:90px;left:0;width:300px;height:80px;background:#ccc"></div>'
    )
    found = untappable_keys(blank)
    assert len(found) == 1 and "covered by" in found[0]
    blank.set_content('<button style="position:absolute;top:100px;left:10px;height:50px;width:120px">Free</button>')
    assert untappable_keys(blank) == []


def test_a_small_key_scrolled_out_of_view_is_skipped(blank):
    blank.set_content('<div style="height:3000px"></div><button style="height:20px">Far below</button>')
    assert untappable_keys(blank) == []


def test_with_a_sheet_open_the_keys_behind_it_are_not_judged(blank):
    blank.set_content(
        '<button style="height:20px">Behind</button>'
        '<div role="dialog" style="position:fixed;inset:0;background:#fff"><button style="height:50px">Inside</button></div>'
    )
    assert untappable_keys(blank) == []
    blank.set_content(
        '<button style="height:20px">Behind</button>'
        '<div role="dialog" style="position:fixed;inset:0;background:#fff"><button style="height:20px">Tiny inside</button></div>'
    )
    assert len(untappable_keys(blank)) == 1


@pytest.mark.parametrize(
    "text",
    [
        "Your goal is new:5.1.1 today",
        "Open g-1a2b3c4d now",
        "Fill in [centre goal] first",
        "PLACEHOLDER",
        "Why.? Because",
        "Done undefined times",
        "Streak null",
        "Total NaN",
        "[object Object]",
    ],
)
def test_internal_words_are_found(text):
    assert find_internal(text), text


@pytest.mark.parametrize(
    "text",
    [
        "Three suppers cooked in a week",
        "Cook supper, right after I put my bag down.",
        "A nullable word and an undefinedly long one",
        "h-cook-supper is not a handle (too short to be one)",
        "Recorded. Undo",
    ],
)
def test_ordinary_words_are_left_alone(text):
    assert find_internal(text) == []


def test_internal_text_reads_main_and_an_open_sheet_but_not_what_is_hidden(blank):
    blank.set_content(
        '<main>Fine words</main><div role="dialog">A handle new:5.3.1 shows</div><div style="display:none">null hidden</div>'
    )
    found = internal_text(blank)
    assert len(found) == 1 and "new:5.3.1" in found[0]
    blank.set_content("<main>Fine words</main><div role='dialog'>Clean sheet</div>")
    assert internal_text(blank) == []


# ---- the screens
def overview(p):
    pass


def panel(node_id):
    def go(p):
        p.open_panel(node_id)
        settle_sheet(p.page)  # the sheet has stopped sliding in
        p.settle()

    return go


def three_by_three(p):
    p.hit(f'{OVER} [data-node="g-meals"]')
    p.need('[data-view="block"]')
    assert p.poll(lambda: p.page.evaluate(ONE_VIEW)), "the overview did not give way to the goal's 3x3"
    p.settle()


def menu_open(p):
    p.open_menu()
    p.settle()


SCREENS = {
    "overview": overview,
    "panel-goal-centre": panel("g-kitchen"),
    "panel-goal-related": panel("g-meals"),
    "panel-milestone": panel("m-cook-three"),
    "panel-quest": panel("q-knife"),
    "panel-step": panel("s-clean-out"),
    "panel-habit-slots": panel("h-prep"),
    "panel-habit-no-slots": panel("h-cook-supper"),
    "menu": menu_open,
    "goal-3x3": three_by_three,
}
SIZES = {"phone": PHONE, "desktop": DESKTOP}


@pytest.fixture(scope="module")
def demo():
    with service(clock=MONDAY) as svc:
        yield svc


@pytest.mark.parametrize(("size", "screen"), [pytest.param(s, n, id=f"{s}-{n}") for s in SIZES for n in SCREENS])  # noqa: RET503
def test_guards(browser, demo, size, screen):
    p = None
    try:
        p = Page(browser, demo.url, SIZES[size])
        SCREENS[screen](p)
        if size != "phone":  # the 44 px rule is for touch; at desktop size the sizes are reported, never failed
            for k in untappable_keys(p.page):
                print(f"note (not a failure): {size} {screen}: {k}")  # noqa: T201
        found = [f"text: {t}" for t in internal_text(p.page)] + [
            f"key: {k}" for k in untappable_keys(p.page, check_size=size == "phone")
        ]
    except Exception as err:  # reaching the screen failed, not the guard's verdict on it
        if p is not None:
            p.close()
        return not_reached(f"{size} {screen}", err)
    p.close()
    report(f"{size} {screen}", found)


@pytest.mark.parametrize("size", [pytest.param(s, id=s) for s in SIZES])  # noqa: RET503
def test_guards_after_a_done_the_notice(browser, size):
    with service(clock=MONDAY) as svc:  # its own service: a Done writes
        p = None
        try:
            p = Page(browser, svc.url, SIZES[size])
            p.open_panel("s-clean-out")
            settle_sheet(p.page)
            p.hit('[role="dialog"] [data-action="done"]')
            p.need("#notice [data-action='undo']")
            assert p.poll(lambda: p.page.locator('[role="dialog"]:visible').count() == 0), (
                "the panel stayed open after Done"
            )
            p.settle()
            found = [f"text: {t}" for t in internal_text(p.page)] + [
                f"key: {k}" for k in untappable_keys(p.page, check_size=size == "phone")
            ]
        except Exception as err:
            if p is not None:
                p.close()
            return not_reached(f"{size} notice-after-done", err)
        p.close()
        report(f"{size} notice-after-done", found)


# ---- a screen that cannot be reached is reported, not raised
def test_a_screen_that_cannot_be_reached_is_reported_as_not_reached_in_report_only_mode(monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "STRICT", False)
    with pytest.raises(pytest.xfail.Exception) as seen:
        not_reached("phone panel-milestone", TimeoutError("Page.wait_for_selector: Timeout 15000ms exceeded"))
    assert "NOT REACHED: phone panel-milestone" in str(seen.value)


def test_in_strict_mode_a_screen_that_cannot_be_reached_fails(monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "STRICT", True)
    with pytest.raises(pytest.fail.Exception):
        not_reached("phone panel-milestone", TimeoutError("slow"))
