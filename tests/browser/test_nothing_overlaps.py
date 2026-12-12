# ruff: noqa: F811  (the fixtures `browser` and `doug` are used by name)
"""Nothing is drawn on top of anything else, on every screen a person can reach, at a phone's size and a computer's, in both looks. BROWSER TEST MACHINE ONLY.

The rule (the owner's): two different things are never drawn in the same place at the same time. `overlap_guard.overlaps(page)` reads the live page; this
file takes it through the screens and through the two movements the owner named, and fails on any pair that is not a designed layering (the allow-list, with
a reason for each entry, is in overlap_guard.py). Text clipped by its own box (no ellipsis meant) is a second kind of finding.

Faults that are open today are marked `xfail(strict=True)` with the fault in plain words: the suite is green while they are open, goes red the day one is fixed
(remove its mark then), and any NEW overlap fails at once.

Screens: the demo entry, the 9x9, its strip, each pillar's 3x3, a pillar's panel, a Milestone's, a Step's and a Habit's card (and the card with its keys open),
the why screen, the day's tray and the legend (both on the 9x9's page, read top to bottom), the Menu and each of its screens, Settings and each of its sheets
and its connect screens, and the setup questions: the first question, the path, and the questions after it.

Run:  mac-heavy env INTENDORA_BROWSER=1 PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run --group browser pytest tests/browser/test_nothing_overlaps.py -q -p no:cacheprovider
"""

import os
import pathlib
import sys

import pytest
from overlap_guard import ALLOWED, CONTAINER, FIND, clipped, overlaps

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(os.environ.get("INTENDORA_BROWSER") != "1", reason="browser machine only"),
]

SIZES = {"phone": (390, 844), "desktop": (1280, 800)}
LOOKS = ("light", "dark")
SETTLE = 900  # ms: a card or a block has finished moving


def _today_tray():
    import test_today_tray

    return test_today_tray


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def warmed(demo, browser):
    """The first page a demo serves also shows the day's first-visit strip; read it once so every later page starts the same way."""
    ctx = browser.new_context()
    try:
        page = ctx.new_page()
        page.goto(demo.base + "/app")
        page.wait_for_selector("[data-tray] [data-tray-node]")
    finally:
        ctx.close()
    return demo


@pytest.fixture(scope="module")
def doug(browser, tmp_path_factory):
    d = warmed(_today_tray().Demo("doug", tmp_path_factory.mktemp("overlap-doug")), browser)
    yield d
    d.stop()


@pytest.fixture(scope="module")
def entry(tmp_path_factory):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "service"))
    from support_onecmd import Running

    tmp = tmp_path_factory.mktemp("overlap-entry")
    r = Running(tmp / "home", "demo", "--no-browser", INTENDORA_DEMO_VAR=str(tmp / "var"))
    port = r.wait_for_page()
    yield f"http://127.0.0.1:{port}"
    r.kill()


def context_for(browser, size, look):
    w, h = SIZES[size]
    phone = size == "phone"
    return browser.new_context(viewport={"width": w, "height": h}, color_scheme=look, has_touch=phone, is_mobile=phone)


def act(page, touch, step):
    """One move of a person: a tap on a phone, a click on a computer."""
    kind, *arg = step
    if kind == "fill":
        page.locator(arg[0]).fill(arg[1])
        return
    loc = {
        "menu": lambda: page.get_by_role("button", name="Menu"),
        "item": lambda: page.locator(f'#main-menu [data-item="{arg[0]}"]'),
        "css": lambda: page.locator(arg[0]),
        "btn": lambda: page.get_by_role("button", name=arg[0]),
        "key": lambda: page.locator("button.skey", has_text=arg[0]),
        "pillar": lambda: page.locator(".goal-btn").nth(arg[0]),
        "step": lambda: page.locator("button.nbr", has_text=arg[0]),
    }[kind]().first
    loc.tap() if touch else loc.click()
    page.wait_for_timeout(250)


SETTINGS = [("menu",), ("item", "settings")]
MILESTONE = [("css", '[data-cell="1-1"]')]
HABIT = [("css", '[data-cell="1-4"]')]
SCREENS = {
    "nine": [],
    "nine-3x3-view": [("btn", "3×3 view")],
    **{f"pillar-{i + 1}": [("pillar", i)] for i in range(8)},
    "pillar-panel": [("pillar", 0), ("btn", "Open this pillar's panel")],
    "milestone-card": MILESTONE,
    "milestone-card-keys-open": [*MILESTONE, ("btn", "More")],
    "step-card": [*MILESTONE, ("step", "Draft the two lines")],
    "habit-card": HABIT,
    "habit-card-keys-open": [*HABIT, ("btn", "More")],
    "why-screen": [*MILESTONE, ("btn", "More"), ("btn", "Why")],
    "menu": [("menu",)],
    **{
        f"menu-{item}": [("menu",), ("item", item)]
        for item in ("history", "deep-dive", "traceability", "proposals", "awaiting", "weekly-review", "setup")
    },
    "settings": SETTINGS,
    "settings-time-zone": [*SETTINGS, ("key", "Time zone")],
    "settings-drawings": [*SETTINGS, ("key", "Drawings in the squares")],
    "settings-time-each-day": [*SETTINGS, ("key", "The time I can give")],
    "settings-sharpest-hours": [*SETTINGS, ("key", "Sharpest hours")],
    "settings-review-day": [*SETTINGS, ("key", "The weekly review day")],
}
OWN_DEMO = {  # screens that read or write what a shared demo must not carry from one visit to the next: each gets a demo of its own
    "nine-strip-open": [("btn", "Last night")],  # the strip shows on a demo's first page only
    "menu-low-capacity": [("menu",), ("item", "low-capacity")],  # turns the low-capacity day on
    "menu-weekly-review-next": [("menu",), ("item", "weekly-review"), ("btn", "Next")],  # its Next records an answer
    "connect-key-shown": [*SETTINGS, ("fill", "#cai-name", "My AI"), ("btn", "Make a key")],
    "connect-disconnect-asked": [
        *SETTINGS,
        ("fill", "#cai-name", "My AI"),
        ("btn", "Make a key"),
        ("btn", "Disconnect"),
    ],
}

# Open faults, in plain words. (screen, size, look) -> what is wrong. Filled from the first red run; each is a real fault the owner can see.
OPEN_OVERLAPS = {
    **{
        (screen, "phone", look): (
            'on a phone, in the 3x3 of Doug\'s second pillar the resting tile "No laptop Saturdays" is drawn 3 px over the tile below it '
            '("Morning walk"): the nine tiles do not fit the screen\'s height by 3 px'
        )
        for screen in ("pillar-2", "pillar-5")
        for look in LOOKS
    },
    **{
        ("settings-time-each-day", "phone", look): (
            'on a phone, the Close key of the sheet "The time I can give each day" covers the last letters of the sheet\'s title (read on a screenshot in the Linux container)'
        )
        for look in LOOKS
    },
}
OPEN_CUTS = {}


def marked(screens, known, extra=(), strict_looks=LOOKS):
    out = []
    for name in [*screens, *extra]:
        for size in SIZES:
            for look in LOOKS:
                why = known.get((name, size, look))
                marks = [pytest.mark.xfail(strict=look in strict_looks, reason=why)] if why else []
                out.append(pytest.param(name, size, look, marks=marks, id=f"{name}-{size}-{look}"))
    return out


class Walker:
    """Visits a screen once and keeps what the guard found, so the overlap test and the cut-text test share one visit."""

    def __init__(self, browser, doug, entry, tmp):
        self.browser, self.doug, self.entry, self.tmp = browser, doug, entry, tmp
        self.seen = {}

    def visit(self, name, size, look):
        key = (name, size, look)
        if key not in self.seen:
            ctx = context_for(
                self.browser, size, look
            )  # a fresh browser each time: the strip and the first-visit notes show once
            try:
                self.seen[key] = self._open(ctx.new_page(), name, size)
            finally:
                ctx.close()
        return self.seen[key]

    def _open(self, page, name, size):
        touch = size == "phone"
        if name == "demo-entry":
            page.goto(
                self.entry + "/demo"
            )  # the demo opens on Doug's grid, with the band that says who he is and its two keys
            page.wait_for_selector(".demo-mark")
        elif name in OWN_DEMO:
            home = self.tmp / f"demo-{len(self.seen)}"
            home.mkdir()
            own = _today_tray().Demo("doug", home)
            try:
                page.goto(own.base + "/app")
                page.wait_for_selector("[data-tray] [data-tray-node]")
                for step in OWN_DEMO[name]:
                    act(page, touch, step)
                page.wait_for_timeout(SETTLE)
                return overlaps(page), clipped(page)
            finally:
                own.stop()
        else:
            page.goto(self.doug.base + "/app")
            page.wait_for_selector("[data-tray] [data-tray-node]")
            for step in SCREENS[name]:
                act(page, touch, step)
        page.wait_for_timeout(SETTLE)
        return overlaps(page), clipped(page)


@pytest.fixture(scope="module")
def walker(browser, doug, entry, tmp_path_factory):
    return Walker(browser, doug, entry, tmp_path_factory.mktemp("overlap-own"))


def describe(found):
    return "\n".join(f"{o['key']}  boxes {o['boxes']}" for o in found)


@pytest.mark.parametrize("name, size, look", marked(SCREENS, OPEN_OVERLAPS, [*OWN_DEMO, "demo-entry"]))
def test_nothing_is_drawn_on_top_of_anything_else(walker, name, size, look):
    found, _ = walker.visit(name, size, look)
    assert not found, f"{name} at {size} in {look}:\n{describe(found)}"


@pytest.mark.parametrize("name, size, look", marked(SCREENS, OPEN_CUTS, [*OWN_DEMO, "demo-entry"]))
def test_no_text_is_cut_off_by_its_own_box(walker, name, size, look):
    _, cut = walker.visit(name, size, look)
    assert not cut, f"{name} at {size} in {look}:\n" + "\n".join(cut)


# ---------------------------------------------------------------- the setup questions (a blank store, answered by the person's own taps)
def setup_walk(browser, size, look):
    """Answer the setup's questions the way a person does and read each screen: {name: (overlaps, cut)}."""
    from test_g_setup_screen import served

    results = {}
    with served() as (url, world):
        ctx = context_for(browser, size, look)
        try:
            page = ctx.new_page()
            page.goto(url + "/app")
            page.wait_for_selector("#setup", state="visible")
            touch = size == "phone"
            click = (lambda loc: loc.tap()) if touch else (lambda loc: loc.click())
            for name in SETUP:
                page.wait_for_timeout(SETTLE)
                results[name] = (overlaps(page), clipped(page))
                say = page.locator("#setup [data-say]").first.inner_text()
                alternatives = page.locator("#setup [data-alternative]")
                if alternatives.count():  # the path: take the third; the path it took: keep it
                    click(alternatives.nth(2 if "this path:" in say else 0))
                elif "date" in say.lower():
                    click(page.get_by_role("button", name="Not yet known", exact=True))
                else:
                    page.locator('#setup input[type="text"], #setup textarea:not([data-paste-area])').first.fill(
                        "Pass the bar exam in the spring"
                    )
                    click(page.get_by_role("button", name="Next", exact=True))
        finally:
            ctx.close()
    return results


SETUP = ["first-question", "takes-this-path", "took-this-path", "date", "test-of-done", "pillars"]
_setup_cache = {}


@pytest.mark.parametrize("name, size, look", marked([f"setup-{n}" for n in SETUP], OPEN_OVERLAPS))
def test_nothing_overlaps_in_the_setup_questions(browser, name, size, look):
    if (size, look) not in _setup_cache:
        _setup_cache[(size, look)] = setup_walk(browser, size, look)
    found, _ = _setup_cache[(size, look)][name.removeprefix("setup-")]
    assert not found, f"{name} at {size} in {look}:\n{describe(found)}"


@pytest.mark.parametrize("name, size, look", marked([f"setup-{n}" for n in SETUP], OPEN_CUTS))
def test_no_text_is_cut_in_the_setup_questions(browser, name, size, look):
    if (size, look) not in _setup_cache:
        _setup_cache[(size, look)] = setup_walk(browser, size, look)
    _, cut = _setup_cache[(size, look)][name.removeprefix("setup-")]
    assert not cut, f"{name} at {size} in {look}:\n" + "\n".join(cut)


# ---------------------------------------------------------------- movement: every animation frame of a transition
STEP_MS = 8  # the clock of every animation moves by this much between two reads: a pair that shows for one display frame (16 ms) cannot slip through
SAMPLER = r"""([fn, rules, step]) => {
  const check = eval(fn), state = window.__frames = {n: 0, bad: [], on: true, moving: 0, idle: 0}, at = new WeakMap();
  const tick = () => {
    if (!state.on) return;
    let moving = 0;
    for (const a of document.getAnimations()) {  // stepped by hand: the read takes as long as it takes and no frame is skipped
      const end = a.effect.getComputedTiming().endTime;
      if (!at.has(a)) { at.set(a, a.currentTime || 0); a.pause(); }
      else { const t = at.get(a) + step; at.set(a, t); if (t >= end) a.finish(); else a.currentTime = t; }
      if (end !== Infinity) moving += 1;
    }
    for (const o of check(rules)) state.bad.push({frame: state.n, key: o.key, boxes: o.boxes});
    state.n += 1;
    state.moving += moving;
    state.idle = moving ? 0 : state.idle + 1;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}"""

TRANSITIONS = {
    "nine-into-a-pillar": ([], [("pillar", 0)]),
    "pillar-back-to-the-nine": ([("pillar", 0)], [("btn", "Overview")]),
    "milestone-card-opens": ([], MILESTONE),
    "milestone-card-closes": (MILESTONE, [("btn", "Close")]),
}
OPEN_MOVES = {  # (transition, size, look) -> the fault in plain words
    ("milestone-card-opens", "phone", _look): (
        "on a phone, for two frames while a Milestone's card opens, the box of its Toward bar is 3 px over the card's head (same cause as on a computer)"
    )
    for _look in LOOKS
} | {
    ("milestone-card-opens", "desktop", _look): (
        "on a computer, while a Milestone's card opens, its Toward bar sits over the card's head for a few frames "
        "(the cards around it appear with no entrance while the card is still growing); the fix is on branch day/card-surrounding-cards, set aside for the owner's look"
    )
    for _look in LOOKS
}


def poll(page, condition, seconds=30):
    for _ in range(seconds * 20):
        if page.evaluate(f"() => {condition}"):
            return
        page.wait_for_timeout(50)
    raise AssertionError(f"never true on the page: {condition}")


def frames_of(page, touch, setup, move):
    """Run `move` with the page read at every step of every animation; returns (frames before the move, what the sampler gathered)."""
    for step in setup:
        act(page, touch, step)
    page.wait_for_timeout(SETTLE)
    page.evaluate(SAMPLER, [FIND, [[list(a[:3]) for a in ALLOWED], CONTAINER], STEP_MS])
    poll(page, "window.__frames.n >= 5")  # a few frames of rest before the movement starts
    start = page.evaluate("window.__frames.n")
    for step in move:
        act(page, touch, step)
    poll(page, "window.__frames.moving > 0 && window.__frames.idle >= 12")  # it moved, and has been still for 12 reads
    return start, page.evaluate("(() => { window.__frames.on = false; return window.__frames; })()")


# strict in the light; in the dark the card fault shows only some runs (it depends on when the card's content arrives)
@pytest.mark.parametrize("name, size, look", marked(TRANSITIONS, OPEN_MOVES, strict_looks=("light",)))
def test_no_frame_of_a_transition_draws_two_things_in_one_place(browser, doug, name, size, look):
    ctx = context_for(browser, size, look)
    try:
        page = ctx.new_page()
        page.goto(doug.base + "/app")
        page.wait_for_selector("[data-tray] [data-tray-node]")
        setup, move = TRANSITIONS[name]
        start, got = frames_of(page, size == "phone", setup, move)
        assert got["moving"] >= 10, f"only {got['moving']} animation steps were seen: the movement was not read"
        bad = [b for b in got["bad"] if b["frame"] >= start]
        worst = "\n".join(f"frame {b['frame'] - start}: {b['key']}  {b['boxes']}" for b in bad[:12])
        assert not bad, (
            f"{name} at {size} in {look}: {len({b['frame'] for b in bad})} of {got['n'] - start} frames show a pair:\n{worst}"
        )
    finally:
        ctx.close()


# ---------------------------------------------------------------- the guard itself: it must see a fault, and must leave a designed layering alone
def test_the_guard_sees_what_it_is_meant_to_see(browser):
    from overlap_guard import clipped, overlaps

    page = browser.new_page()
    try:
        page.set_content(
            '<p style="position:absolute;top:10px;left:10px;margin:0">First words of the pair</p>'
            '<p style="position:absolute;top:14px;left:30px;margin:0">Second words over it</p>'
            '<p style="position:absolute;top:80px;left:10px;margin:0">Third line alone</p>'
            '<div class="sq" style="position:absolute;top:120px;left:10px;width:80px;height:50px;background:#c80">Square'
            '<span class="badge" style="position:absolute;top:2px;right:2px;background:#fff">3</span></div>'
            '<div style="position:absolute;top:200px;left:10px;width:40px;height:20px;overflow:hidden;white-space:nowrap">A line much longer than its box</div>'
            '<div style="position:absolute;top:240px;left:10px;width:40px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis">A line cut with dots</div>'
        )
        found = overlaps(page)
        assert [o["key"] for o in found] == ['p. "First words of the pair" over p. "Second words over it"'], found
        assert [c.split(" ")[0] for c in clipped(page)] == ["div."], clipped(page)
    finally:
        page.close()
