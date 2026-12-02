# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Step 14b: he copies the prompt and pastes the answer back on the session's screen (Story 7.10; EXPERIENCE.md Flow B and "Without a connector: copy and paste"; step 14a, the parser and its
repairs, is on main). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.
Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_paste_page.py

The service half is used as it is: `POST /api/ops/read_paste_prompt {session, scope}` and `POST /api/ops/propose_pasted {session, scope, text, dry_run}`. The one thing the page needs that does not exist is the undo of a
paste (see tests/service/test_paste_undo.py, the server's half).

Derived hooks (the story names the words and not the DOM; every other word of the page is Alexandre's):
  * on every question screen of Session 4 (`ring`) inside `#setup`, one region `[data-paste]`; a screen of Sessions 1 to 3 has none (copy and paste serves 4 to 6 only);
  * `button[data-action="copy-prompt"]`: one tap sends ONE `read_paste_prompt` for the open part and puts the prompt the server returned on the clipboard, byte for byte;
  * `textarea[data-paste-area]` (a pit) takes the pasted answer; `button[data-action="check-paste"]` sends ONE `propose_pasted` with `dry_run: true` and the text, and shows the answer;
  * the answer lists each repair as `[data-repair="code_fence" | "trailing_comma" | "smart_quotes"]` (the server's kinds), and each proposal that would be made as `[data-would-propose]` holding its title;
    NOTHING is applied by checking: no proposal, no event, no square moves, no second request;
  * `button[data-action="accept-paste"]` appears only when the check passed; it sends ONE `propose_pasted` WITHOUT `dry_run` (the same text); the proposals are stored waiting, no square changes;
    after it an `Undo` key is shown, and one tap sends ONE `reverse_event` and the proposals of that paste are no longer waiting;
  * a paste that cannot be read, or that fails a check, shows the server's own plain words in `[data-paste] [role="alert"]` (never a code or a status number), keeps the text in the area, writes nothing and offers no accept;
    a check that names a field shows the field and its path and the shape the answer must have (the words `proposals` and `title`);
  * keys at least 44 px tall on a phone; no sideways scroll at 390 or 1280.
"""

import json

import pytest
from support_setup_app import (
    BROWSER,
    CONTINUE,
    DESKTOP,
    NOW_MON,
    PHONE,
    START,
    blank,
    centre_kept,
    clean,
    entries,
    eventually,
    pages,  # noqa: F401
    save_entries,
    service,  # noqa: F401
)

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

SIZES = [PHONE, DESKTOP]
GOOD = {
    "proposals": [
        {"title": "Sailing skills for the crossing", "type": "Goal", "reason": "I cannot cross without them.", "position": 1, "test_of_done": "I can reef alone."},
        {"title": "Money for the boat", "type": "Goal", "reason": "Without a budget it never gets finished.", "position": 2},
    ]
}  # fmt: skip
MESSY = (
    "Here is my answer:\n```json\n"
    "{\n"
    "  “proposals”: [\n"
    '    {"title": "Sailing skills for the crossing", "type": "Goal", "reason": "I cannot cross without them.", "position": 1, "test_of_done": "I can reef alone.",},\n'
    '    {"title": "Money for the boat", "type": "Goal", "reason": "Without a budget it never gets finished.", "position": 2,},\n'
    "  ]\n"
    "}\n```\nTell me if you want changes."
)
NOT_A_BLOCK = "This is not an answer block. Ask the assistant for the JSON object only, and paste that."
REPAIRS = {"code_fence", "trailing_comma", "smart_quotes"}


def ring(path):
    """The centre kept and the person's own 4.1 saved: the next question of Session 4 is on screen after `Continue your setup`."""
    store, sitting = centre_kept(path)
    save_entries(store, [e for e in entries("ring") if e["id"] == "4.1"], {}, sitting.who)
    return store, sitting


def open_screen(p):
    p.tap(p.button(CONTINUE))
    p.expect(p.shown.first).to_be_visible()


def area(p):
    return p.page.locator("#setup [data-paste] textarea[data-paste-area]")


def key(p, name):
    return p.page.locator(f'#setup [data-paste] button[data-action="{name}"]')


def paste_and_check(p, text):
    p.expect(area(p)).to_have_count(1)
    area(p).fill(text)
    with p.page.expect_response(lambda r: r.url.endswith("/api/ops/propose_pasted")):
        p.tap(key(p, "check-paste"))
    # the page paints its outcome AFTER the answer: the proposals that would be made, or the problem. A caller reads the painted list, never the page as it was a moment before.
    p.expect(
        p.page.locator("#setup [data-paste] :is([data-would-propose], [role='alert'], [data-problem])").first
    ).to_be_visible()


def proposals(store, status=None):
    where = f"WHERE p.status = '{status}'" if status else ""
    return store.query(f"MATCH (p:Proposal) {where} RETURN p.payload_json AS payload, p.status AS status")


def grid_cells(store):
    return mod("ops.day").read_day(store, now=NOW_MON)["cells"]


def pastes(p):
    return p.writes("propose_pasted")


# ---------------------------------------------------------------- where it is offered
@pytest.mark.parametrize("size", SIZES)
def test_session_four_offers_copy_and_paste(service, pages, size):
    url, _s, _ = service(ring)
    p = pages(url, size=size)
    open_screen(p)
    p.expect(p.page.locator("#setup [data-paste]")).to_have_count(1)
    p.expect(key(p, "copy-prompt")).to_have_count(1)
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_session_one_offers_no_copy_and_paste_beside_session_four_that_does(service, pages, size):
    url, _s, _ = service(blank)  # the twin of the test above: Session 1 is the person's own words (one page per test)
    p = pages(url, size=size)
    p.tap(p.button(START))
    p.expect(p.q("1.1")).to_be_visible()
    assert p.page.locator("[data-paste]").count() == 0, "Session 1 offers copy and paste"


# ---------------------------------------------------------------- copy
@pytest.mark.parametrize("size", SIZES)
def test_copying_gives_the_prompt_exactly_as_the_server_serves_it(service, pages, size):
    url, store, _ = service(ring)
    p = pages(url, size=size)
    p.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=url)
    open_screen(p)
    served = mod("ops.paste").read_paste_prompt(
        store, {"session": "ring", "scope": "centre"}, actor="person", via="web", now=NOW_MON
    )["prompt"]
    with p.page.expect_response(lambda r: r.url.endswith("/api/ops/read_paste_prompt")):
        p.tap(key(p, "copy-prompt"))
    # wait on the real signal, the clipboard's own contents: the page re-reads it on a timer of its own and the wait is Playwright's, not a sleep
    p.page.evaluate(
        "() => { window.__clip = null; const read = () => navigator.clipboard.readText().then((t) => { window.__clip = t; }, () => {});"
        " read(); window.__clipTimer = setInterval(read, 50); }"
    )
    p.page.wait_for_function("(wanted) => window.__clip === wanted", arg=served, timeout=5000)
    assert p.page.evaluate("window.__clip") == served
    asked = p.writes("read_paste_prompt")
    assert len(asked) == 1 and asked[0]["session"] == "ring", asked
    assert p.writes("save_draft") == [] and pastes(p) == [], "copying wrote something else"
    clean(p)


# ---------------------------------------------------------------- the check lists the repairs and applies nothing
@pytest.mark.parametrize("size", SIZES)
def test_a_paste_with_a_fence_a_trailing_comma_and_smart_quotes_lists_exactly_those_repairs_and_applies_nothing(
    service, pages, size
):
    url, store, _ = service(ring)
    p = pages(url, size=size)
    open_screen(p)
    cells, events = (
        grid_cells(store),
        store.query("MATCH (e:Event) WHERE e.op <> 'note_shown' RETURN count(e) AS n")[0]["n"],
    )
    paste_and_check(p, MESSY)
    shown = {e.get_attribute("data-repair") for e in p.page.locator("#setup [data-paste] [data-repair]").all()}
    assert shown == REPAIRS, shown
    titles = [e.inner_text() for e in p.page.locator("#setup [data-paste] [data-would-propose]").all()]
    assert [t for t in titles if "Sailing skills" in t] and [t for t in titles if "Money for the boat" in t], titles
    sent = pastes(p)
    assert len(sent) == 1 and sent[0].get("dry_run") is True and sent[0]["text"] == MESSY, sent
    assert proposals(store) == [] and grid_cells(store) == cells, "checking applied something"
    assert store.query("MATCH (e:Event) WHERE e.op <> 'note_shown' RETURN count(e) AS n")[0]["n"] == events, (
        "checking wrote an event"
    )
    p.expect(key(p, "accept-paste")).to_have_count(1)
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_a_clean_paste_lists_no_repair_and_still_applies_nothing_until_accepted(service, pages, size):
    url, store, _ = service(ring)
    p = pages(url, size=size)
    open_screen(p)
    paste_and_check(p, json.dumps(GOOD))
    p.expect(p.page.locator("#setup [data-paste] [data-would-propose]")).to_have_count(2)  # the list is painted first,
    assert (
        p.page.locator("#setup [data-paste] [data-repair]").count() == 0
    )  # so that no repair row among the painted ones means something
    assert proposals(store) == []
    clean(p)


# ---------------------------------------------------------------- accepting, and the one undo
@pytest.mark.parametrize("size", SIZES)
def test_accepting_stores_the_listed_proposals_waiting_touches_no_square_and_offers_one_undo(service, pages, size):
    url, store, _ = service(ring)
    p = pages(url, size=size)
    open_screen(p)
    cells = grid_cells(store)
    paste_and_check(p, MESSY)
    with p.page.expect_response(
        lambda r: (
            r.url.endswith("/api/ops/propose_pasted")
            and r.request.post_data
            and '"dry_run": true' not in r.request.post_data
            and '"dry_run":true' not in r.request.post_data
        )
    ):
        p.tap(key(p, "accept-paste"))
    sent = pastes(p)
    assert len(sent) == 2 and not sent[1].get("dry_run") and sent[1]["text"] == MESSY, sent
    rows = eventually(lambda: proposals(store, "waiting"))
    assert sorted(json.loads(r["payload"])["title"] for r in rows) == [
        "Money for the boat",
        "Sailing skills for the crossing",
    ], rows
    assert grid_cells(store) == cells, "accepting touched a square"
    undo = p.page.get_by_role("button", name="Undo", exact=True)
    p.expect(undo).to_have_count(1)
    p.tap(undo)
    assert eventually(lambda: proposals(store, "waiting") == []), "Undo left the proposals waiting"
    assert len(p.writes("reverse_event")) == 1, "one undo is one write"
    clean(p)


# ---------------------------------------------------------------- a paste that cannot be used writes nothing
@pytest.mark.parametrize("size", SIZES)
def test_text_that_is_not_an_answer_says_why_in_plain_words_keeps_the_text_and_writes_nothing(service, pages, size):
    url, store, _ = service(ring)
    p = pages(url, size=size)
    open_screen(p)
    before = store.query("MATCH (d:Draft) RETURN count(d) AS n")[0]["n"]
    words = "Sure! Here are some ideas for your goals, in no particular format."
    paste_and_check(p, words)
    alert = p.page.locator("#setup [data-paste] [role='alert']")
    p.expect(alert).to_have_count(1)
    assert NOT_A_BLOCK in alert.inner_text(), alert.inner_text()
    assert (
        "not_an_answer" not in alert.inner_text()
        and "422" not in alert.inner_text()
        and "Invalid" not in alert.inner_text()
    )
    assert area(p).input_value() == words, "the pasted text was not kept"
    assert key(p, "accept-paste").count() == 0
    assert proposals(store) == [] and store.query("MATCH (d:Draft) RETURN count(d) AS n")[0]["n"] == before
    assert all(w.get("dry_run") is True for w in pastes(p)), "something other than a check was sent"
    clean(p, allowed=1)


@pytest.mark.parametrize("size", SIZES)
def test_a_missing_field_is_named_with_its_path_and_the_shape_and_nothing_is_written(service, pages, size):
    url, store, _ = service(ring)
    p = pages(url, size=size)
    open_screen(p)
    broken = json.dumps({"proposals": [GOOD["proposals"][0], {"type": "Goal", "reason": "No title.", "position": 2}]})
    paste_and_check(p, broken)
    alert = p.page.locator("#setup [data-paste] [role='alert'], #setup [data-paste] [data-problem]")
    p.expect(alert.first).to_be_visible()
    text = alert.first.inner_text() if alert.count() == 1 else " ".join(a.inner_text() for a in alert.all())
    assert "title" in text and "proposals" in text, text  # the field, its path, and the shape the answer needs
    assert key(p, "accept-paste").count() == 0
    assert proposals(store) == []
    assert area(p).input_value() == broken
    clean(p, allowed=1)


# ---------------------------------------------------------------- the keys and the layout
@pytest.mark.parametrize("size", SIZES)
def test_the_keys_are_big_enough_and_the_paste_area_adds_no_sideways_scroll(service, pages, size):
    url, store, _ = service(ring)
    p = pages(url, size=size)
    open_screen(p)
    paste_and_check(p, json.dumps(GOOD))
    heights = p.page.eval_on_selector_all(
        "#setup [data-paste] button", "els => els.map(e => e.getBoundingClientRect().height)"
    )
    assert len(heights) >= 3 and (size != PHONE or min(heights) >= 44 - 0.01), heights
    # (44 - 0.01: the layout can round a 44 px key to 43.99997; a key really under 44 is still refused)
    over = p.page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert over <= 0, f"sideways scroll of {over}px"
    box = area(p).bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= size[0] + 1, box
    clean(p)
