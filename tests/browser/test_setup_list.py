# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Slice 12b7: `Menu` > `Setup questions`, the list of the setup's parts with `Do this now` (Story 7.2, A-36).
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_list.py

Needs the main menu (slice 7d) in the page: `Menu` opens a `[role=menu]` whose rows are `[role=menuitem]`, `Setup questions` among them.

Sources: Story 7.2's last criteria (`Do this now`, A-36) and the script's own rules (`sessions-v2.json`: each part's `needs` and `label`, "No count of
waiting questions is shown anywhere", "After the first monthly revision a part still waiting ... stays under `Setup questions`").
The part ids and labels are read from the script file or the service, never typed.

The DOM contract (the one the open_part helpers of 12d and 12e already tap; the rest is derived):
    the entry          `Menu` (button) then the `Setup questions` menu item (role menuitem), which opens the list
    the list           one row per part `[data-part="<part id>"]`, holding the part's label (`session.label`: `Morning · 1 of 3`)
    a part to do       its needs hold and it is not kept: a button `Do this now` in its row (the only button of the row named so)
    a kept part        its row carries `data-kept="true"` and the word `Kept`, and has no `Do this now` (derived: nothing in the story reopens a kept part)
    a part not offered its needs fail: no row at all (derived: "is not offered")
    Do this now        closes the list and opens the part at its first unanswered question in `#setup`, exactly the screen of its default moment
                       (one visible `[data-question]`, the part's label as the progress mark); with every question answered it opens `#keep`;
                       it sends one `open_session` for that part
    the end            `#keep` with `Keep these answers`; after it the list shows the part kept
    leaving the list   a button `Back` (derived, as on a nested grid) returns to the screen the list was opened from; the focus is on `Menu`
    no count           nothing in the list or on the `Menu` button says how many questions or parts wait
Must-refuse beside must-allow: a part whose needs fail has no row, beside a part whose needs hold that has one; a kept part has no `Do this now`,
beside a part to do that has one; `open_session` on a part whose needs fail is refused, beside the same call on a part whose needs hold.
"""

import json
import re
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from support_setup_app import (
    BROWSER,
    KEEP_BUTTON,
    Sitting,
    blank,
    centre_kept,
    clean,
    entries,
    eventually,
    pages,  # noqa: F401
    part_label,
    save_entries,
    served,
    service,  # noqa: F401
    settings_of,
    squash,
    waiting_after_centre,
)

pytestmark = [pytest.mark.browser, BROWSER]

SCRIPT = json.loads(
    (Path(__file__).resolve().parents[2] / "src" / "intendora" / "content" / "sessions-v2.json").read_text(
        encoding="utf-8"
    )
)
PARTS = {s["id"]: s for s in SCRIPT["sessions"]}
WAITING_WORDS = re.compile(
    r"waiting|remaining|still to|left to|to answer|unanswered|\b\d+\s+(questions?|parts?|to do|left)\b", re.I
)


def simple(part):
    """Parts whose `needs` are only about other parts being kept (no goal in scope, no Habit, no repeat): the tests can decide them alone."""
    needs = PARTS[part]["needs"]
    return set(needs) <= {"kept", "why", "note"} and not PARTS[part].get("repeat")


def offered(kept):
    return [
        i for i in PARTS if simple(i) and i not in kept and all(k in kept for k in PARTS[i]["needs"].get("kept", []))
    ]


def not_offered(kept):
    return [
        i
        for i in PARTS
        if simple(i) and i not in kept and any(k not in kept for k in PARTS[i]["needs"].get("kept", []))
    ]


def role_named(p, name):
    page = p.page
    return (
        page.get_by_role("button", name=name, exact=True)
        .or_(page.get_by_role("link", name=name, exact=True))
        .or_(page.get_by_role("menuitem", name=name, exact=True))
    )


def open_list(p):
    p.tap(p.button("Menu"))
    p.tap(p.page.get_by_role("menuitem", name="Setup questions", exact=True))
    p.expect(p.page.locator("[data-part]").first).to_be_visible()


def row(p, part):
    return p.page.locator(f'[data-part="{part}"]')


def listed(p):
    return p.page.eval_on_selector_all(
        "[data-part]", "els => els.filter(e => e.offsetParent !== null).map(e => e.dataset.part)"
    )


def ring_kept(path):
    sitting = Sitting(path)
    sitting.centre()
    sitting.save("ring")
    sitting.keep("ring")
    return sitting.store, sitting


def post_open(url, part):
    """`open_session` as the page sends it (origin of the service); returns (status, body)."""
    request = urllib.request.Request(  # noqa: S310 (a local test server)
        url + "/api/ops/open_session",
        data=json.dumps({"session": part, "idempotency_key": f"open-{part}-12b7"}).encode(),
        headers={"Content-Type": "application/json", "Origin": url},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request) as r:  # noqa: S310
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.load(e)


# ================================================================ the list
def test_with_only_the_centre_to_do_the_list_offers_the_centre_and_none_of_the_parts_that_need_it(service, pages):
    url, store, _ = service(blank)
    p = pages(url)
    open_list(p)
    shown = listed(p)
    assert "centre" in shown, shown
    p.expect(p.button("Do this now", row(p, "centre"))).to_be_visible()  # must-allow
    for gone in not_offered(set()):  # must-refuse: every part that needs another first
        assert gone not in shown, (gone, shown)
        assert row(p, gone).count() == 0, gone
    assert p.button("Do this now").count() == len(offered(set())) == 1
    clean(p)


def test_each_row_shows_the_label_of_its_part_and_the_parts_whose_needs_hold_have_do_this_now(service, pages):
    url, store, _ = service(centre_kept)
    p = pages(url)
    open_list(p)
    shown = listed(p)
    assert "centre" in shown
    for part in offered({"centre"}):
        assert part in shown, (part, shown)
        assert part_label(url, part) in squash(row(p, part).inner_text()), part
        p.expect(p.button("Do this now", row(p, part))).to_have_count(1)
    for gone in not_offered({"centre"}):  # `start` needs the ring, `how-possible` needs the cost part, and so on
        assert gone not in shown, (gone, shown)
    assert p.button("Do this now").count() == len(offered({"centre"})) >= 5
    clean(p)


def test_a_kept_part_shows_as_kept_with_no_do_this_now_and_the_part_it_made_possible_has_one(service, pages):
    url, store, _ = service(ring_kept)
    kept = {str(k) for k in settings_of(store)["setup_kept"]}
    assert {"centre", "ring"} <= kept
    p = pages(url)
    open_list(p)
    for done in ("centre", "ring"):
        r = row(p, done)
        p.expect(r).to_be_visible()
        assert r.get_attribute("data-kept") == "true", done
        assert "Kept" in r.inner_text(), done
        p.expect(p.button("Do this now", r)).to_have_count(0)  # must-refuse
    for part in offered({"centre", "ring"}):  # must-allow: `start` (needs the ring) is among them
        assert part in listed(p), part
        p.expect(p.button("Do this now", row(p, part))).to_have_count(1)
        assert row(p, part).get_attribute("data-kept") != "true", part
    assert "start" in offered({"centre", "ring"})
    clean(p)


def test_the_list_never_counts_what_waits(service, pages):
    url, store, _ = service(waiting_after_centre("morning-1", "3.1"))  # some answers waiting, many parts to do
    p = pages(url)
    open_list(p)
    list_text = squash(p.page.locator("[data-part]").first.locator("xpath=..").inner_text())
    assert not WAITING_WORDS.search(list_text), list_text
    assert (
        p.page.get_by_role("button", name="Menu", exact=True).count() == 1
    )  # the button's name is `Menu`, with no number after it
    # Choosing the row closed the menu; look at the row again with the menu open: its name carries no count either.
    p.tap(p.page.get_by_role("button", name="Back", exact=True))
    p.tap(p.button("Menu"))
    assert p.page.get_by_role("menuitem", name="Setup questions", exact=True).count() == 1, (
        "the menu row carries no count either"
    )
    clean(p)


# ================================================================ Do this now
def test_do_this_now_opens_the_part_at_its_first_unanswered_question_in_the_setup_screens(service, pages):
    ents = entries("morning-1")
    second = next(e["id"] for e in ents if e["id"] != ents[0]["id"])
    url, store, _ = service(waiting_after_centre("morning-1", second))
    p = pages(url)
    open_list(p)
    p.tap(p.button("Do this now", row(p, "morning-1")))
    p.expect(p.shown).to_have_count(1)
    p.expect(p.q(second)).to_be_visible()  # the first unanswered one, not the first of the part
    assert p.q(ents[0]["id"]).count() == 0 or not p.q(ents[0]["id"]).is_visible()
    assert part_label(url, "morning-1") in squash(p.page.locator("#setup").inner_text())
    assert [str(w["session"]) for w in p.writes("open_session")] == ["morning-1"], p.writes("open_session")
    assert p.page.locator("[data-part]:visible").count() == 0, "the list is closed"
    clean(p)


def test_do_this_now_on_a_part_with_nothing_answered_opens_its_first_question(service, pages):
    url, store, _ = service(centre_kept)
    first = served(url, "morning-2")["questions"][0]["id"]
    p = pages(url)
    open_list(p)
    p.tap(p.button("Do this now", row(p, "morning-2")))
    p.expect(p.shown).to_have_count(1)
    p.expect(p.q(first)).to_be_visible()
    assert [str(w["session"]) for w in p.writes("open_session")] == ["morning-2"]
    clean(p)


def test_a_part_with_every_answer_given_opens_on_keep_and_keeping_it_marks_it_kept_in_the_list(service, pages):
    def build(path):
        store, sitting = centre_kept(path)
        save_entries(store, entries("morning-1"), sitting.ids, sitting.who)
        return store, sitting

    url, store, _ = service(build)
    p = pages(url)
    open_list(p)
    p.tap(p.button("Do this now", row(p, "morning-1")))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.expect(p.button(KEEP_BUTTON)).to_be_visible()
    assert p.shown.count() == 0, "no question on the end screen"
    p.tap(p.button(KEEP_BUTTON))
    assert eventually(lambda: "morning-1" in {str(k) for k in settings_of(store)["setup_kept"]}), settings_of(store)
    assert [str(w["session"]) for w in p.writes("keep_session") if not w.get("dry_run")] == [
        "morning-1"
    ]  # the preview is a dry run
    open_list(p)
    assert row(p, "morning-1").get_attribute("data-kept") == "true"
    p.expect(p.button("Do this now", row(p, "morning-1"))).to_have_count(0)
    p.expect(p.button("Do this now", row(p, "morning-2"))).to_have_count(1)  # twin: a part not kept yet still has it
    clean(p)


# ================================================================ a part whose needs fail
def test_open_session_on_a_part_whose_needs_fail_is_refused_naming_what_is_missing_and_one_whose_needs_hold_is_not(
    service,
):
    url, store, _ = service(blank)
    status, answer = post_open(url, "ring")
    assert 400 <= status < 500 and answer["ok"] is False, (status, answer)
    assert answer["error"]["rule"] == "this_part_needs_another_first", answer
    assert "centre" in answer["error"]["message"].lower(), answer["error"][
        "message"
    ]  # the missing part, in the file's own words
    assert answer["error"]["nothing_written"] is True
    assert "ring" not in {str(k) for k in (settings_of(store) or {}).get("setup_opened") or []}
    url2, store2, _ = service(centre_kept, name="kept")  # twin: the same call once the centre is kept
    status, answer = post_open(url2, "ring")
    assert status == 200 and answer["ok"] is True, (status, answer)
    assert "ring" in {str(k) for k in settings_of(store2)["setup_opened"]}


# ================================================================ leaving
def test_back_closes_the_list_and_returns_to_the_grid_with_the_focus_on_menu(service, pages):
    url, store, _ = service(ring_kept)
    p = pages(url)
    grid = p.page.locator('[role="grid"]:visible')
    p.expect(grid.first).to_be_visible()
    open_list(p)
    assert grid.count() == 0 or not grid.first.is_visible(), "the list stands in place of the grid"
    p.tap(p.button("Back"))
    p.expect(p.page.locator("[data-part]:visible")).to_have_count(0)
    p.expect(grid.first).to_be_visible()
    p.expect(p.button("Menu")).to_be_focused()
    assert p.writes("open_session") == [], "looking at the list opens nothing"
    clean(p)


def test_opening_the_list_opens_nothing_and_reading_it_makes_no_write(service, pages):
    url, store, _ = service(centre_kept)
    before = {str(k) for k in settings_of(store).get("setup_opened") or []}
    p = pages(url)
    open_list(p)
    assert p.write_requests() == [], p.write_requests()
    assert {str(k) for k in settings_of(store).get("setup_opened") or []} == before
    clean(p)
