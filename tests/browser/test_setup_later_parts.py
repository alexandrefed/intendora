# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""After the first sitting, the later parts stay reachable from `Menu` > `Setup questions` on the page. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_later_parts.py

The fault (rehearsal, day 1): once the first sitting is kept the header says setup is complete, yet morning 1 comes at its moment and the first-day screen tells the person
"To answer any of them now: Setup questions, in the menu". menu.js lists `Setup questions` only while setup is not complete, so on day 1 the row is gone and an AI's saved drafts
for morning 1 cannot be kept from the page. The header already names the waiting part (`header.setup.next_session`, "morning-1" on day 1).

Criteria (derived):
    row shown          setup complete and a part waiting at its moment (`header.setup.next_session` set): `Menu` lists `Setup questions`, at 390 by 844 and on desktop
    the list           offers that part (`[data-part="morning-1"]`) with `Do this now`; with the AI's drafts saved it opens `#keep` showing them, and `Keep these answers` keeps them
    day 0              setup complete, nothing due at its moment (`next_session` null), a later part offered and not kept: the row shows (the no-row case is test_setup_row_any_part.py's)
    must-allow         setup not complete: the row shows
    probe              the header's `parts` offers morning-1 once setup is complete (the list reads it; nothing else may be needed)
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
    centre_kept,
    clean,
    entries,
    eventually,
    get_json,
    pages,  # noqa: F401
    save_entries,
    service,  # noqa: F401
    settings_of,
)
from support_setup_drafts_and_tools import body
from support_setup_drafts_and_tools import save as raw_save

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

NOW_TUE = NOW_MON + timedelta(days=1)
PART = "morning-1"
SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]


# ---------------------------------------------------------------- stores
def after_first_sitting(drafts=False):
    """`build(path)`: the first sitting kept to its end and the first day opened (as the service test of the header builds it); with `drafts`, the AI has saved morning 1's answers."""

    def build(path):
        s = Sitting(path)
        s.through("routine:new:4.1.1")
        raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
        mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
        if drafts:
            save_entries(s.store, entries(PART), s.ids, s.who)
        return s.store, s

    return build


# ---------------------------------------------------------------- the page
def header_setup(url):
    return get_json(url, "/api/day")["header"]["setup"]


def open_menu(p):
    p.tap(p.page.get_by_role("button", name="Menu", exact=True))
    p.expect(p.page.locator("#main-menu")).to_be_visible()


def setup_row(p):
    return p.page.locator("#main-menu").get_by_role("menuitem", name="Setup questions", exact=True)


# ================================================================ the row
@pytest.mark.parametrize("size", SIZES)
def test_the_menu_lists_setup_questions_on_day_1_when_a_part_is_waiting(service, pages, size):
    url, _, _ = service(after_first_sitting(), now=NOW_TUE)
    setup = header_setup(url)
    assert setup["complete"] is True and setup["next_session"] == PART, (
        setup
    )  # the premise: complete, and morning 1 is waiting
    p = pages(url, size=size)
    open_menu(p)
    p.expect(setup_row(p)).to_have_count(1)
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_the_menu_lists_setup_questions_on_the_sittings_day_because_a_later_part_is_offered(service, pages, size):
    url, _, _ = service(
        after_first_sitting(), now=NOW_MON
    )  # the day the sitting ended: nothing is due at its moment, yet later parts are offered
    setup = header_setup(url)
    assert setup["complete"] is True and setup["next_session"] is None, setup
    assert any(part["offered"] and not part["kept"] for part in setup["parts"]), (
        setup
    )  # any part offered and not kept: the row stays
    p = pages(url, size=size)
    open_menu(p)
    p.expect(setup_row(p)).to_have_count(1)  # the no-row case (every part kept) is in test_setup_row_any_part.py
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_before_setup_is_complete_the_menu_still_lists_setup_questions(service, pages, size):
    url, _, _ = service(centre_kept, now=NOW_MON)
    assert header_setup(url)["complete"] is False
    p = pages(url, size=size)
    open_menu(p)
    p.expect(setup_row(p)).to_have_count(1)  # must-allow: as today
    clean(p)


# ================================================================ the list and Keep
def test_the_header_offers_morning_1_once_setup_is_complete(service):
    """Probe: the list reads `setup.parts`; if this fails, menu.js alone is not enough."""
    url, _, _ = service(after_first_sitting(), now=NOW_TUE)
    parts = {part["id"]: part for part in header_setup(url)["parts"]}
    assert PART in parts and parts[PART].get("offered"), sorted(parts)


@pytest.mark.parametrize("size", SIZES)
def test_the_list_offers_morning_1_with_do_this_now_which_opens_the_part(service, pages, size):
    url, _, _ = service(after_first_sitting(), now=NOW_TUE)
    p = pages(url, size=size)
    open_menu(p)
    p.tap(setup_row(p))
    row = p.page.locator(f'[data-part="{PART}"]')
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.shown).to_have_count(1)  # no drafts: the part opens on its first question
    assert [str(w["session"]) for w in p.writes("open_session")] == [PART], p.writes("open_session")
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_with_the_ais_drafts_saved_the_part_reaches_keep_showing_them_and_keep_keeps_them(service, pages, size):
    url, store, _ = service(after_first_sitting(drafts=True), now=NOW_TUE)
    assert PART not in {str(k) for k in settings_of(store)["setup_kept"]}
    p = pages(url, size=size)
    open_menu(p)
    p.tap(setup_row(p))
    row = p.page.locator(f'[data-part="{PART}"]')
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.page.locator("#keep")).to_be_visible()
    assert p.page.locator("#keep [data-key]").count() > 0  # the drafts are shown
    assert p.shown.count() == 0, "no question on the end screen"
    p.tap(p.button(KEEP_BUTTON))
    assert eventually(lambda: PART in {str(k) for k in settings_of(store)["setup_kept"]}), settings_of(store)
    assert [str(w["session"]) for w in p.writes("keep_session") if not w.get("dry_run")] == [
        PART
    ]  # the preview is a dry run
    clean(p)
