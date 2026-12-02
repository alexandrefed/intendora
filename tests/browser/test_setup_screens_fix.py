# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Fix of the setup screens an agent found by walking the whole setup in the app, with no AI, at phone size (29 Nov 2026). BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_screens_fix.py

The six faults, one group of tests each. Every must-refuse stands beside a must-allow (a check that refuses everything cannot pass). The technical readings are
the tester's ("derived"); only words and looks are Alexandre's, and none is invented here: every word below is served by the script or typed by the test.

    1  4.2 (the ring's foundations, `kind: rank_list` with `choices`)  one tile per served choice in the served words (a button with aria-pressed, a rank number
       may sit in it), none pressed at first; tapping tiles saves item "0" of 4.2 as the served `answer_shape` says: a list, in the order tapped, of
       `{"title": <the choice>}`; `Not yet known` stays and lets `Next` go on with nothing picked; no field named `Another Habit, in your words` on 4.2 (that
       field belongs to 6.1, the other rank_list, which keeps it and keeps its tiles). A saved 4.2 comes back with its tiles pressed. DERIVED: "none has to be
       picked" is read as: `Not yet known` (or one tile) is enough, never all ten; an untouched 4.2 still does not move on (as every other question).
    2  The line above the question: on a block question or 4.2 it is either absent or it names the thing the question is about, in the person's own words
       (the goal's title, or for 5.2 and 5.r the item or node's own words); never a `new:` id and never the previous answer. Read as every visible text of `#setup`
       that stands before the question, the part's label (`First sitting ...`) apart. DERIVED: on 4.2 nothing but the centre goal's title may stand there.
    3  The order of a block: 4.4 (`for_each: related_goal_made_live`) is asked once, never between the 5.2 items nor between the 5.r items. The service already
       sends the right order (see tests/service/test_setup_position_block_order.py, green by design): so this is the page's (`advance` of setup.js takes the
       last question of the list as soon as it has a draft).
    4  No `.?` and no `!?` in any text of a screen built from a title.
    5  The second goal's 5.1 shows only that goal's own drafts; five lines typed save five items, send no withdraw and no refused write, and `Next` moves on;
       a refused save is not a save (no `Saved as a draft.`, no draft, the screen stays).
    6  Every visible key of `#setup` can be tapped: its centre point's `document.elementFromPoint` is the key itself or inside it (the key scrolled to the
       middle of the screen first, the screen still, `Earlier answers` shut and open), and at the bottom of the scroll nothing lies under the action bar.
       The action bar stays at the bottom in thumb reach (DESIGN.md, phone action bars): in the first view a content key may pass under it.
"""

import json
import re

import pytest
import test_setup_sitting_c1_app as c1
import test_setup_sitting_c2_app as c2
from support_keepv2 import LEARN_TEST, SEED_IDS, seeded
from support_polling import watch_for
from support_setup_app import (
    BROWSER,
    NEXT,
    NOT_YET,
    SAVED,
    START,
    Sitting,
    all_drafts,
    blank,
    clean,
    draft,
    entries,
    eventually,
    pages,  # noqa: F401
    save_entries,
    served,
    service,  # noqa: F401
    squash,
    waiting_after_centre,
)

pytestmark = [pytest.mark.browser, BROWSER]

LEARN = "new:4.1.4"
HULL = "new:4.1.1"
OWN_HABIT = "Another Habit, in your words"
BACK, EARLIER = "Back", "Earlier answers"
LINES = [
    "Sign up for the winter theory evenings",
    "Watch Tom rig the club Topper",
    "Ten minutes of the dinghy book on the bus",
    "Go out as crew on Sunday mornings",
    "Buy a buoyancy aid that fits",
]


# ---------------------------------------------------------------- stores
def hull_kept(path):
    """A real run from an empty store, kept up to the hull's block: the learn goal is still unfinished, so its block opens on 4.4."""
    sitting = Sitting(path)
    sitting.through(f"block:{HULL}")
    return sitting.store, sitting


def learn_with(keep_ids=None, *, drop_ids=(), only_items=None, title=None, after_hull=True):
    """The person's own answers of the learn goal's block saved: those of `keep_ids` (every one when None) but `drop_ids`; `only_items` {question id: item numbers}
    cuts a repeated question; `title` renames the learn goal first. `after_hull`: the store is `hull_kept` (the first goal's block was kept: its leftover drafts
    are in the store, as in the walk); without it the store is `seeded` (the hull live, nothing answered for it): the learn goal's block alone, so a fault of
    the order of the questions is not mixed with the one of the first goal's leftovers."""

    def build(path):
        if after_hull:
            store, sitting = hull_kept(path)
            ids, who = sitting.ids, sitting.who
            gid, built = ids[LEARN], (store, sitting)
        else:
            store, who = seeded(path, "start")
            ids, gid, built = SEED_IDS, SEED_IDS[LEARN], (store, who)
        ents = []
        for e in entries("block", scope=LEARN):
            if keep_ids is not None and e["id"] not in keep_ids:
                continue
            if e["id"] in drop_ids:
                continue
            if only_items and e["id"] in only_items and str(e["draft_item"]) not in only_items[e["id"]]:
                continue
            ents.append(e)
        save_entries(store, ents, ids, who)
        if title:
            store.query("MATCH (n:Node {id: $id}) SET n.title = $t RETURN n.id AS id", {"id": gid, "t": title})
        return built

    return build


def learn_id(built):
    ids = getattr(built[1], "ids", None)
    return ids[LEARN] if ids else SEED_IDS[LEARN]


def hull_id(built):
    return built[1].ids[HULL]


# ---------------------------------------------------------------- the page
def open_row(p, part, scope=None):
    """`Menu` > `Setup questions` > the part's row (the one of the goal when `scope` is given) > `Do this now`; waits for a question or the Keep screen."""
    p.tap(p.page.get_by_role("button", name=re.compile(r"^Menu\b")))
    p.tap(c1.role_named(p, "Setup questions"))
    sel = f'[data-part="{part}"]' + (f'[data-scope="{scope}"]' if scope else "")
    row = p.page.locator(sel).first
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.page.locator("[data-question]:visible, #keep:visible").first).to_be_visible()


def settle_animations(p):
    p.page.wait_for_function(
        "() => document.getAnimations().every((a) => a.playState !== 'running' || a.effect.getComputedTiming().iterations === Infinity)"
    )


# The screen in one read: its question, the visible text that stands before the question (the part's label apart), the whole text, its first field's value.
READ = """() => {
  const root = document.querySelector('#setup');
  if (!root) return { qid: null, keep: false, busy: true, sig: '', above: [], text: '', value: null };
  const box = [...root.querySelectorAll('[data-question]')].find((e) => e.offsetParent !== null);
  if (!box) return { qid: null, keep: !!document.querySelector('#keep'), busy: false, sig: '', above: [], text: root.innerText, value: null };
  const above = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    if (box.compareDocumentPosition(n) & (Node.DOCUMENT_POSITION_CONTAINED_BY | Node.DOCUMENT_POSITION_FOLLOWING)) break;
    const t = n.textContent.replace(/\\s+/g, ' ').trim();
    if (!t || !n.parentElement || !n.parentElement.checkVisibility()) continue;
    if (/^First sitting\\b/.test(t)) continue;
    above.push(t);
  }
  const field = [...box.querySelectorAll('input:not([type=hidden]), textarea')].find((e) => e.offsetParent !== null);
  const copy = box.cloneNode(true);
  copy.querySelectorAll('[role=status]').forEach((e) => e.remove());
  return {
    qid: box.dataset.question,
    keep: false,
    busy: box.getAttribute('aria-busy') === 'true',
    sig: box.dataset.question + '|' + copy.innerText.replace(/\\s+/g, ' ').trim(),
    above,
    text: root.innerText.replace(/\\s+/g, ' ').trim(),
    value: field ? field.value : null,
  };
}"""

COVERED = """() => {
  const root = document.querySelector('#setup');
  const keys = () => [...root.querySelectorAll('button, [role=button], a[href]')].filter((b) => b.checkVisibility());
  const name = (b) => (b.innerText || b.getAttribute('aria-label') || '').trim().slice(0, 30);
  const bad = [];
  // DESIGN.md: a phone screen's action bar sits at the bottom and stays in thumb reach (sticky or fixed), so content keys may pass UNDER it while
  // the person scrolls; in the first view a key covered by that bar is allowed. Two keys overlapping inside the bar, or one covered at the bottom of
  // the scroll (where the content must end clear of the bar) or when scrolled to the centre, is never allowed.
  const inBar = (e) => { for (let n = e; n && n !== root.parentElement; n = n.parentElement) { const pos = getComputedStyle(n).position; if (pos === 'sticky' || pos === 'fixed') return true; } return false; };
  const looks = (where) => {
    const seen = keys().map((b) => ({ b, r: b.getBoundingClientRect() })).filter((k) => k.r.width && k.r.height && k.r.bottom > 0 && k.r.top < innerHeight);
    const passing = (b, other) => where === 'first view' && other && inBar(other) !== inBar(b);
    for (const { b, r } of seen) {
      const x = r.left + r.width / 2, y = r.top + r.height / 2;
      if (y < 0 || y > innerHeight) continue;
      const hit = document.elementFromPoint(x, y);
      if (hit && passing(b, hit)) continue;
      if (!hit || !(hit === b || b.contains(hit))) bad.push({ where, key: name(b), covered_by: hit ? (hit.innerText || hit.tagName || '').trim().slice(0, 30) : null });
    }
    for (let i = 0; i < seen.length; i += 1) for (let j = i + 1; j < seen.length; j += 1) {
      if (passing(seen[i].b, seen[j].b)) continue;
      const a = seen[i].r, c = seen[j].r;
      const w = Math.min(a.right, c.right) - Math.max(a.left, c.left), h = Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top);
      if (w > 1 && h > 1) bad.push({ where, key: name(seen[i].b), overlaps: name(seen[j].b), by_px: Math.round(h) });
    }
  };
  window.scrollTo(0, 0);
  looks('first view');
  window.scrollTo(0, 1e6);
  looks('bottom');
  // a key may pass under the bar only because it can be scrolled clear of it: at the bottom of the scroll every content key's WHOLE box is above the bar
  const bars = [...root.querySelectorAll('*')].filter((n) => { const pos = getComputedStyle(n).position; return (pos === 'sticky' || pos === 'fixed') && n.checkVisibility(); });
  const barTop = Math.min(innerHeight, ...bars.map((n) => n.getBoundingClientRect().top));
  for (const b of keys().filter((k) => !inBar(k))) {
    const r = b.getBoundingClientRect();
    if (r.width && r.height && r.top < innerHeight && r.bottom > barTop + 0.5) bad.push({ where: 'bottom', key: name(b), under_the_bar_by_px: Math.round(r.bottom - barTop) });
  }
  for (const b of keys()) {
    b.scrollIntoView({ block: 'center' });
    const r = b.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    if (!hit || !(hit === b || b.contains(hit))) bad.push({ where: 'centred', key: name(b), covered_by: hit ? (hit.innerText || hit.tagName || '').trim().slice(0, 30) : null });
  }
  window.scrollTo(0, 0);
  return bad;
}"""


def norm(text):
    return squash(str(text)).lower().rstrip(".!?: ")


def screen(p):
    return p.page.evaluate(READ)


def wait_for_screen(p, qid=None):
    """A settled screen (not the one going away): returns its read."""
    last = {"sig": None}

    def ready():
        s = screen(p)
        ok = s["qid"] is not None and not s["busy"] and (qid is None or s["qid"] == qid)
        stable = ok and s["sig"] == last["sig"]
        last["sig"] = s["sig"] if ok else None
        return s if stable else None

    got = eventually(ready, 8.0)
    assert got, f"no settled screen{' ' + qid if qid else ''}: {screen(p)['qid']}"
    return got


def words_of(store, scope):
    """The person's own words held for the goal `scope`: its 5.1 items, 5.3 tests of done and titles, 5.6 step, as `{kind: [text, ...]}`."""
    out = {"items": [], "nodes": []}
    for key, d in all_drafts(store).items():
        if not key.startswith(f"{scope}|") or d.get("status") == "withdrawn":
            continue
        qid = key.split("|")[1]
        v = d.get("value")
        if qid == "5.1" and isinstance(v, str):
            out["items"].append(v)
        elif isinstance(v, dict):
            out["nodes"] += [x for k in ("title", "test_of_done") if isinstance((x := v.get(k)), str)]
    return out


def lines_ok(qid, lines, goal_title, words):
    """Why the lines above question `qid` are wrong, or None. Allowed: no line; the goal's title; on 5.2 an item's own words; on 5.r also a node's own words."""
    allowed = [goal_title]
    if qid in ("5.2", "5.r"):
        allowed += words["items"]
    if qid == "5.r":
        allowed += words["nodes"]
    for line in lines:
        if "new:" in line:
            return f"a raw id above {qid}: {line!r}"
        if not any(norm(a) and norm(a) in norm(line) for a in allowed):
            return f"above {qid}: {line!r}, which names none of {allowed!r}"
    return None


def walk(p, store, scope, *, stop_at=(), limit=40):  # noqa: ARG001
    """Press the one primary key through the part as a person does: a 5.2 with no tile pressed gets `once`, a 5.r with no reason gets one; every other answer is held.
    Returns the list of screens read (`qid`, `above`, `text`), ending on a `stop_at` question (not passed) or on the Keep screen (`qid` `#keep`)."""
    seen = []
    for _ in range(limit * 8):
        s = screen(p)
        if s["keep"]:
            seen.append({**s, "qid": "#keep"})
            return seen
        if s["qid"] is None or s["busy"]:
            c1.wait_until(p, lambda: (lambda now: now["qid"] is not None and not now["busy"])(screen(p)), 3)
            continue
        qid, before = s["qid"], s["sig"]
        box = p.q(qid)
        if qid in stop_at:
            seen.append(s)
            return seen
        if qid == "5.2" and not box.locator('[aria-pressed="true"]').count():
            p.tap(p.button("once", box))
        if qid == "5.r" and not s["value"]:
            p.field(box).first.fill("Because it moves the goal forward.")
            assert c1.wait_until(p, lambda: bool(p.page.get_by_role("status").filter(has_text=SAVED).count()))
        p.page.wait_for_load_state("networkidle")
        settle_animations(p)
        again = screen(p)
        if again["sig"] != before:
            continue  # it moved while we waited
        seen.append(again)
        assert len(seen) <= limit, f"no end after {limit} screens: {[x['qid'] for x in seen]}"
        p.tap(p.button(NEXT, p.page.locator("#setup")))
        assert c1.wait_until(p, lambda b=before: screen(p)["sig"] != b), f"stuck on {qid}: {before}"
    raise AssertionError(f"no end: {[x['qid'] for x in seen]}")


# ================================================================ 1  4.2 shows its ten foundations
def tiles_of(p, box):  # noqa: ARG001
    """The labels of the tiles of a screen (buttons with aria-pressed), the rank number a tile may carry and `Not yet known` left out."""
    got = box.locator("button[aria-pressed]").evaluate_all(
        """(els) => els.map((e) => { const c = e.cloneNode(true); c.querySelectorAll('.srank').forEach((x) => x.remove());
            return { label: c.textContent.trim(), pressed: e.getAttribute('aria-pressed') === 'true' }; })"""
    )
    return [t for t in got if t["label"] != NOT_YET]


def at_4_2(service, pages, build=None):
    url, store, built = service(build or waiting_after_centre("ring", "4.2"))
    p = pages(url)
    open_row(p, "ring")
    c1.at(p, "4.2")
    return url, store, built, p


def test_4_2_has_one_tile_for_each_served_foundation_in_the_served_words_none_pressed_and_no_habit_field(
    service, pages
):
    url, _store, _built, p = at_4_2(service, pages)
    spec = next(q for q in served(url, "ring")["questions"] if q["id"] == "4.2")
    assert spec["kind"] == "rank_list" and len(spec["choices"]) == 10, spec["choices"]
    box = p.q("4.2")
    assert spec["text"] in squash(box.inner_text()), "the question word for word"
    tiles = tiles_of(p, box)
    assert [t["label"] for t in tiles] == spec["choices"], (
        f"one tile for each served choice, in its words, in the served order: {tiles}"
    )
    assert not any(t["pressed"] for t in tiles), "none is imposed: none starts picked"
    assert p.page.get_by_role("textbox", name=OWN_HABIT).count() == 0, (
        "`Another Habit, in your words` is 6.1's field, not 4.2's"
    )
    assert p.page.locator(f'input[placeholder="{OWN_HABIT}"]').count() == 0
    assert p.button(NOT_YET, box).count() == 1, "`Not yet known` stays on 4.2"
    clean(p)


def test_4_2_saves_the_tiles_in_the_order_tapped_in_the_served_shape_and_a_second_tap_takes_one_back(service, pages):
    url, store, _built, p = at_4_2(service, pages)
    spec = next(q for q in served(url, "ring")["questions"] if q["id"] == "4.2")
    assert '{"title": text}' in spec["answer_shape"], spec["answer_shape"]
    a, b, c = spec["choices"][1], spec["choices"][0], spec["choices"][9]  # not the list's own order, on purpose
    box = p.q("4.2")
    assert [t["label"] for t in tiles_of(p, box)] == spec["choices"], "the tiles to tap are not there"
    for name in (a, b, c):
        p.tap(p.button(name, box))
        assert eventually(lambda n=name: any(t["label"] == n and t["pressed"] for t in tiles_of(p, box)))
    got = eventually(
        lambda: (draft(store, "centre|4.2|0") or {}).get("value") == [{"title": a}, {"title": b}, {"title": c}]
    )
    assert got, ("picked in the order tapped", draft(store, "centre|4.2|0"))
    p.tap(p.button(b, box))  # take the middle one back
    assert eventually(lambda: (draft(store, "centre|4.2|0") or {}).get("value") == [{"title": a}, {"title": c}]), draft(
        store, "centre|4.2|0"
    )
    pressed = [t["label"] for t in tiles_of(p, box) if t["pressed"]]
    assert pressed == [a, c], "and the tile shows it"
    clean(p)


def test_4_2_goes_on_with_nothing_picked_through_not_yet_known_and_not_without_it(service, pages):
    _url, store, _built, p = at_4_2(service, pages)
    p.tap(p.button(NEXT))
    c1.stays_on(p, "4.2")  # nothing picked and nothing said: it does not go on (beside the path below, which does)
    assert draft(store, "centre|4.2|0") is None
    p.tap(p.button(NOT_YET, p.q("4.2")))
    assert eventually(lambda: (draft(store, "centre|4.2|0") or {}).get("value") == {"not_yet_known": True})
    assert not any(t["pressed"] for t in tiles_of(p, p.q("4.2")))
    p.tap(p.button(NEXT))
    c1.at(p, "4.3")
    clean(p)


def test_a_picked_4_2_comes_back_with_its_tiles_pressed(service, pages):
    url, _store, _built = service(waiting_after_centre("ring", "4.3"))
    p = pages(url)
    open_row(p, "ring")
    c1.at(p, "4.3")
    p.tap(p.button(BACK))
    box = c1.at(p, "4.2")
    held = [t["label"] for t in tiles_of(p, box) if t["pressed"]]
    saved = next(e["value"] for e in entries("ring") if e["id"] == "4.2")
    assert held == [x["title"] for x in saved], f"the saved picks, pressed: {held} (saved {saved})"
    assert p.page.get_by_role("textbox", name=OWN_HABIT).count() == 0
    clean(p)


def test_6_1_the_other_rank_list_keeps_its_own_habit_field_and_its_tiles(service, pages):
    """Beside 4.2: 6.1 is a list of tiles (the things repeated at 5.2) and the field named for a Habit is its own."""
    url, _store, _ = service(c2.S61, name="routine")
    p = pages(url)
    c2.open_part(p, "routine")
    box = c1.at(p, "6.1")
    assert p.page.get_by_role("textbox", name=OWN_HABIT).count() == 1
    assert len(tiles_of(p, box)) >= 2
    clean(p)


# ================================================================ 2  the line above the question
def test_4_2_has_no_line_above_it_but_the_centre_goal_never_the_last_4_1_item(service, pages):
    url, _store, _built, p = at_4_2(service, pages)
    last_item = [e for e in entries("ring") if e["id"] == "4.1" and isinstance(e.get("value"), str)][-1]["value"]
    above = wait_for_screen(p, "4.2")["above"]
    assert last_item not in " ".join(above), f"the last 4.1 item stands above 4.2: {above}"
    all_items = [e["value"] for e in entries("ring") if e["id"] == "4.1" and isinstance(e.get("value"), str)]
    assert not any(norm(i) in norm(x) for i in all_items for x in above), f"a 4.1 item stands above 4.2: {above}"
    assert not any("new:" in x for x in above), f"a raw id stands above 4.2: {above}"
    clean(p)


def test_the_first_5_1_of_a_goal_has_no_line_but_its_title_never_the_4_4_answer(service, pages):
    url, store, built = service(hull_kept)
    scope = learn_id(built)
    title = served(url, "block", scope)["placeholders"]["related goal"]
    p = pages(url)
    open_row(p, "block", scope)
    s = wait_for_screen(p, "4.4")
    assert lines_ok("4.4", s["above"], title, words_of(store, scope)) is None, s["above"]
    box = p.q("4.4")
    p.field(box).first.fill(LEARN_TEST)
    assert eventually(lambda: draft(store, f"{scope}|4.4|{scope}"))
    p.tap(p.button(NEXT, p.page.locator("#setup")))
    s = wait_for_screen(p, "5.1")
    assert lines_ok("5.1", s["above"], title, words_of(store, scope)) is None, s["above"]
    assert LEARN_TEST not in " ".join(s["above"]), "the previous answer is not the thing 5.1 is about"
    clean(p)


@pytest.mark.parametrize(
    ("build", "stop", "qid"),
    [
        (learn_with({"4.4", "5.1", "5.1b"}, after_hull=False), ("5.3",), "5.2"),
        (learn_with(drop_ids={"5.r"}, after_hull=False), (), "5.r"),
    ],
    ids=["5.2", "5.r"],
)
def test_every_line_above_a_5_2_or_5_r_names_the_item_or_node_never_an_id_or_the_previous_answer(
    service, pages, build, stop, qid
):
    url, store, built = service(build)
    scope = learn_id(built)
    title = served(url, "block", scope)["placeholders"]["related goal"]
    p = pages(url)
    open_row(p, "block", scope)
    seen = walk(p, store, scope, stop_at=stop)
    mine = [s for s in seen if s["qid"] == qid]
    assert len(mine) >= 2, [s["qid"] for s in seen]
    words = words_of(store, scope)
    for s in mine:
        assert lines_ok(qid, s["above"], title, words) is None, lines_ok(qid, s["above"], title, words)
    assert all("new:" not in s["text"] for s in seen), "a raw id is on a screen"
    clean(p)


# ================================================================ 3  4.4 is asked once, never between the items
def test_4_4_never_comes_between_the_5_2_items(service, pages):
    url, store, built = service(learn_with({"4.4", "5.1", "5.1b"}, after_hull=False))
    scope = learn_id(built)
    p = pages(url)
    open_row(p, "block", scope)
    seen = [s["qid"] for s in walk(p, store, scope, stop_at=("5.3",))]
    assert seen[-1] == "5.3" and len(seen) >= 4, seen
    assert seen[:-1] == ["5.2"] * (len(seen) - 1), (
        f"one 5.2 for each item, one after the other, and no 4.4 between them: {seen}"
    )
    clean(p)


def test_4_4_never_comes_between_the_5_r_items_and_is_not_asked_again_at_the_end(service, pages):
    url, store, built = service(learn_with(drop_ids={"5.r"}, after_hull=False))
    scope = learn_id(built)
    p = pages(url)
    open_row(p, "block", scope)
    seen = [s["qid"] for s in walk(p, store, scope)]
    assert seen[-1] == "#keep" and seen[:-1].count("5.r") >= 2, seen
    assert seen[:-1] == ["5.r"] * (len(seen) - 1), (
        f"one 5.r for each new node, one after the other, then Keep: no 4.4 between them or after: {seen}"
    )
    clean(p)


def test_4_4_is_asked_first_for_a_goal_with_no_test_of_done_then_its_list(service, pages):
    url, store, built = service(hull_kept)  # the learn goal has no test of done yet: 4.4 first, then its list
    scope = learn_id(built)
    p = pages(url)
    open_row(p, "block", scope)
    c1.at(p, "4.4")
    p.field(p.q("4.4")).first.fill(LEARN_TEST)
    assert eventually(lambda: draft(store, f"{scope}|4.4|{scope}"))
    p.tap(p.button(NEXT, p.page.locator("#setup")))
    c1.at(p, "5.1")
    clean(p)


def test_the_live_hull_is_asked_no_4_4_and_its_5_2_items_follow_one_another(service, pages):
    """Beside the two above: the hull, live with its test of done answered in `start`, has none to answer."""
    url, store, _ = service(c1.block_before("5.2"), name="hull")
    p = pages(url)
    c1.open_block(p)
    seen = [s["qid"] for s in walk(p, store, c1.HULL, stop_at=("5.3",))]
    assert seen[-1] == "5.3" and "4.4" not in seen and set(seen[:-1]) == {"5.2"}, seen
    clean(p)


# ================================================================ 4  no `.?` and no `!?`
@pytest.mark.parametrize(
    ("title", "ends_well"),
    [
        ("Learn to sail a dinghy alone, including getting back in after a capsize.", True),
        ("Learn to sail a dinghy alone, and sail it well!", True),
        ("Learn to sail a dinghy alone, including getting back in after a capsize", True),
    ],
)
def test_a_question_built_from_a_title_never_shows_a_full_stop_or_a_bang_before_its_question_mark(
    service, pages, title, ends_well
):
    url, store, built = service(learn_with(drop_ids={"5.r"}, title=title, after_hull=False), name="titled")
    scope = learn_id(built)
    p = pages(url)
    open_row(p, "block", scope)
    seen = walk(p, store, scope)
    asked = [s for s in seen if s["qid"] == "5.r"]
    assert len(asked) >= 2
    stem = title.rstrip(".!?")
    for s in asked:
        assert not re.search(r"[.!]\?", s["text"]), f"`.?` or `!?` on a screen: {s['text'][:300]}"
        assert stem in s["text"], "the title's own words are still in the question"
        assert re.search(re.escape(stem) + r"[.!]?\s*\?", s["text"]), s["text"][:300]
    assert all(not re.search(r"[.!]\?", s["text"]) for s in seen), [
        s["qid"] for s in seen if re.search(r"[.!]\?", s["text"])
    ]
    assert ends_well
    clean(p)


# ================================================================ 5  the second goal's 5.1
def at_learn_5_1(service, pages, build):
    url, store, built = service(build, name="second")
    scope = learn_id(built)
    p = pages(url)
    open_row(p, "block", scope)
    s = wait_for_screen(p)
    if s["qid"] == "4.4":
        p.field(p.q("4.4")).first.fill(LEARN_TEST)
        assert eventually(lambda: draft(store, f"{scope}|4.4|{scope}"))
        p.tap(p.button(NEXT, p.page.locator("#setup")))
    box = c1.at(p, "5.1")
    return store, built, scope, p, box


def hull_state(store, built):
    return {k: v["status"] for k, v in all_drafts(store).items() if k.startswith(f"{hull_id(built)}|")}


def test_the_second_goals_5_1_opens_empty_not_filled_with_the_first_goals_lines(service, pages):
    store, built, scope, p, box = at_learn_5_1(service, pages, hull_kept)
    assert hull_state(store, built), (
        "the hull's parked lines are in the store (the walk's second goal opens beside them)"
    )
    assert p.field(box).first.input_value() == "", "the first goal's lines are not the second goal's"
    clean(p)


def test_a_goals_5_1_shows_its_own_saved_lines_and_only_those(service, pages):
    """Beside it: a goal's own saved lines are what its list shows, with the first goal's leftovers in the store."""
    store, _built, scope, p, box = at_learn_5_1(
        service, pages, learn_with({"4.4", "5.1"}, only_items={"5.1": {"1", "2", "3"}})
    )
    own = [
        d["value"]
        for k, d in sorted(all_drafts(store).items())
        if k.startswith(f"{scope}|5.1|") and k.split("|")[2].isdigit()
    ]
    assert len(own) == 3 and p.field(box).first.input_value().split("\n") == own, (
        own,
        p.field(box).first.input_value(),
    )
    clean(p)


def test_five_lines_typed_for_the_second_goal_save_five_items_send_no_withdraw_and_next_moves_on(service, pages):
    store, built, scope, p, box = at_learn_5_1(service, pages, hull_kept)
    before = hull_state(store, built)
    sent = len(p.requests)
    p.field(box).first.fill("\n".join(LINES))
    assert eventually(lambda: draft(store, f"{scope}|5.1|5")), "five lines, five items"
    assert [draft(store, f"{scope}|5.1|{n}")["value"] for n in range(1, 6)] == LINES
    assert draft(store, f"{scope}|5.1|6") is None
    # the window is the test's subject: nothing more may be sent after the pause
    watch_for(
        p.page,
        lambda: any(
            m == "POST" and pa == "/api/ops/save_draft" and json.loads(b).get("withdraw")
            for m, pa, b, _q, _h in p.requests[sent:]
        ),
        0.8,
    )
    writes = [json.loads(b) for m, pa, b, _q, _h in p.requests[sent:] if m == "POST" and pa == "/api/ops/save_draft"]
    assert [w for w in writes if w.get("withdraw")] == [], (
        f"a withdraw was sent for a line that was never saved: {writes}"
    )
    assert {w["scope"] for w in writes} == {scope}, "every write is for this goal"
    p.tap(p.button(NEXT, p.page.locator("#setup")))
    c1.at(p, "5.1b")
    assert draft(store, f"{scope}|5.1|end"), "Next ends the list"
    assert hull_state(store, built) == before, "the first goal's drafts are as they were"
    clean(p)  # no write refused (a 409 is a console error)


def test_a_refused_save_of_a_line_is_not_a_save_and_next_does_not_go_on(service, pages):
    url, store, built = service(hull_kept, name="refused")
    scope = learn_id(built)
    p = pages(url)

    def handler(route):
        sent = json.loads(route.request.post_data or "{}")
        if sent.get("question") == "5.1" and sent.get("item") == "3":
            return route.fulfill(
                status=409,
                content_type="application/json",
                body=json.dumps(
                    {
                        "ok": False,
                        "error": {"code": "conflict", "rule": "draft_conflict", "message": "That did not save."},
                    }
                ),
            )
        return route.continue_()

    p.page.route("**/api/ops/save_draft", handler)
    open_row(p, "block", scope)
    wait_for_screen(p, "4.4")
    p.field(p.q("4.4")).first.fill(LEARN_TEST)
    assert c1.wait_until(p, lambda: draft(store, f"{scope}|4.4|{scope}"))
    p.tap(p.button(NEXT, p.page.locator("#setup")))
    box = c1.at(p, "5.1")
    p.field(box).first.fill("\n".join(LINES[:3]))
    assert c1.wait_until(p, lambda: draft(store, f"{scope}|5.1|2")), "the lines before the refused one are saved"
    p.expect(p.page.locator("#problem")).not_to_have_text("")  # the refusal is said
    assert draft(store, f"{scope}|5.1|3") is None, "a refused write is no draft"
    assert not p.page.get_by_role("status").filter(has_text=SAVED).count(), "and nothing says `Saved as a draft.`"
    p.tap(p.button(NEXT, p.page.locator("#setup")))
    c1.stays_on(p, "5.1")
    assert draft(store, f"{scope}|5.1|end") is None


# ================================================================ 6  every key can be tapped
CASES = ["ring-4.2", "block-5.1"]


def covered_keys(p):
    settle_animations(p)
    p.page.wait_for_load_state("networkidle")
    return p.page.evaluate(COVERED)


@pytest.mark.parametrize("case", CASES)
def test_every_visible_key_of_a_screen_with_the_assistant_box_is_tapped_not_covered_whether_earlier_answers_is_shut_or_open(
    service, pages, case
):
    if case == "ring-4.2":
        _url, _store, _built, p = at_4_2(service, pages)
        qid = "4.2"
    else:
        url, store, built = service(learn_with({"4.4"}), name="keys")
        p = pages(url)
        open_row(p, "block", learn_id(built))
        qid = wait_for_screen(p)["qid"]
    wait_for_screen(p, qid)
    assert p.button(EARLIER).count() == 1, "the screen has the key that was covered"
    assert p.page.get_by_role("button", name="Copy the prompt").count() == 1, (
        "and the assistant's paste box that comes with it"
    )
    assert covered_keys(p) == [], "a key drawn over another one (Earlier answers shut)"
    p.tap(p.button(EARLIER))
    assert p.button(EARLIER).get_attribute("aria-expanded") == "true"
    assert covered_keys(p) == [], "a key drawn over another one (Earlier answers open)"
    clean(p)


def test_a_short_screen_without_the_assistant_box_has_no_covered_key(service, pages):
    """Beside the two above: the first question of the first sitting (no earlier answer, no assistant box) has its keys apart."""
    url, _store, _ = service(blank)
    p = pages(url)
    p.tap(p.button(START))
    wait_for_screen(p, "1.1")
    assert p.button(EARLIER).count() == 0
    assert covered_keys(p) == []
    clean(p)
