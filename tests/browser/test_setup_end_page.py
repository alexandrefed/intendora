# ruff: noqa: F811  (the fixtures `service` and `pages` are used by name)
"""Lane A of 0.3.9: the page and the AI say one thing at the end of the setup. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Written by the tester before the build; no builder edits it.

Run:  lockf -k /tmp/intendora-mac-tests.lock env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest -q -p no:cacheprovider tests/browser/test_setup_end_page.py

Pinned (A-1): a page showing "Not set up yet" drops the line, with no reload, when the AI finishes the setup and the page comes back to the front;
a setup finished on the setup screen shows the grid and no such line. The setup is invented: one pillar, every answer given but one text question.
"""

import pytest
from support_setup_app import BROWSER, DESKTOP, NOW_MON, PHONE, pages, service  # noqa: F401
from support_setup_end import EVERY_DAY, WEDNESDAY, sitting

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
LINE = ".not-set-up"
LAST = ("Habit", "minimum")
MINIMUM = "One line, however tired"


def one_answer_left(folder):
    """A one-pillar setup with every answer given but one text question (the smallest version of its Habit); returns (store, the sitting)."""
    made = sitting(folder.parent, pillars=1, name=folder.name, stop_at=LAST, tomorrow_first=True)
    world = made.world
    habit = made.stopped["save"]["id"]
    milestone = next(n for n in world.state()["nodes"] if n["type"] == "Milestone")["id"]
    world.ai({"id": milestone, "fields": {"target_date": "2027-02-07"}})
    world.ai({"id": habit, "fields": {"when_where": "After coffee", "schedule": list(EVERY_DAY)}})
    world.ai({"id": "settings", "fields": {"review_weekday": "monday"}})
    world.ai(
        {"id": "settings", "fields": {"worst_day": [habit]}}
    )  # the worst-day list ends the sitting once: given here, so one question is left
    nxt = world.needs()["next"]
    assert nxt["save"] == made.stopped["save"], (
        f"one question should be left, the Habit's smallest version: {nxt['save']}"
    )
    return world.store, made


def without_an_ai(build):
    """The same store with its AI disconnected: the page then says to start a setup that is going on (an AI connected, it folds that to one line)."""

    def made(folder):
        store, sitting_made = build(folder)
        connection = sitting_made.world.connection
        out = mod("ops.connections").revoke_ai(store, {"connection_id": connection}, actor="person", via="web")
        assert out["ok"], out
        return store, sitting_made

    return made


def open_page(pages, url, size, seen=False):
    p = pages(url, size=size, load=False)
    if seen:  # a person who already saw the first day's opening: the screen goes back to the grid instead of reloading
        p.page.add_init_script("localStorage.setItem('intendora:first-day-seen', '1')")
    p.load()
    p.page.wait_for_selector("#board, .board, main", state="attached")
    return p


@pytest.mark.parametrize("size", SIZES)
def test_the_not_set_up_line_goes_when_the_ai_finishes_the_setup_and_the_page_comes_back_to_the_front(
    service, pages, size
):
    url, _store, built = service(one_answer_left, now=WEDNESDAY)
    made = built[1]
    p = open_page(pages, url, size)
    p.expect(
        p.page.locator("#setup-home [data-fold]")
    ).to_be_visible()  # an AI is connected: no line, the setup is one quiet line under Today
    p.expect(p.page.locator(LINE)).to_have_count(0)
    p.page.evaluate("window.__same_document = true")
    habit = made.stopped["save"]["id"]
    made.world.ai({"id": habit, "fields": {"minimum": MINIMUM}})  # the AI's last answer, on the same store
    assert made.world.needs()["finished"] is True
    p.page.evaluate("window.dispatchEvent(new Event('focus'))")
    p.expect(p.page.locator(LINE)).to_have_count(0)
    assert p.page.evaluate("window.__same_document === true"), "the page was reloaded: the line must go without it"


@pytest.mark.parametrize("seen", [False, True], ids=["first-day-opens", "back-to-the-grid"])
@pytest.mark.parametrize("size", SIZES)
def test_a_setup_finished_on_the_setup_screen_shows_the_grid_and_no_not_set_up_line(service, pages, size, seen):
    url, _store, _built = service(without_an_ai(one_answer_left), now=WEDNESDAY)
    p = open_page(pages, url, size, seen=seen)
    p.expect(p.page.locator(LINE)).to_be_visible()
    p.page.get_by_role("button", name="Menu").first.click()
    p.page.locator('#main-menu [data-item="setup"]').click()
    p.page.wait_for_selector("#setup", state="visible")
    box = p.page.locator('#setup textarea, #setup input[type="text"]').first
    box.fill(MINIMUM)
    with p.page.expect_response(lambda r: r.url.endswith("/api/ops/save")):
        p.button("Next", p.page.locator("#setup")).click()
    p.expect(p.page.locator('[role="grid"]').first).to_be_visible()
    p.expect(p.page.locator(LINE)).to_have_count(0)


# ---------------------------------------------------------------- A-2: the offer on the setup card, and the first-day question prefilled
OFFER = ("grid_chosen_on",)


def at_the_offer(folder):
    """A two-pillar setup driven until the next question saves `grid_chosen_on` (or to its end when the build never asks it); returns (store, the sitting)."""
    made = sitting(folder.parent, pillars=2, name=folder.name, stop_at=lambda save: save.get("field") in OFFER)
    return made.world.store, made


@pytest.mark.parametrize("size", SIZES)
def test_the_offer_shows_one_key_per_pillar_not_broken_down_and_go_to_my_grid_with_no_text_box(service, pages, size):
    url, _store, built = service(at_the_offer, now=WEDNESDAY)
    made = built[1]
    second = made.pillars[1]["title"]
    p = open_page(pages, url, size)
    card = p.page.locator("#setup-home, #setup").first
    p.expect(p.page.locator("#setup-home [data-fold]")).to_be_visible()  # an AI is connected: one line under Today
    p.page.locator("#setup-home [data-unfold]").click()
    p.expect(card.get_by_role("button", name=f"Break down {second}", exact=True)).to_be_visible()
    p.expect(card.get_by_role("button", name="Go to my grid", exact=True)).to_be_visible()
    assert card.get_by_role("button", name="Break down", exact=False).count() == 1, (
        "one key per pillar not broken down, and there is one"
    )
    assert card.locator("textarea, input[type=text], input[type=month], input[type=date]").count() == 0, (
        "keys only, never an empty box"
    )


@pytest.mark.parametrize("size", SIZES)
def test_pressing_go_to_my_grid_shows_the_first_day_question(service, pages, size):
    from conftest import mod

    url, _store, _built = service(at_the_offer, now=WEDNESDAY)
    question = next(
        q for part in mod("content").load_script()["sessions"] for q in part["questions"] if q["id"] == "8.5"
    )
    p = open_page(pages, url, size)
    card = p.page.locator("#setup-home, #setup").first
    p.page.locator("#setup-home [data-unfold]").click()  # an AI is connected: the card is one line until asked for
    p.page.get_by_role("button", name="Go to my grid", exact=True).first.click()
    p.expect(card).to_contain_text(question["text"])


@pytest.mark.parametrize("size", SIZES)
def test_after_the_first_done_the_first_day_question_already_holds_the_saved_words_and_offers_the_reminder(
    service, pages, size
):
    from support_first_day import first_day_store, to_the_last_question

    build = first_day_store(due=True)
    url, _store, _ = service(build, now=NOW_MON)
    saved = build.world.state()["settings"].get("grid_time_and_place")
    assert saved and saved != "Not yet known", "the invented setup answered the first-day question"
    p = pages(url, size=size)
    to_the_last_question(p)
    box = p.page.locator('#first-day [data-question="8.5"]')
    p.expect(box.locator("textarea").first).to_have_value(saved)
    p.expect(p.page.locator("#first-day").get_by_role("button", name="Remind me then", exact=True)).to_be_visible()
