# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""`Setup questions` is in the menu whenever any part is offered and not yet kept, not only while a part is due this very day. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_row_any_part.py

The fault (rehearsal, day 7; the review moments of build/setup-row-any-part make that day a review day, so the tests use day 4, where nothing is due): `header.setup.parts` lists "First weekly review" and later parts as offered and not kept, but `next_session` is null, so menu.js (which lists the row
only while setup is incomplete or `next_session` is set) shows no `Setup questions`. The spec (experience/00-setup-overview.md, lines 53 and 56) says a person can open any part whose
needs hold with `Do this now` from `Setup questions`, and a part still waiting "stays under Setup questions".

Criteria (derived):
    row shown          setup complete, `next_session` null, at least one part offered and not kept (`header.setup.parts`): `Menu` lists `Setup questions`, phone and desktop
    the list           offers that part (`[data-part="cost-and-obstacles"]`) with `Do this now`, which opens it
    must-refuse        every part kept (no part offered), setup complete, nothing waiting: no row
    must-allow         setup not complete: the row shows; a part waiting at its moment (`next_session` set): the row shows
"""

import json
import re
from datetime import timedelta

import pytest
from support_setup_app import (
    BROWSER,
    DESKTOP,
    NOW_MON,
    PHONE,
    Sitting,
    centre_kept,
    clean,
    get_json,
    pages,  # noqa: F401
    service,  # noqa: F401
)
from support_setup_drafts_and_tools import (  # noqa: E402  (support_setup_app puts the service helpers on the path)
    body,
    set_setting,
)
from support_setup_drafts_and_tools import save as raw_save  # noqa: E402

from conftest import mod  # noqa: E402

pytestmark = [pytest.mark.browser, BROWSER]

NOW_DAY_4 = NOW_MON + timedelta(days=3)  # fewer than 5 days after the sitting: no weekly review moment can be due
NOW_TUE = NOW_MON + timedelta(days=1)
PART = "cost-and-obstacles"  # the first part of the first weekly review: needs only the centre, so it is offered from the start
SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]


def past_the_mornings(path):
    """The first sitting kept to its end, the first day opened, the three mornings and the quiet-day part kept: on day 4 nothing is due at its moment, yet the weekly parts are offered and not kept."""
    s = Sitting(path)
    s.through("routine:new:4.1.1")
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
    kept = s.store.query("MATCH (x:Settings {key:'settings'}) RETURN x.setup_kept AS k")[0]["k"]
    set_setting(s.store, "setup_kept", [*kept, "morning-1", "morning-2", "morning-3", "quiet-day"])
    return s.store, s


def header_setup(url):
    return get_json(url, "/api/day")["header"]["setup"]


def premise(url):
    setup = header_setup(url)
    offered = [p["id"] for p in setup["parts"] if p["offered"] and not p["kept"]]
    assert setup["complete"] is True and setup["next_session"] is None, setup
    assert PART in offered, offered
    return setup


def open_menu(p):
    p.tap(p.page.get_by_role("button", name="Menu", exact=True))
    p.expect(p.page.locator("#main-menu")).to_be_visible()


def setup_row(p):
    return p.page.locator("#main-menu").get_by_role("menuitem", name="Setup questions", exact=True)


@pytest.mark.parametrize("size", SIZES)
def test_the_menu_lists_setup_questions_when_a_part_is_offered_though_nothing_is_due_today(service, pages, size):
    url, _, _ = service(past_the_mornings, now=NOW_DAY_4)
    premise(url)
    p = pages(url, size=size)
    open_menu(p)
    p.expect(setup_row(p)).to_have_count(1)
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_the_list_offers_the_weekly_part_with_do_this_now_which_opens_it(service, pages, size):
    url, _, _ = service(past_the_mornings, now=NOW_DAY_4)
    premise(url)
    p = pages(url, size=size)
    open_menu(p)
    p.tap(setup_row(p))
    row = p.page.locator(f'[data-part="{PART}"]')
    p.expect(row).to_be_visible()
    p.expect(row).not_to_have_attribute("data-kept", "true")
    p.tap(p.button("Do this now", row))
    p.expect(p.shown).to_have_count(1)
    assert [str(w["session"]) for w in p.writes("open_session")] == [PART], p.writes("open_session")
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_with_every_part_kept_there_is_no_setup_questions_row(service, pages, size):
    """Must-refuse. The first weekly review's second part is repeatable without end in the real data, so the header can never show every part kept: the page is given, in its HTML, a day whose header does."""
    url, _, _ = service(past_the_mornings, now=NOW_DAY_4)
    premise(url)
    p = pages(url, size=size, load=False)

    def all_kept(
        route,
    ):  # the day the page holds is the one built into its HTML (`<script id="day">`): serve that day with every part kept
        response = route.fetch()

        def rewrite(found):
            day = json.loads(found.group(2))
            for part in day["header"]["setup"]["parts"]:
                part["offered"], part["kept"] = False, True
            return found.group(1) + json.dumps(day).replace("</", "<\\/") + found.group(3)

        html = re.sub(
            r'(<script type="application/json" id="day">)(.*?)(</script>)',
            rewrite,
            response.text(),
            count=1,
            flags=re.S,
        )
        assert '"offered": true' not in html.split('id="day">', 1)[1].split("</script>", 1)[0], (
            "the day was not rewritten"
        )
        route.fulfill(response=response, body=html)

    p.page.route("**/app", all_kept)
    p.load()
    open_menu(p)
    p.expect(setup_row(p)).to_have_count(0)  # must-refuse
    p.expect(p.page.locator("#main-menu").get_by_role("menuitem", name="Low-capacity day", exact=True)).to_have_count(
        1
    )  # twin: the menu itself is there
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_before_setup_is_complete_the_menu_still_lists_setup_questions(service, pages, size):
    url, _, _ = service(centre_kept, now=NOW_MON)
    assert header_setup(url)["complete"] is False
    p = pages(url, size=size)
    open_menu(p)
    p.expect(setup_row(p)).to_have_count(1)  # must-allow: as today
    clean(p)


def test_a_part_waiting_at_its_moment_still_shows_the_row(service, pages):
    def day_1(path):
        s = Sitting(path)
        s.through("routine:new:4.1.1")
        raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
        mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
        return s.store, s

    url, _, _ = service(day_1, now=NOW_TUE)
    assert header_setup(url)["next_session"] == "morning-1"
    p = pages(url)
    open_menu(p)
    p.expect(setup_row(p)).to_have_count(1)  # must-allow: the day-1 fix holds
    clean(p)
