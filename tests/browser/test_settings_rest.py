"""Slice 10f: the rest of Settings (day start and time zone, palette, routine, backups) on the screen `Menu` then `Settings` opens, in the real look.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_settings_rest.py

Stories 9.6 and 14.4 (epics.md), screen `lists-and-states.html` view 7 ("Settings, with Connect your AI"). Everything below that the stories and the mock-up
do not fix is the tester's reading and is marked "derived". Phone 390 by 844 (touch) and desktop 1280 by 800 are both pinned.

The DOM contract fixed here (the mock-up's words are backticks, word for word):
    the screen         Menu then Settings opens ONE screen: a heading `Settings` AND, further down the same screen, the heading `Connect your AI` of slice
                       12a2 (its addresses, `Name of the AI`, `Make a key`, the switch) unchanged; `Back` puts the grid back where it was
    a choice from a list   a key (role button) named by its label and followed by its value, `Time zone Europe/Lisbon`, `Palette Ember to Meadow`,
                       `The time I can give each day`, `The weekly review day Sunday`; tapping it opens a sheet (role dialog) whose options are tiles
                       (role radio, named exactly by the option); tapping one saves AT ONCE (no Save key anywhere) and the key then shows the new value.
                       Where a build shows the options inline as radio tiles with no such key, the tiles are used directly (derived)
    day start          a pit named `Day start` (the mock-up's time input, 16 px or more); saved as typed once the field is left (Tab); under it
                       `A change takes effect from the next day start.`; after a change the screen also says the pending value (`05:30`) in words
                       beside that sentence (derived). The store keeps `pending_day_start` and `pending_from_day`; `day_start` stays until then
    palette            options `Ember to Meadow` (the default) and `Sunrise to Sea`; stored as the Settings `palette` (Data list of Story 9.6) with
                       "sunrise" in it (derived); squares repaint in design/tokens.json's `sunrise-*` stops with no reload
    appearance         NO manual toggle (Story 9.6: "appearance follows the device"): no tiles `System`, `Light`, `Dark` and no `Appearance` group
    worst-day list     the label `The worst-day list`; every live Habit a tile (role checkbox, aria-checked) ticked or not; a tick writes
                       `worst_day` at once; a pit with an accessible name matching /worst.day/i for `worst_day_note` (derived)
    routine pits       a pit named like /morning sentence/i (`morning_sentence`) and one like /when and where/i (`grid_time_and_place`) (derived, from
                       EXPERIENCE.md's Settings row)
    the weekly review day   changes the weekly review Habit's `schedule_weekdays` to the one chosen day and nothing else; no `review_weekday` stays stored
    backups            `Back up now` (a key): the screen then says `Backup written.` and `Last backup: today.` (the mock-up's toast) and the new backup's
                       path and its counts (Story 9.6); a dated folder exists in the service's backup folder; `Export` hands over the one JSON file
    one change         every saved change is ONE `changed` event on Settings (or on the review Habit for the weekly review day)
Not pinned (no mock-up gives the control): the live limit, the AI company, the monthly revision day (the demo grid has no monthly revision Habit).
"""

import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from support_edit_node_link import (
    events_on,
)
from support_polling import poll_until
from support_setup_app import BROWSER, DESKTOP, PHONE, clean, eventually, get_json, settings_of
from support_writes import NOTE

from conftest import DEMO, mod

pytestmark = [pytest.mark.browser, BROWSER]

TZ = ZoneInfo("Europe/Lisbon")
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
NEXT_DAY = "A change takes effect from the next day start."
REFUSAL = "A day start is written HH:MM, for example 04:00."
TOKENS = json.loads((Path(__file__).resolve().parents[2] / "design" / "tokens.json").read_text())["colors"]
DATED = re.compile(r"^\d{8}T\d{6}Z$")


# ================================================================ the service, the screen, what the store says
def habit_of(store, node_id):
    return store.query("MATCH (n:Node {id: $id}) RETURN properties(n) AS p", {"id": node_id})[0]["p"]


def build(path):
    store = mod("store").open_store(str(path))
    mod("loader").load_grid(store, json.loads(DEMO.read_text()), now=NOW)
    mod("schema").ensure(store)
    return store


@pytest.fixture
def world(service, tmp_path):
    """`make(backups=True)` -> (url, store, backup_folder): the demo grid served on a free port, a backup folder given unless `backups` is False."""
    folder = tmp_path / "backups"

    def make(backups=True):
        url, store, _ = service(build, now=NOW, **({"backup_dir": str(folder)} if backups else {}))
        return url, store, folder

    return make


def dated(folder):
    return [d for d in folder.iterdir() if DATED.match(d.name)] if folder.exists() else []


def changed_on_settings(store):
    # the page's own `note_shown` (a note that a strip or list was shown, never a write of the person's) is not counted
    return store.query(
        "MATCH (e:Event)-[:ON]->(:Settings) WHERE e.kind = 'changed' AND coalesce(e.op, '') <> $note RETURN count(e) AS n",
        {"note": NOTE},
    )[0]["n"]


def rgb(hexed):
    return "rgb({}, {}, {})".format(*(int(hexed[i : i + 2], 16) for i in (1, 3, 5)))


def settled(p):
    p.page.wait_for_function("() => document.getAnimations().length === 0")


LOAD = 15000  # ms: a loaded machine is slow to show a control, never a reason for the check to fail


def ready_tap(p, locator):
    """Wait for the control to be visible and enabled (load-tolerant), then tap it."""
    p.expect(locator).to_be_visible(timeout=LOAD)
    p.expect(locator).to_be_enabled(timeout=LOAD)
    locator.tap(timeout=LOAD)


def open_settings(p):
    ready_tap(p, p.button("Menu"))
    ready_tap(
        p,
        p.page.get_by_role("button", name="Settings", exact=True)
        .or_(p.page.get_by_role("link", name="Settings", exact=True))
        .or_(p.page.get_by_role("menuitem", name="Settings", exact=True))
        .first,
    )
    p.expect(p.page.get_by_role("heading", name="Settings", exact=True)).to_be_visible(timeout=LOAD)
    settled(p)


def key_of(p, label):
    return p.page.get_by_role("button", name=re.compile(rf"^{re.escape(label)}(\s|$)"))


def choose(p, label, option):
    """Open the list behind the key `label` (when there is one) and tap the tile `option`; the sheet is let to settle."""
    key = key_of(p, label)
    if key.count():
        ready_tap(p, key.first)
    tile = p.page.get_by_role("radio", name=option, exact=True)
    p.expect(tile.first).to_be_visible(timeout=LOAD)
    settled(p)
    ready_tap(p, tile.first)
    settled(p)
    if key.count():
        p.expect(key.first).to_contain_text(option, timeout=LOAD)


def settings_api(url):
    return get_json(url, "/api/settings")["settings"]


def squares(p):
    """Every goal, quest, step and habit square in one read: (its accessible name, its computed face)."""
    return p.page.evaluate(
        "() => [...document.querySelectorAll('[data-type]')].filter(e => ['goal','quest','step','habit'].includes(e.dataset.type))"
        ".map(e => [e.getAttribute('aria-label'), getComputedStyle(e).backgroundColor])"
    )


# ================================================================ the screen and its one material
@pytest.mark.parametrize("size", SIZES)
def test_settings_opens_from_the_menu_with_its_parts_in_one_page_and_the_connect_your_ai_part_still_there(
    world, pages, size
):
    url, _store, _ = world()
    p = pages(url, size=size)
    open_settings(p)
    for heading in ("Settings", "Connect your AI"):
        p.expect(p.page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
    text = p.text()
    assert NEXT_DAY in text
    for word in (
        "Time zone",
        "Day start",
        "Palette",
        "The time I can give each day",
        "The worst-day list",
        "The weekly review day",
    ):
        assert word in text, word
    for label in ("Back up now", "Export"):
        control = p.page.get_by_role("button", name=label, exact=True).or_(
            p.page.get_by_role("link", name=label, exact=True)
        )
        p.expect(control).to_be_visible()
    # one material: pits are 16 px or more with an inset shadow, no native select / checkbox / radio, keys 44 px, nothing overflows, no Save key
    pits = p.page.locator("input:not([type=hidden]):visible, textarea:visible")
    looks = pits.evaluate_all(
        "(els) => els.map(e => { const c = getComputedStyle(e); return [parseFloat(c.fontSize), c.boxShadow]; })"
    )
    assert looks and all(font >= 16 and "inset" in shadow for font, shadow in looks), looks
    assert p.page.locator('select:visible, input[type="checkbox"]:visible, input[type="radio"]:visible').count() == 0
    heights = p.page.locator("button:visible").evaluate_all("(els) => els.map(e => e.getBoundingClientRect().height)")
    assert all(h >= 44 for h in heights), heights
    assert p.page.get_by_role("button", name=re.compile(r"^Save\b")).count() == 0, (
        "each change saves as typed or by tile: no Save key"
    )
    assert p.page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    clean(p)


def test_there_is_no_manual_appearance_toggle_while_the_palette_choice_is_there(world, pages):
    url, _store, _ = world()
    p = pages(url)
    open_settings(p)
    p.expect(
        key_of(p, "Palette").or_(p.page.get_by_role("radio", name="Sunrise to Sea", exact=True)).first
    ).to_be_visible()  # must-allow twin
    assert p.page.get_by_text("Appearance", exact=True).count() == 0
    for name in ("System", "Light", "Dark"):
        assert p.page.get_by_role("radio", name=name, exact=True).count() == 0, name
        assert p.page.get_by_role("button", name=name, exact=True).count() == 0, name


# ================================================================ the day start: pending until the next day start
@pytest.mark.parametrize("size", SIZES)
def test_a_day_start_change_is_pending_until_the_next_day_start_and_stored_as_the_server_stores_it(world, pages, size):
    url, store, _ = world()
    assert settings_api(url)["day_start"] == "04:00" and "pending_day_start" not in settings_api(url)
    before_events = changed_on_settings(store)
    p = pages(url, size=size)
    open_settings(p)
    field = p.page.get_by_label("Day start", exact=True)
    field.fill("05:30")
    field.press("Tab")
    assert eventually(lambda: settings_api(url).get("pending_day_start") == "05:30"), settings_api(url)
    got = settings_api(url)
    assert got["day_start"] == "04:00", "the day start itself does not move until the next day start"
    assert got["pending_from_day"] == "2026-12-08", ("never today: the day after the one the new start reaches", got)
    assert settings_of(store)["day_start"] == "04:00"
    assert changed_on_settings(store) == before_events + 1, "one change, one `changed` event on Settings"
    body = p.text()
    assert NEXT_DAY in body and "05:30" in body, (
        "the screen says what is pending and that it waits for the next day start",
        body,
    )
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    open_settings(p)
    assert "05:30" in p.text() and NEXT_DAY in p.text(), "the pending change is still shown after a reload"
    clean(p)


def test_a_refused_day_start_is_said_in_plain_words_and_stores_nothing_while_the_next_try_saves(world, pages):
    url, store, _ = world()
    p = pages(url)
    open_settings(p)
    refusal = json.dumps(
        {
            "ok": False,
            "error": {
                "code": "invalid",
                "rule": "a_day_start_is_hours_and_minutes",
                "message": REFUSAL,
                "field": "day_start",
                "fix": "",
                "nothing_written": True,
            },
        }
    )
    p.page.route(
        "**/api/ops/set_settings",
        lambda route: route.fulfill(status=422, content_type="application/json", body=refusal),
    )
    before_events = changed_on_settings(store)
    field = p.page.get_by_label("Day start", exact=True)
    field.fill("05:30")
    field.press("Tab")
    p.expect(p.page.get_by_text(REFUSAL)).to_be_visible()
    assert "pending_day_start" not in settings_api(url) and changed_on_settings(store) == before_events, (
        "a refused save is not a save"
    )
    assert "undefined" not in p.text() and "None" not in p.text()
    p.page.unroute("**/api/ops/set_settings")
    field.fill("06:15")  # must-allow twin: the same field, a try the server takes
    field.press("Tab")
    assert eventually(lambda: settings_api(url).get("pending_day_start") == "06:15"), settings_api(url)
    clean(p, allowed=1)


def test_a_time_zone_change_is_pending_too_and_the_current_zone_stays(world, pages):
    url, store, _ = world()
    assert settings_api(url)["time_zone"] == "Europe/Lisbon"
    before_events = changed_on_settings(store)
    p = pages(url)
    open_settings(p)
    choose(p, "Time zone", "Asia/Tokyo")
    assert eventually(lambda: settings_api(url).get("pending_time_zone") == "Asia/Tokyo"), settings_api(url)
    got = settings_api(url)
    assert got["time_zone"] == "Europe/Lisbon" and got.get("pending_from_day"), got
    assert changed_on_settings(store) == before_events + 1
    assert eventually(lambda: NEXT_DAY in p.text(), 15.0), "the pending change is not said on the page"
    clean(p)


# ================================================================ the palette: every square repaints, no code change
@pytest.mark.parametrize("size", SIZES)
def test_choosing_sunrise_to_sea_repaints_every_square_and_the_choice_stays(world, pages, size):
    url, store, _ = world()
    ember = {k: rgb(TOKENS[f"ember-{k}"]) for k in ("iu", "i", "u", "n")}
    sunrise = {k: rgb(TOKENS[f"sunrise-{k}"]) for k in ("iu", "i", "u", "n")}
    to_sunrise = {ember[k]: sunrise[k] for k in ember}
    p = pages(url, size=size)
    settled(p)
    before = squares(p)
    assert any(face in (ember["iu"], ember["i"], ember["u"]) for _, face in before), (
        "the grid is in Ember to Meadow",
        before,
    )
    assert "ember" in str((settings_of(store) or {}).get("palette") or "ember").lower(), (
        "Ember to Meadow is the default"
    )
    events = changed_on_settings(store)
    open_settings(p)
    choose(p, "Palette", "Sunrise to Sea")
    assert eventually(lambda: "sunrise" in str((settings_of(store) or {}).get("palette", "")).lower()), settings_of(
        store
    )
    assert changed_on_settings(store) == events + 1
    p.tap(p.button("Back"))
    p.expect(p.page.get_by_role("heading", name="Settings", exact=True)).to_have_count(0)
    settled(p)
    after = squares(p)
    assert [name for name, _ in after] == [name for name, _ in before], "Back returns to the same grid"
    changed = 0
    for (name, was), (_, now) in zip(before, after, strict=True):
        want = to_sunrise.get(was, was)
        assert now == want, (name, was, now, want)
        changed += now != was
    assert changed >= 1, "at least one square really repainted"
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    settled(p)
    assert squares(p) == after, "the choice survives a reload"
    clean(p)


# ================================================================ the routine
@pytest.mark.parametrize("size", SIZES)
def test_the_weekly_review_day_edits_the_weekly_review_habit_and_stores_no_second_weekday(world, pages, size):
    url, store, _ = world()
    assert habit_of(store, "h-review")["schedule_weekdays"] == ["sunday"]
    title = habit_of(store, "h-review")["title"]
    p = pages(url, size=size)
    open_settings(p)
    before_events = len(events_on(store, "h-review"))
    choose(p, "The weekly review day", "Saturday")
    assert eventually(lambda: habit_of(store, "h-review")["schedule_weekdays"] == ["saturday"]), habit_of(
        store, "h-review"
    )
    habit = habit_of(store, "h-review")
    assert habit["title"] == title and habit["schedule_kind"] == "weekdays" and habit.get("role") == "weekly_review", (
        habit
    )
    assert (settings_of(store) or {}).get("review_weekday") in (None, ""), (
        "no separate review weekday is stored",
        settings_of(store),
    )
    assert len(events_on(store, "h-review")) == before_events + 1, "one change, one `changed` event on the Habit"
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    open_settings(p)
    if key_of(p, "The weekly review day").count():
        p.expect(key_of(p, "The weekly review day").first).to_contain_text("Saturday")
    choose(p, "The weekly review day", "Sunday")  # must-allow twin: and back again
    assert eventually(lambda: habit_of(store, "h-review")["schedule_weekdays"] == ["sunday"])
    clean(p)


def test_choosing_the_day_it_already_is_writes_nothing(world, pages):
    url, store, _ = world()
    p = pages(url)
    open_settings(p)
    before_events, before = len(events_on(store, "h-review")), habit_of(store, "h-review")
    choose(p, "The weekly review day", "Sunday")
    # the absence of a write: a window in which no write may appear
    poll_until(lambda: habit_of(store, "h-review") != before or len(events_on(store, "h-review")) != before_events, 0.5)
    assert habit_of(store, "h-review") == before and len(events_on(store, "h-review")) == before_events


def test_the_time_i_can_give_each_day_is_stored_and_shown_again_after_a_reload(world, pages):
    url, store, _ = world()
    events = changed_on_settings(store)
    p = pages(url)
    open_settings(p)
    choose(p, "The time I can give each day", "1 hour")
    assert eventually(lambda: (settings_of(store) or {}).get("daily_time") not in (None, "")), settings_of(store)
    assert changed_on_settings(store) == events + 1
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    open_settings(p)
    p.expect(key_of(p, "The time I can give each day").first).to_contain_text("1 hour")


def test_the_worst_day_list_is_a_row_of_tiles_to_tick_with_a_pit_for_its_note(world, pages):
    url, store, _ = world()
    assert settings_of(store)["worst_day"] == ["h-cook-supper"]
    events = changed_on_settings(store)
    p = pages(url)
    open_settings(p)
    assert p.page.get_by_role("checkbox").count() >= 2, "every live Habit is a tile"
    ticked = p.page.locator('[role=checkbox][aria-checked="true"]')
    p.expect(ticked).to_have_count(1)
    p.expect(ticked.first).to_contain_text("Cook supper")
    other = p.page.locator('[role=checkbox][aria-checked="false"]').first
    name = other.inner_text().strip()
    p.tap(other)
    ids = store.query("MATCH (n:Habit) WHERE n.title = $t RETURN n.id AS id", {"t": name})
    assert len(ids) == 1, name
    assert eventually(lambda: set(settings_of(store)["worst_day"]) == {"h-cook-supper", ids[0]["id"]}), settings_of(
        store
    )
    assert changed_on_settings(store) == events + 1
    p.tap(p.page.get_by_role("checkbox", name=name, exact=True))  # must-allow twin: untick it again
    assert eventually(lambda: settings_of(store)["worst_day"] == ["h-cook-supper"]), settings_of(store)
    note = p.page.get_by_role("textbox", name=re.compile(r"worst.day", re.IGNORECASE))
    p.expect(note).to_have_count(1)
    note.fill("Toast only.")
    note.press("Tab")
    assert eventually(lambda: settings_of(store).get("worst_day_note") == "Toast only."), settings_of(store)
    clean(p)


@pytest.mark.parametrize(
    "pattern,key,text",
    [
        (r"morning sentence", "morning_sentence", "I will begin with water."),
        (r"when and where", "grid_time_and_place", "At the kettle, 07:00."),
    ],
)
def test_the_morning_sentence_and_the_when_and_where_line_are_pits_that_save_as_typed(world, pages, pattern, key, text):
    url, store, _ = world()
    p = pages(url)
    open_settings(p)
    field = p.page.get_by_role("textbox", name=re.compile(pattern, re.IGNORECASE))
    p.expect(field).to_have_count(1)
    events = changed_on_settings(store)
    field.fill(text)
    field.press("Tab")
    assert eventually(lambda: (settings_of(store) or {}).get(key) == text), (key, settings_of(store))
    assert changed_on_settings(store) == events + 1, key
    clean(p)


# ================================================================ backups and export
@pytest.mark.parametrize("size", SIZES)
def test_back_up_now_writes_a_backup_and_the_screen_says_where_and_how_much(world, pages, size):
    url, store, folder = world()
    assert dated(folder) == []
    p = pages(url, size=size)
    open_settings(p)
    p.tap(p.button("Back up now"))
    assert eventually(lambda: dated(folder)), "a dated backup folder was written"
    made = dated(folder)
    assert len(made) == 1, made
    counts = mod("ops.backup").counts(store.query)
    p.expect(p.page.get_by_text("Backup written.")).to_be_visible()
    text = p.text()
    assert "Last backup: today." in text, text
    assert made[0].name in text, ("the screen shows the backup's path", made[0].name, text)
    for number in (counts["nodes"], counts["events"]):
        assert re.search(rf"(?<![\d:-]){number}(?![\d:-])", text), ("the screen shows the counts", number, text)
    clean(p)


def test_back_up_now_with_no_backup_folder_says_so_in_plain_words_and_claims_no_backup(world, pages):
    url, _store, folder = world(backups=False)
    p = pages(url)
    open_settings(p)
    p.tap(p.button("Back up now"))
    p.expect(p.page.get_by_text("This service was started without a backup folder.")).to_be_visible()
    assert "Backup written." not in p.text() and "Last backup: today." not in p.text(), (
        "a refused backup is not a backup"
    )
    assert not folder.exists()
    clean(p, allowed=1)


def test_export_hands_over_the_one_json_file(world, pages):
    url, _store, _ = world()
    p = pages(url)
    open_settings(p)
    control = p.page.get_by_role("button", name="Export", exact=True).or_(
        p.page.get_by_role("link", name="Export", exact=True)
    )
    with p.page.expect_download() as taken:
        p.tap(control)
    download = taken.value
    assert download.suggested_filename.endswith(".json"), download.suggested_filename
    body = json.loads(Path(download.path()).read_text())
    assert body.get("format") == "intendora-export/1", list(body)[:5]
    clean(p)


# ================================================================ 12a2 unchanged
def test_the_connect_your_ai_part_still_works_on_the_longer_screen(world, pages):
    url, store, _ = world()
    p = pages(url)
    open_settings(p)
    switch = p.page.get_by_role("switch", name="Let connected AIs read my why and my look back")
    p.expect(switch).to_have_attribute("aria-checked", "true")
    p.tap(switch)
    p.expect(switch).to_have_attribute("aria-checked", "false")
    assert eventually(lambda: settings_of(store).get("ai_reads_why") is False)
    p.page.get_by_label("Name of the AI", exact=True).fill("walker")
    p.tap(p.button("Make a key"))
    p.expect(p.page.get_by_text("Copy this key now. It is shown only once.")).to_be_visible()
    clean(p)
