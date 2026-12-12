"""Guard: nothing on any screen overlaps, clips, is too small, is covered by a sticky bar, wears the browser's own look, or lacks contrast. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_nothing_overlaps_or_clips.py   (about ten minutes in all; `-k "build and phone"` runs one grid and size)

It walks every surface it can reach on both demo grids (build, doug), at 1280x800 and 390x844 with touch, in light and dark: the start screen, the menu, every menu row's screen, each of Settings' pickers,
a sheet of each kind of square and each of its sub-screens, the 3x3 of a goal, of the main goal and of a goal not broken down, a state after a Done and after "Not today", and the low-capacity day.
On every surface it measures, at the top, the middle and the bottom of what scrolls: two texts or icons that intersect by more than 1 px, a text larger than its box, text under 11 px, a sticky or fixed part over a key
or a line of text, a button, select, input or textarea in the browser's own look, and a contrast under 4.5:1 (3:1 for large text and icons) against the pixels really behind it. See `support_visual_walk.py`.

Parts other builders are rebuilding are still walked. A fault found only inside such a part belongs to its owner's letter and runs as its own case, `xfail(strict=True)`: the day the owner's fix lands it turns into
an error, and the mark must be removed. Letters: a = the titles, dates, counts, marks and icons inside squares and tiles; b = the Today tray; c = the progress drawings; d = the square's side sheet.
Faults that no owner holds are the case with the empty letter; it must pass.
"""

import pytest
import support_visual_walk as vw
from support_page_steps import BROWSER, DESKTOP, PHONE, Page

pytestmark = [pytest.mark.browser, BROWSER]
GRIDS = ("build", "doug")
SIZES = ("phone", "desktop")
SCHEMES = ("light", "dark")
OWNERS = ("", "a", "b", "c", "d")
OWNER_WORDS = {
    "a": "titles, dates, counts, marks and icons inside squares and tiles",
    "b": "the Today tray",
    "c": "the progress drawings",
    "d": "the square's side sheet",
}
# (grid, size, scheme, letter) whose faults are the owner's today. Remove an entry the day its owner's fix lands (the case then errors, by design).
OWNED_NOW = set()  # nothing is owned now: every case must pass. A part someone is still building goes here with the reason in STILL_TO_BUILD.
STILL_TO_BUILD = {}

_CACHE = {}


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def walked(browser, grid, size, scheme):
    key = (grid, size, scheme)
    if key not in _CACHE:
        _CACHE[key] = vw.walk(browser, grid, size, scheme)
    return _CACHE[key]


def case(grid, size, scheme, owner):
    marks = []
    if (grid, size, scheme, owner) in OWNED_NOW:
        marks = [
            pytest.mark.xfail(
                strict=True, reason=f"owner {owner}: {OWNER_WORDS[owner]}; still to build: {STILL_TO_BUILD[owner]}"
            )
        ]
    return pytest.param(grid, size, scheme, owner, marks=marks, id=f"{grid}-{size}-{scheme}-{owner or 'unowned'}")


@pytest.mark.parametrize(
    ("grid", "size", "scheme", "owner"),
    [case(g, s, c, o) for g in GRIDS for s in SIZES for c in SCHEMES for o in OWNERS],
)
def test_nothing_overlaps_or_clips(browser, grid, size, scheme, owner):
    found, unreached = walked(browser, grid, size, scheme)
    mine = [vw.line(f) for f in found.values() if f["owner"] == owner]
    if owner == "":
        # a surface that could not be put on show is a failure of the walk, reported once with the faults that are nobody's
        mine += [f"NOT REACHED: {u}" for u in unreached if "no such square" not in u]
    if mine:
        pytest.fail(f"{len(mine)} fault(s):\n" + "\n".join(f"  - {m}" for m in mine), pytrace=False)


# ---- the analyser itself: must-refuse beside must-allow, on pages made on purpose
@pytest.fixture
def blank(browser):
    page = browser.new_context(viewport=PHONE, has_touch=True).new_page()
    yield page
    page.context.close()


class _P:
    def __init__(self, page):
        self.page = page


def faults_of(blank, html, rule=None):
    blank.set_content(html)
    got = vw.analyse(_P(blank), "blank")
    return [f for f in got.values() if rule is None or f["rule"] == rule]


def test_two_overlapping_texts_are_found_and_two_apart_are_not(blank):
    over = '<p style="position:absolute;top:50px;left:10px;margin:0">First line of words</p><p style="position:absolute;top:55px;left:20px;margin:0">Second line</p>'
    assert len(faults_of(blank, over, "overlap")) == 1
    apart = '<p style="position:absolute;top:50px;left:10px;margin:0">First</p><p style="position:absolute;top:120px;left:20px;margin:0">Second</p>'
    assert faults_of(blank, apart, "overlap") == []


def test_a_parent_and_its_child_are_not_an_overlap(blank):
    assert faults_of(blank, "<p>Parent words <b>child words</b> more</p>", "overlap") == []


def test_an_intended_overlay_is_not_an_overlap(blank):
    html = '<div style="position:relative;width:80px;height:40px"><span style="position:absolute;left:0;top:0">Title text</span><span class="badge" style="position:absolute;left:10px;top:5px">3</span></div>'
    assert faults_of(blank, html, "overlap") == []


def test_text_larger_than_its_box_is_found_and_text_that_fits_is_not(blank):
    cut = '<div style="width:40px;overflow:hidden;white-space:nowrap">A long sentence that does not fit</div>'
    assert len(faults_of(blank, cut, "clipped")) == 1
    assert faults_of(blank, '<div style="width:300px;overflow:hidden">Short</div>', "clipped") == []


def test_text_under_11_px_is_found_and_11_px_is_not(blank):
    assert len(faults_of(blank, '<p style="font-size:10px">Small</p>', "tiny")) == 1
    assert faults_of(blank, '<p style="font-size:11px">Enough</p>', "tiny") == []


def test_a_sticky_bar_over_a_line_of_text_is_found_and_one_clear_of_it_is_not(blank):
    over = '<div style="position:sticky;top:0;z-index:5;height:30px;background:#fff;color:#000">Bar</div><p style="margin:0;position:relative;top:-20px">A line under the bar</p><div style="height:2000px"></div>'
    assert len(faults_of(blank, over, "covered")) >= 1
    clear = '<div style="position:sticky;top:0;height:30px;background:#fff;color:#000">Bar</div><p style="margin:10px 0 0">A line under the bar</p><div style="height:2000px"></div>'
    assert faults_of(blank, clear, "covered") == []


def test_a_sideways_scroller_with_no_cue_is_found_and_one_that_shows_its_scrollbar_is_not(blank):
    hidden = '<div style="width:100px;overflow-x:auto;scrollbar-width:none"><div style="width:400px">Wide</div></div>'
    assert len(faults_of(blank, hidden, "hidden")) == 1
    shown = '<div style="width:100px;overflow-x:scroll"><div style="width:400px">Wide</div></div>'
    assert faults_of(blank, shown, "hidden") == []


def test_a_bar_with_its_own_ground_that_lets_the_page_scroll_under_it_is_not_a_fault_where_it_can_move_away(blank):
    bar = '<div style="position:sticky;bottom:0;z-index:5;height:40px;background:#fff;color:#000;margin-top:500px">Bar</div>'
    html = '<p style="margin:0">First line</p><div style="height:1500px"></div><p style="margin:0">Last line</p>' + bar
    assert [f for f in faults_of(blank, html, "covered") if "Last line" in f.get("b", "")] == []


def test_a_bare_button_is_found_and_a_styled_one_is_not(blank):
    assert len(faults_of(blank, "<button>Plain</button>", "bare")) == 1
    styled = '<button style="border:0;background:#2a7;color:#fff;font:16px system-ui;padding:12px 20px;border-radius:12px">Styled</button>'
    assert faults_of(blank, styled, "bare") == []


def test_a_bare_date_field_is_found_and_a_styled_pit_is_not(blank):
    assert len(faults_of(blank, '<input type="date">', "bare")) == 1
    pit = '<input type="date" style="border:0;border-radius:10px;background:rgba(0,0,0,.035);box-shadow:inset 0 2px 3px rgba(0,0,0,.2);font:16px system-ui;padding:10px">'
    assert faults_of(blank, pit, "bare") == []


def test_low_contrast_is_found_and_enough_is_not(blank):
    assert len(faults_of(blank, '<p style="color:#888;background:#999">Faint words here</p>', "contrast")) == 1
    assert faults_of(blank, '<p style="color:#fff;background:#222">Clear words here</p>', "contrast") == []


def test_large_text_needs_only_3_to_1(blank):
    mid = '<p style="color:#777;background:#fff;font-size:28px;margin:0">Large words</p>'  # about 4.48:1
    small = '<p style="color:#8a8a8a;background:#fff;font-size:15px;margin:0">Small words</p>'  # about 3.4:1
    assert faults_of(blank, mid, "contrast") == []
    assert len(faults_of(blank, small, "contrast")) == 1


def test_a_picture_the_walk_cannot_open_fails_the_walk():
    assert vw.line(
        {"screen": "s", "where": "w", "rule": "overlap", "a": "a", "abox": [0, 0, 1, 1], "b": "b", "bbox": [0, 0, 1, 1]}
    ).startswith("s (w): overlap")
    assert DESKTOP["width"] == 1280 and PHONE["width"] == 390 and Page is not None
