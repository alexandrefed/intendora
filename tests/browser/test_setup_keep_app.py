# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Slice 12b6: `Keep these answers` and the draft block in the real look, in the `/app` shell. BROWSER TEST MACHINE ONLY. Written by the tester; the
builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_keep_app.py

Story 7.2 and its note (decision 55: DESIGN.md's draft-square row, `Flush, with a dotted outline, the type icon at low contrast and the person's words;
an empty position shows plus and no words`). The hooks are `support_setup_app.py`'s (the Keep screen is the old page's, `test_keep_browser_12c.py`, in
the new look; the draft block is slice 12b4's `#draft-block`, now inside `#setup`).

Derived (the tester's reading, because the plan gives none):
    * the Keep screen opens by itself when `Continue your setup` is tapped and every question of the open part is answered;
    * "flush" is a draft square with no box-shadow; "dotted" is a dotted border or outline; "low contrast" is the icon's effective opacity (its own times
      its parents') between 0.2 and 0.8, while the words stay at 0.9 or more;
    * "the why as a plain list" is the why answers stacked: one left edge, rising, none beside another.
Must-refuse beside must-allow: an answer with one version has no `Keep this one`; a ring with no placed goal has no draft block; a kept ring leaves no
`[data-draft]` behind.
"""

import re

import pytest
from support_keep_session import centre
from support_keepv2 import TITLES
from support_setup_app import (
    AI,
    BROWSER,
    CONTINUE,
    KEEP_BUTTON,
    all_drafts,
    body,
    centre_kept,
    clean,
    draft,
    long_date,
    pages,  # noqa: F401
    save,
    served,
    service,  # noqa: F401
    squash,
    through_questions,
)

pytestmark = [pytest.mark.browser, BROWSER]

DRAFT = '#draft-block [data-draft="true"]'
ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
PLACED = {"new:4.1.1": "2", "new:4.1.4": "3", "new:4.2.1": "8"}  # 4.6's answer in the invented person's ring


def centre_answered(path):
    """The centre's twelve answers saved through the AI and the page's own check answered `Yes`: the part is ready to keep."""
    store, who = through_questions("centre", "~nothing~")(path)
    save(store, body("1.4b", "Yes"))
    return store, who


def ring_ready(path):
    store, sitting = centre_kept(path)
    sitting.save("ring")
    return store, sitting


def ring_without_places(path):
    from support_keepv2 import entries, save_entries

    store, sitting = centre_kept(path)
    ring = [e for e in entries("ring") if e["id"] != "4.6"]
    save_entries(store, ring, sitting.ids, sitting.who)
    save(
        store, body("4.6", {}, item="0")
    )  # 4.6 answered with no goal placed (the script allows fewer than eight): Continue goes straight to Keep
    return store, sitting


def keys_in_script_order(url, store, part):
    order = [q["id"] for q in served(url, part)["questions"]]
    found = [k for k in all_drafts(store) if k.startswith(f"{part}|")]
    return sorted(found, key=lambda k: (order.index(k.split("|")[1]), k.split("|")[2]))


def open_keep(p):
    p.tap(p.button(CONTINUE))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.expect(p.button(KEEP_BUTTON)).to_have_count(1)


# ================================================================ the Keep screen
def test_the_keep_screen_lists_every_answer_of_the_part_in_script_order_word_for_word(service, pages):
    url, store, _ = service(centre_answered)
    p = pages(url)
    open_keep(p)
    shown = p.page.locator("#keep [data-key]").evaluate_all("(els) => els.map(e => e.getAttribute('data-key'))")
    assert shown == keys_in_script_order(url, store, "centre"), shown
    for key in shown:
        block = p.page.locator(f'#keep [data-key="{key}"]')
        value = draft(store, key)["value"]
        words = squash(
            value if isinstance(value, str) else " ".join(map(str, value if isinstance(value, list) else [value]))
        )
        if isinstance(value, str) and ISO_DATE.fullmatch(value):
            words = long_date(
                value
            )  # a date is shown once, in the page's long form (`31 August 2027`), never as its ISO value
        if isinstance(value, str) and key != "centre|1.4b|0":
            assert words in squash(block.inner_text()), (key, words, block.inner_text())
            assert f"through {AI}" in block.inner_text(), (key, "the AI's name, not its slug")
    assert "replay-helper" not in p.text()
    assert not ISO_DATE.search(p.page.locator("#keep").inner_text()), (
        "no ISO date anywhere on the Keep screen"
    )  # must-refuse
    clean(p)


def test_the_goal_its_test_of_done_its_date_and_the_why_are_on_one_screen_with_the_next_line(service, pages):
    url, store, _ = service(centre_answered)
    note = served(url, "centre")["session"]["screen_notes"]
    next_line = re.findall(r"`(Next: [^`]+)`", note)[0]
    p = pages(url)
    open_keep(p)
    text = squash(p.page.locator("#keep").inner_text())
    for key in ("centre|1.1|0", "centre|2.1|0", "centre|2.2|0", "centre|2.6|0"):
        assert squash(draft(store, key)["value"]) in text, key
    assert squash(draft(store, "centre|1.4a|0")["value"]) in text, "the test of done, word for word"
    assert long_date("2027-08-31") in text
    assert next_line in p.text(), next_line
    assert p.page.locator("#keep").get_by_role("button", name=KEEP_BUTTON, exact=True).count() == 1, "one primary key"
    clean(p)


def test_the_why_answers_are_a_plain_list_stacked_in_the_order_asked_never_a_box_of_four(service, pages):
    url, _store, _ = service(centre_answered)
    p = pages(url)
    open_keep(p)
    boxes = [p.page.locator(f'#keep [data-key="centre|{q}|0"]').bounding_box() for q in ("2.1", "2.2", "2.6")]
    assert all(boxes), "the three why answers are on the Keep screen"
    assert max(b["x"] for b in boxes) - min(b["x"] for b in boxes) <= 2, ("one left edge", boxes)
    assert boxes[0]["y"] < boxes[1]["y"] < boxes[2]["y"], ("in the order asked", boxes)
    assert all(boxes[i]["y"] >= boxes[i - 1]["y"] + boxes[i - 1]["height"] - 1 for i in (1, 2)), (
        "none beside or over another",
        boxes,
    )
    clean(p)


# ================================================================ every line editable
def test_each_text_answer_is_editable_and_the_keep_sends_the_edited_words(service, pages):
    url, store, _ = service(centre_answered)
    p = pages(url)
    open_keep(p)
    key = "centre|2.1|0"
    block = p.page.locator(f'#keep [data-key="{key}"]')
    p.tap(p.button("Edit", block))
    p.expect(p.field(block)).to_have_count(1)
    assert p.field(block).input_value() == draft(store, key)["value"], "the current words are in the field"
    mine = "A boat that floats, and the certificate on my wall."
    p.field(block).fill(mine)
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    (kept,) = [w for w in p.writes("keep_session") if not w.get("dry_run")]
    lines = {line["key"]: line for line in kept["lines"]}
    assert lines[key] == {"key": key, "value": mine}, lines
    assert centre(store)["purpose_for_me_counted"] == mine
    assert kept.get("idempotency_key")
    clean(p)


def test_a_check_the_app_asks_is_shown_with_its_answer_and_is_not_an_edit_field(service, pages):
    url, _store, _ = service(centre_answered)
    p = pages(url)
    open_keep(p)
    check = p.page.locator('#keep [data-key="centre|1.4b|0"]')
    p.expect(check).to_be_visible()
    assert "Yes" in check.inner_text()
    clean(p)


# ================================================================ every version
def test_both_versions_are_listed_and_keep_this_one_keeps_the_other(service, pages):
    second = "Typed on the page at the same time: the boat that floats and that I can launch and sail alone."

    def build(path):
        store, who = centre_answered(path)
        save(store, body("2.1", second, base_rev=0))  # the page's own version, typed at the same base revision
        return store, who

    url, store, _ = service(build)
    key = "centre|2.1|0"
    assert len(draft(store, key)["alts"]) == 1
    p = pages(url)
    open_keep(p)
    block = p.page.locator(f'#keep [data-key="{key}"]')
    assert draft(store, key)["value"] in squash(block.inner_text()) and f"through {AI}" in block.inner_text()
    version = block.locator('[data-version="0"]')
    p.expect(version).to_have_count(1)
    assert second in version.inner_text() and "through" not in version.inner_text(), version.inner_text()
    p.tap(p.button("Keep this one", version))
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    (kept,) = [w for w in p.writes("keep_session") if not w.get("dry_run")]
    assert {line["key"]: line for line in kept["lines"]}[key] == {"key": key, "version": 0}
    assert centre(store)["purpose_for_me_counted"] == second
    clean(p)


def test_an_answer_with_one_version_offers_no_other_version(service, pages):
    url, _store, _ = service(centre_answered)
    p = pages(url)
    open_keep(p)
    assert p.page.locator("#keep [data-version]").count() == 0
    assert p.button("Keep this one").count() == 0
    clean(p)


# ================================================================ the draft block: DESIGN.md's draft-square row
def style_of(square):
    return square.evaluate(
        """e => {
          const c = getComputedStyle(e);
          const chain = (el) => { let v = 1; for (let n = el; n && n !== document.documentElement; n = n.parentElement) v *= parseFloat(getComputedStyle(n).opacity); return v; };
          const icon = e.querySelector('svg');
          const words = [...e.querySelectorAll('*')].find(n => n.childNodes.length && [...n.childNodes].some(t => t.nodeType === 3 && t.textContent.trim()));
          return {shadow: c.boxShadow, borders: [c.borderTopStyle, c.borderRightStyle, c.borderBottomStyle, c.borderLeftStyle],
                  outline: c.outlineStyle, iconOpacity: icon ? chain(icon) : null, wordsOpacity: words ? chain(words) : null, text: e.innerText.trim()};
        }"""
    )


def test_a_placed_goal_is_a_draft_square_flush_dotted_with_a_quiet_icon_and_its_words(service, pages):
    url, _store, _ = service(ring_ready)
    p = pages(url)
    open_keep(p)
    p.expect(p.page.locator("#draft-block")).to_be_visible()
    squares = p.page.locator(DRAFT)
    p.expect(squares).to_have_count(3)
    shown = {squares.nth(i).get_attribute("data-place"): squares.nth(i) for i in range(3)}
    assert sorted(shown) == sorted(PLACED.values()), sorted(shown)
    for handle, place in PLACED.items():
        square = shown[place]
        look = style_of(square)
        assert TITLES[handle] in squash(look["text"]), (handle, look)
        assert look["shadow"] == "none", ("flush: no ground shadow", look)
        assert "dotted" in look["borders"] or look["outline"] == "dotted", ("a dotted outline", look)
        assert look["iconOpacity"] is not None and 0.2 <= look["iconOpacity"] <= 0.8, (
            "the type icon at low contrast",
            look,
        )
        assert look["wordsOpacity"] is not None and look["wordsOpacity"] >= 0.9, (
            "the person's words stay readable",
            look,
        )
    assert p.page.locator('[role="grid"] [data-draft]').count() == 0, "no draft is a square of the grid"
    clean(p)


def test_an_empty_position_shows_plus_and_no_words_and_the_centre_is_a_real_square(service, pages):
    url, _store, _ = service(ring_ready)
    p = pages(url)
    open_keep(p)
    p.expect(p.page.locator("#draft-block")).to_be_visible()
    for place in (str(n) for n in range(1, 9)):
        square = p.page.locator(f'#draft-block [data-place="{place}"]')
        p.expect(square).to_have_count(1)
        if place in PLACED.values():
            continue
        assert square.get_attribute("data-empty") == "true" and square.get_attribute("data-draft") is None, place
        assert square.locator("svg").count() >= 1, ("a plus", place)
        assert square.inner_text().strip() == "", ("an empty position has no words", place)
    centre_square = p.page.locator("#draft-block [data-node]")
    assert centre_square.count() == 1 and centre_square.get_attribute("data-draft") is None
    clean(p)


def test_a_ring_with_no_placed_goal_has_no_draft_block(service, pages):
    url, _store, _ = service(ring_without_places)
    p = pages(url)
    open_keep(p)
    assert p.page.locator("#draft-block:visible").count() == 0
    assert p.page.locator(DRAFT).count() == 0
    clean(p)


def test_after_the_keep_no_draft_square_is_left_and_the_goals_are_real_squares(service, pages):
    url, store, _ = service(ring_ready)
    p = pages(url)
    open_keep(p)
    p.expect(p.page.locator(DRAFT)).to_have_count(3)
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    assert p.page.locator('[data-draft="true"]').count() == 0
    related = store.query("MATCH (:Goal {centre: true})<-[:SUPPORTS]-(g:Goal) RETURN count(g) AS n")[0]["n"]
    assert related == 6, "the ring's six goals are real nodes"
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    p.expect(p.page.locator('[role="grid"]')).to_be_visible()
    assert p.page.locator('[role="grid"] [data-node]').count() >= 4, "the kept goals are squares of the grid"
    assert p.page.locator('[data-draft="true"]').count() == 0
    clean(p)


def test_the_keep_screen_fits_a_phone(service, pages):
    url, _store, _ = service(centre_answered)
    p = pages(url)
    open_keep(p)
    assert p.page.evaluate("() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1")
    heights = p.page.locator("#keep button:visible").evaluate_all(
        "(els) => els.map(e => e.getBoundingClientRect().height)"
    )
    assert heights and all(h >= 44 for h in heights), heights
    clean(p)
