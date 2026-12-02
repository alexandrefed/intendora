# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""The morning strip offers the setup theme of the day (setup version 2.0, decision 0012). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_strip_setup_theme.py

Source: experience/04-daily-use.md line 18 ("After its first line, the strip offers one short theme a morning on each of the first three mornings after the first sitting: day 1 `What has worked before`,
day 2 `What did not work out`, day 3 `Who else it is for` ... Never two in one morning ... `Not now` brings it back at the next such moment and records nothing. Each theme ends on its own `Keep these answers`
in the strip, and the person can open any of them earlier with `Do this now` from `Setup questions`. Nothing in the strip counts themes or mentions the ones not done") and 00-setup-overview.md lines 53 to 57
(a part offered by itself is never pushed; `Not now` brings it back and records nothing).

The server half exists: `header.morning_strip.setup_theme` = {"session": "morning-N", "label": "Morning · N of 3"} when the waiting part is a morning theme, else null. The theme's title is NOT in that field;
the part's own title is served by GET /api/setup/script?session=morning-N as `session.title`, which the page can read (one read, no server change).

DOM contract the builder implements (derived; the tests rely on exactly this):
    the theme        inside `section#strip`, visible without opening the folded lines (not inside `#strip-lines`), after `#strip-first` in the document, showing the part's own title as served
    its keys         inside `#strip`: a button `Do this now` (opens the same part as `Do this now` in `Setup questions`: one `open_session` write for it) and a button `Not now`
    Not now          takes the theme off the strip and sends no write of the person's; the rest of the strip is as before
    no theme         when no morning theme waits (day 0, or the three mornings kept): none of the above is in the strip, and nothing in the strip counts or names a theme not done
    sizes            keys at least 44 px tall and wide at 390 by 844; the page never scrolls sideways
"""

from datetime import timedelta

import pytest
from support_setup_app import (
    BROWSER,
    DESKTOP,
    KEEP_BUTTON,
    NOW_MON,
    PHONE,
    Sitting,
    clean,
    entries,
    eventually,
    get_json,
    pages,  # noqa: F401
    save_entries,
    served,
    service,  # noqa: F401
    settings_of,
)
from support_setup_drafts_and_tools import body
from support_setup_drafts_and_tools import save as raw_save

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
THEMES = {1: "What has worked before", 2: "What did not work out", 3: "Who else it is for"}
DAYS = [pytest.param(n, id=f"day-{n}") for n in (1, 2, 3)]


# ---------------------------------------------------------------- stores
def sitting_with(mornings_kept=0, drafts_for=None):
    """`build(path)`: the first sitting kept and the first day opened; the first `mornings_kept` morning themes kept; with `drafts_for`, the AI has saved that part's answers (not kept)."""

    def build(path):
        s = Sitting(path)
        s.through("routine:new:4.1.1")
        raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
        mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
        for i in range(1, mornings_kept + 1):
            s.save(f"morning-{i}")
            s.keep(f"morning-{i}")
        if drafts_for:
            save_entries(s.store, entries(drafts_for), s.ids, s.who)
        return s.store, s

    return build


def day_n(n):
    return NOW_MON + timedelta(days=n)  # day 0 is the day the first sitting ended


def at_morning(service, n, drafts=False):
    """Morning `n` of the three: the n-1 before it kept, the clock on day n (day 1 to 3 as the days go, as long as each theme was done the morning it came)."""
    part = f"morning-{n}"
    return service(sitting_with(n - 1, part if drafts else None), now=day_n(n))


# ---------------------------------------------------------------- the page
def strip_of(p):
    return p.page.locator("section#strip")


def theme_comes_after_first_line(p, title):
    return p.page.evaluate(
        """(title) => {
            const strip = document.querySelector('section#strip');
            const first = strip && strip.querySelector('#strip-first');
            const lines = strip && strip.querySelector('#strip-lines');
            if (!first) return 'no #strip-first';
            const walker = document.createTreeWalker(strip, NodeFilter.SHOW_TEXT);
            let found = null;
            while (walker.nextNode()) {
                const t = walker.currentNode;
                if (t.textContent.includes(title)) { found = t.parentElement; break; }
            }
            if (!found) return 'title not in the strip';
            if (lines && lines.contains(found)) return 'title is inside the folded lines';
            if (first.contains(found)) return 'title is inside the first line itself';
            return (first.compareDocumentPosition(found) & Node.DOCUMENT_POSITION_FOLLOWING) ? 'ok' : 'title comes before the first line';
        }""",
        title,
    )


def keys_ok_size(p, names):
    for name in names:
        box = p.button(name, strip_of(p)).bounding_box()
        assert box and box["height"] >= 44 and box["width"] >= 44, (name, box)


def no_sideways_scroll(p):
    assert p.page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth")


def strip_text(p):
    return " ".join(strip_of(p).inner_text().split())


def first_title(url):
    """Read before the page opens: once the page has shown the strip the day no longer carries it."""
    return get_json(url, "/api/day")["header"]["morning_strip"]["first_today"]["title"]


def other_lines_intact(p, title):
    """The strip's own lines: the first line, the one toggle, the one closing key."""
    p.expect(strip_of(p).locator("#strip-first")).to_contain_text(f"First today: {title}.")
    p.expect(p.button("Done", strip_of(p))).to_have_count(1)
    p.expect(strip_of(p).locator('button[data-action="strip_lines"]')).to_have_count(1)
    p.expect(strip_of(p).locator('button[data-action="skip_strip"]')).to_have_count(1)
    p.expect(strip_of(p).locator("#strip-lines")).to_be_hidden()


# ================================================================ must-refuse first, each with its must-allow beside it
@pytest.mark.parametrize("size", SIZES)
def test_day_0_the_strip_shows_no_theme_and_keeps_its_other_lines(service, pages, size):
    url, _, _ = service(sitting_with(0), now=day_n(0))  # the day the sitting ended: no theme is due
    assert get_json(url, "/api/day")["header"]["morning_strip"]["setup_theme"] is None
    first = first_title(url)
    p = pages(url, size=size)
    p.expect(strip_of(p)).to_be_visible()  # must-allow: the strip is there
    other_lines_intact(p, first)
    p.expect(p.button("Do this now", strip_of(p))).to_have_count(0)  # must-refuse: no key to open a part
    p.expect(p.button("Not now", strip_of(p))).to_have_count(0)
    for title in THEMES.values():
        assert title not in strip_text(p), title
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_with_the_three_mornings_kept_the_strip_shows_no_theme_and_keeps_its_other_lines(service, pages, size):
    url, _, _ = service(sitting_with(3), now=day_n(4))
    header = get_json(url, "/api/day")["header"]
    assert header["morning_strip"] is not None and header["morning_strip"]["setup_theme"] is None, header[
        "morning_strip"
    ]  # the premise
    first = first_title(url)
    p = pages(url, size=size)
    p.expect(strip_of(p)).to_be_visible()  # must-allow: the strip is there
    other_lines_intact(p, first)
    p.expect(p.button("Do this now", strip_of(p))).to_have_count(0)  # must-refuse
    p.expect(p.button("Not now", strip_of(p))).to_have_count(0)
    for title in THEMES.values():
        assert title not in strip_text(p), title
    clean(p)


# ================================================================ the offer
@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("n", DAYS)
def test_the_strip_offers_the_days_own_theme_after_its_first_line_with_a_key_and_not_now(service, pages, n, size):
    url, _, _ = at_morning(service, n)
    header = get_json(url, "/api/day")["header"]
    assert header["morning_strip"]["setup_theme"]["session"] == f"morning-{n}", header[
        "morning_strip"
    ]  # the premise (server half)
    title = served(url, f"morning-{n}")["session"]["title"]
    assert title == THEMES[n], title  # the spec's words, as the script serves them
    first_title(url)
    p = pages(url, size=size)
    p.expect(strip_of(p)).to_be_visible()
    p.expect(strip_of(p).get_by_text(title)).to_be_visible()  # visible without opening the folded lines
    assert theme_comes_after_first_line(p, title) == "ok", theme_comes_after_first_line(p, title)
    p.expect(p.button("Do this now", strip_of(p))).to_have_count(1)
    p.expect(p.button("Not now", strip_of(p))).to_have_count(1)
    for other in (t for k, t in THEMES.items() if k != n):  # one theme a morning, and nothing about the ones not done
        assert other not in strip_text(p), other
    if size == PHONE:
        keys_ok_size(p, ["Do this now", "Not now"])
    no_sideways_scroll(p)
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_the_offer_leaves_the_strips_other_lines_unchanged(service, pages, size):
    url, _, _ = at_morning(service, 1)
    first = first_title(url)
    p = pages(url, size=size)
    p.expect(strip_of(p).get_by_text(THEMES[1])).to_be_visible()  # the theme is there ...
    other_lines_intact(
        p, first
    )  # ... and the first line, the one toggle and the closing key are as in the morning strip tests
    p.tap(strip_of(p).locator('button[data-action="strip_lines"]'))
    p.expect(strip_of(p).locator("#strip-lines")).to_be_visible()
    for words in (
        "How did you sleep? One line, or skip.",
        "Yesterday, what went well, and why?",
        "If you could live yesterday again, what would you do differently?",
    ):
        p.expect(strip_of(p).get_by_text(words)).to_have_count(1)
    clean(p)


# ================================================================ the key opens the part
@pytest.mark.parametrize("size", SIZES)
def test_the_key_opens_morning_1_the_same_part_as_do_this_now_in_setup_questions(service, pages, size):
    url, _, _ = at_morning(service, 1)
    first_title(url)
    p = pages(url, size=size)
    p.tap(p.button("Do this now", strip_of(p)))
    p.expect(p.shown).to_have_count(1)  # no drafts: the part opens on its first question
    assert [str(w["session"]) for w in p.writes("open_session")] == ["morning-1"], p.writes("open_session")
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_with_the_ais_drafts_saved_the_key_reaches_keep_showing_them_and_keep_keeps_them(service, pages, size):
    url, store, _ = at_morning(service, 1, drafts=True)
    assert "morning-1" not in {str(k) for k in settings_of(store)["setup_kept"]}
    first_title(url)
    p = pages(url, size=size)
    p.tap(p.button("Do this now", strip_of(p)))
    p.expect(p.page.locator("#keep")).to_be_visible()
    assert p.page.locator("#keep [data-key]").count() > 0  # the drafts are shown
    p.tap(p.button(KEEP_BUTTON))
    assert eventually(lambda: "morning-1" in {str(k) for k in settings_of(store)["setup_kept"]}), settings_of(store)
    assert [str(w["session"]) for w in p.writes("keep_session") if not w.get("dry_run")] == [
        "morning-1"
    ]  # the preview is a dry run
    clean(p)


# ================================================================ Not now
@pytest.mark.parametrize("size", SIZES)
def test_not_now_takes_the_theme_off_the_strip_and_records_nothing(service, pages, size):
    url, store, _ = at_morning(service, 1)
    first = first_title(url)
    p = pages(url, size=size)
    p.expect(strip_of(p).get_by_text(THEMES[1])).to_be_visible()
    before = settings_of(store)
    p.tap(p.button("Not now", strip_of(p)))
    p.expect(strip_of(p).get_by_text(THEMES[1])).to_have_count(0)
    p.expect(p.button("Do this now", strip_of(p))).to_have_count(0)
    assert p.write_requests() == [], (
        p.write_requests()
    )  # no write of the person's (the strip's own note_shown is not one)
    assert settings_of(store) == before  # nothing recorded: not kept, not passed
    other_lines_intact(p, first)  # must-allow: the rest of the strip is as before
    clean(p)
