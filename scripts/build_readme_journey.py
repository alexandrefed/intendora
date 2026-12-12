"""Record the README's journey: six short loops of the REAL app, on a scratch copy of the invented example person's store.

    uv run --group browser python scripts/build_readme_journey.py --out docs/images            all six
    uv run --group browser python scripts/build_readme_journey.py --out docs/images --only 1 5  some of them

The app is served in this process on a copy of `demo/store-doug` (or an empty store for the first loop), with the service clock fixed on one
December morning, and driven by Playwright on a phone (390x844, touch, light scheme, the browser's date fixed on the same day). Playwright records
the page's own video; ffmpeg turns each recording into a GIF 390 px wide. Nothing is drawn or recoloured by the script except a small translucent
dot where a finger presses, so a viewer sees what was pressed.

Every loop: the first frame held 1.2 s, the action at the app's real speed, the last frame held 1.8 s, then faded out to the page colour and the first frame faded in from it (0.3 s each), never two frames on top of each other, so the restart is plain. Rerunning needs the browser group (Playwright with Chromium) and ffmpeg.
"""

import argparse
import contextlib
import datetime
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

from intendora import day as day_mod
from intendora import demo
from intendora.ops import OpError, connections, setup_save
from intendora.store import open_store

ROOT = Path(__file__).resolve().parents[1]
ZONE = ZoneInfo("UTC")  # the example person's own time zone (demo/doug-grid.json)
MORNING = datetime.datetime(2026, 12, 9, 8, 30, tzinfo=ZONE)  # a Wednesday
SIZE = (390, 844)
FPS = 16
FPS_OF = {1: 10, 3: 12}  # the scrolling loop moves the most pixels, so it takes fewer frames to stay small
HOLD_FIRST, HOLD_LAST, FADE = 1.2, 1.8, 0.4
WIDTH_OF = {1: 720}  # loop 1 is two panes side by side, each 360 wide
PANE = (360, 780)  # a pane: the phone's 390x844 shape at 360 wide, an even height
LOOP_1_HOLDS = (1.0, 1.8, 0.5)  # its own first hold, last hold and fade
MAIN_GOAL = "10 paying users"  # the example person's own words for his main goal
CLOCK = {"now": MORNING}
STORE = {}  # the store of the service being served (loop 1 saves through it, as an AI does)

NAMES = {
    1: "journey-1-the-setup-asks-one-question.gif",
    2: "journey-2-the-whole-grid.gif",
    3: "journey-3-inside-a-pillar.gif",
    4: "journey-4-a-square-is-a-card.gif",
    5: "journey-5-one-day.gif",
    6: "journey-6-the-evening-and-the-next-morning.gif",
}


# ------------------------------------------------------------------------------------------------ the app on a scratch store
@contextlib.contextmanager
def serving(grid, tmp, *, empty=False, prepare=None):
    """The real service on a scratch copy of the example store (or an empty one), the clock in `CLOCK`. Yields the page's address."""
    import uvicorn

    from intendora.ops import guide_graph
    from intendora.web import app as web_app

    day_mod.now_in = lambda zone: CLOCK["now"].astimezone(ZoneInfo(zone))
    var = tmp / "var"
    today = CLOCK["now"].date()
    path = demo.make_empty(var) if empty else demo.make_copy(grid, today, var)
    store = open_store(str(path))
    STORE["now"] = store
    if prepare:
        prepare(store)
    guide_graph.bind(store)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    url = f"http://127.0.0.1:{sock.getsockname()[1]}"
    app = web_app.create_app(
        store,
        allowed_origins=[url, url.replace("127.0.0.1", "localhost")],
        allowed_hosts=["127.0.0.1"],
        backup_dir=tmp / "backups",
        local_peers=("127.0.0.1", "::1"),
        demo=grid,
        demo_var=var,
        clock=lambda: CLOCK["now"],
    )
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    deadline = time.time() + 20
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    if not server.started:
        raise SystemExit("the service did not start")
    try:
        yield url
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        store.close()


def with_a_habit_and_a_quest(store):
    """The example person's first pillar holds a Milestone only; add a Habit and a Quest under it through the setup's own save path, so
    one pillar shows every kind (the Milestone has its Steps in its own block). Every rule of the save holds; a refusal stops the script."""
    now = CLOCK["now"]
    made = connections.connect_ai(store, {"name": "ChatGPT", "read_only": False}, actor="person", via="web", now=now)[
        "result"
    ]["connection"]
    ai = {
        "actor": f"agent:{made.get('slug') or connections.slug_of('ChatGPT')}",
        "via": f"ai:{made['id']}",
        "connection": made["id"],
    }
    pillar = "live-and-taking-payments"
    for body in (
        {
            "type": "Habit",
            "fields": {"title": "Check the payments page", "schedule": "daily"},
            "under": pillar,
            "reason": "A payment that fails silently costs a user.",
        },
        {
            "type": "Quest",
            "fields": {"title": "Write the launch note", "result": "The note is published and one tester has read it"},
            "under": pillar,
            "reason": "Nobody pays for what they have not heard about.",
        },
    ):
        try:
            setup_save.save(store, body, now=now, **ai)
        except OpError as refusal:
            raise SystemExit(f"the app refused the extra {body['type']}: {refusal.rule}: {refusal.message}") from None


# ------------------------------------------------------------------------------------------------ a recording
class Take:
    """One recording: a phone page whose own video is kept, with marks for where the loop starts and ends."""

    def __init__(self, browser, tmp, name, size=SIZE):
        self.dir = tmp / f"video-{name}"
        self.ctx = browser.new_context(
            viewport={"width": size[0], "height": size[1]},
            device_scale_factor=2,
            has_touch=True,
            color_scheme="light",
            record_video_dir=str(self.dir),
            record_video_size={"width": size[0], "height": size[1]},
        )
        self.began = time.monotonic()
        self.page = self.ctx.new_page()
        self.start = self.end = None

    def fix_date(self):
        self.ctx.clock.set_fixed_time(CLOCK["now"])

    def mark_start(self):
        """The loop begins here, on a still page: a margin before the mark keeps the first frame clear of the first press, whatever the video's lag."""
        self.wait(0.5)
        self.start = time.monotonic() - self.began - 0.45

    def mark_end(self):
        self.end = time.monotonic() - self.began

    def wait(self, seconds):
        self.page.wait_for_timeout(seconds * 1000)

    def dot(self, x, y):
        """A small translucent circle where a finger presses, for 300 ms."""
        self.page.evaluate(
            """([x, y]) => { const d = document.createElement("div");
            d.style.cssText = `position:fixed;left:${x - 28}px;top:${y - 28}px;width:56px;height:56px;border-radius:50%;box-sizing:border-box;
              background:rgba(25,25,25,.34);border:3px solid rgba(255,255,255,.95);box-shadow:0 0 0 2px rgba(0,0,0,.38);z-index:2147483647;pointer-events:none;
              transform:scale(.55);opacity:0;transition:transform 120ms ease-out, opacity 120ms ease-out`;
            document.body.appendChild(d);
            requestAnimationFrame(() => { d.style.transform = "scale(1)"; d.style.opacity = "1"; });
            setTimeout(() => { d.style.opacity = "0"; }, 330); setTimeout(() => d.remove(), 450); }""",
            [x, y],
        )

    def tap(self, locator, settle=0.3):
        """Press the element's centre, with the dot, as a finger would."""
        locator.scroll_into_view_if_needed()
        box = locator.bounding_box()
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        self.dot(x, y)
        self.wait(0.16)
        self.page.touchscreen.tap(x, y)
        self.wait(settle)

    def finish(self):
        video = self.page.video
        self.ctx.close()
        return Path(video.path())


# ------------------------------------------------------------------------------------------------ the video to a loop GIF
def run(*args):
    done = subprocess.run(args, capture_output=True, text=True)
    if done.returncode:
        raise SystemExit(f"{args[0]} failed: {done.stderr[-600:]}")


def corner_colour(png):
    """The colour of a frame's own top-left pixel (the page background), as 0xRRGGBB for ffmpeg's fade filter."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(png), "-vf", "crop=1:1:0:0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return f"0x{raw[0]:02X}{raw[1]:02X}{raw[2]:02X}"


def make_gif(video, start, end, out, tmp, fps=FPS, width=SIZE[0], holds=(HOLD_FIRST, HOLD_LAST, FADE)):
    """The first frame faded in from the page colour and held, the action, the last frame held, then faded out to the page colour: two different frames are never drawn on top of each other."""
    hold_first, hold_last, _ = holds
    fade = 0.3
    clip = end - start
    first = tmp / f"{out.stem}-first.png"
    run("ffmpeg", "-y", "-ss", f"{start:.3f}", "-i", str(video), "-frames:v", "1", str(first))
    colour = corner_colour(first)
    total_a = fade + hold_first + clip + hold_last + fade
    graph = (
        f"[0:v]fps={fps},trim=start={start:.3f}:end={end:.3f},setpts=PTS-STARTPTS,scale={width}:-2:flags=lanczos,"
        f"tpad=start_mode=clone:start_duration={hold_first + fade}:stop_mode=clone:stop_duration={hold_last + fade},format=yuv420p,"
        f"fade=t=in:st=0:d={fade}:color={colour},fade=t=out:st={total_a - fade:.3f}:d={fade}:color={colour},"
        f"split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=full[p];[s1][p]paletteuse=dither=none:diff_mode=rectangle"
    )
    run(
        "ffmpeg",
        "-y",
        "-i",
        str(video),
        "-filter_complex",
        graph,
        "-t",
        f"{total_a:.3f}",
        "-loop",
        "0",
        str(out),
    )
    return total_a


# ------------------------------------------------------------------------------------------------ the page's own words and keys
def ready_board(page):
    page.wait_for_function("document.querySelectorAll('[role=gridcell]').length >= 81")
    page.wait_for_timeout(1600)


def calm(take):
    """Put the morning strip away (its own Skip key), so the board has the room: the app's own press, made before the loop begins."""
    skip = take.page.get_by_role("button", name="Skip")
    if skip.count():
        skip.first.tap()
        take.wait(0.8)


def square(page, node):
    return page.locator(f'[data-view="overview"] [data-node="{node}"]').first


# ------------------------------------------------------------------------------------------------ the six loops
def an_ai(store):
    """The person's own AI app, connected as it is in Settings: the identity its saves carry."""
    made = connections.connect_ai(
        store, {"name": "ChatGPT", "read_only": False}, actor="person", via="web", now=CLOCK["now"]
    )["result"]["connection"]
    return {
        "actor": f"agent:{made.get('slug') or connections.slug_of('ChatGPT')}",
        "via": f"ai:{made['id']}",
        "connection": made["id"],
    }


def ai_saves(ai, body):
    """What the AI does when the person has answered in its chat: one save through the setup's own path. A refusal stops the script."""
    try:
        return setup_save.save(STORE["now"], body, now=CLOCK["now"], **ai)
    except OpError as refusal:
        raise SystemExit(f"the app refused the AI's save: {refusal.rule}: {refusal.message}") from None


def back_to_the_page(page):
    """The person comes back from their AI app to the page: the window gets focus, and the setup reads the day again (it never polls)."""
    page.evaluate("() => window.dispatchEvent(new Event('focus'))")


CHAT = """<html><head><link rel="stylesheet" href="%(url)s/static/css/tokens.css"><style>
html,body{margin:0;height:100%%;background:var(--surface-page,#F6F5F2);color:var(--text-primary,#20292B);font-family:var(--typography-body-font-family,system-ui,sans-serif)}
.slab{box-sizing:border-box;margin:14px 12px;height:calc(100%% - 28px);border-radius:22px;background:var(--surface-panel,#fff);box-shadow:0 1px 0 #fff inset,3px 4px 0 rgba(32,41,43,.10),6px 10px 22px rgba(32,41,43,.10);padding:16px 14px;display:flex;flex-direction:column;gap:12px;overflow:hidden}
h1{margin:0 0 4px;font-size:18px;font-weight:700;letter-spacing:-.01em}
.b{max-width:82%%;padding:11px 14px;border-radius:18px;font-size:15.5px;line-height:1.38;opacity:0;transition:opacity 220ms ease}
.b.on{opacity:1}
.ai{align-self:flex-start;background:var(--surface-subtle,#EEF0EF);border-bottom-left-radius:6px}
.me{align-self:flex-end;background:var(--key-green,#2E9E3F);color:var(--key-text,#0b1f10);border-bottom-right-radius:6px;box-shadow:2px 3px 0 var(--key-green-side,#1c6a2a)}
.b[hidden]{display:none}
</style></head><body><div class="slab"><h1>Your AI app</h1><div id="log" style="display:flex;flex-direction:column;gap:12px"></div></div></body></html>"""


def say(take, who, words):
    """One bubble in the drawn conversation ('ai' or 'me'); it fades in."""
    take.page.evaluate(
        """([who, words]) => { const b = document.createElement("div"); b.className = "b " + who; b.textContent = words;
        document.getElementById("log").appendChild(b); requestAnimationFrame(() => requestAnimationFrame(() => b.classList.add("on"))); }""",
        [who, words],
    )


def both_mark(a, b, which):
    """The same instant on both recordings: the loop starts (or ends) here."""
    if which == "start":
        a.wait(0.5)
    now = time.monotonic()
    for t in (a, b):
        if which == "start":
            t.start = now - t.began - 0.45
        else:
            t.end = now - t.began


def side_by_side(app, talk, tmp):
    """The real page (left of it the drawn conversation) as one video, each pane 360 wide, started at the loop's mark."""
    clip = min(app.end - app.start, talk.end - talk.start)
    a, b = app.finish(), talk.finish()
    out = tmp / "l1-both.mp4"
    run(
        "ffmpeg", "-y", "-ss", f"{talk.start:.3f}", "-t", f"{clip:.3f}", "-i", str(b),
        "-ss", f"{app.start:.3f}", "-t", f"{clip:.3f}", "-i", str(a),
        "-filter_complex", f"[0:v]scale={PANE[0]}:{PANE[1]}:flags=lanczos,fps=30[l];[1:v]scale={PANE[0]}:{PANE[1]}:flags=lanczos,fps=30[r];[l][r]hstack",
        "-an", "-pix_fmt", "yuv420p", str(out),
    )  # fmt: skip
    return out, 0.0, clip


def loop_1(browser, tmp):
    """The setup is asked by the person's own AI. Left: the conversation, drawn in the app's own look (words from the real setup). Right: the real
    setup page, which moves by itself as each real save arrives through the connector, as an AI makes it."""
    with serving("build", tmp / "l1", empty=True) as url:
        ai = an_ai(STORE["now"])
        state = json.loads(urllib.request.urlopen(url + "/api/setup/state").read())
        question_1 = state["next"]["shown"]["ask"]
        app = Take(browser, tmp, "l1-app")
        app.fix_date()
        app.page.goto(url)
        app.page.get_by_role("button", name="Next").first.wait_for()
        talk = Take(browser, tmp, "l1-talk", size=PANE)
        talk.page.set_content(CHAT % {"url": url})
        talk.page.wait_for_timeout(800)
        app.wait(1.2)
        both_mark(app, talk, "start")
        talk.wait(0.4)
        say(talk, "ai", question_1)
        talk.wait(2.6)
        say(talk, "me", "Ten people paying for my app")
        talk.wait(1.8)
        say(talk, "ai", "Got it: ten people paying for your app. Saving that.")
        goal = ai_saves(
            ai,
            {
                "type": "Goal",
                "fields": {"role": "centre", "title": "Ten people paying for my app"},
                "reason": "I want my own work to pay for itself.",
            },
        )
        talk.wait(2.6)  # the page follows by itself (its check runs every second and a half)
        question_2 = json.loads(urllib.request.urlopen(url + "/api/setup/state").read())["next"]["shown"]["ask"]
        say(talk, "ai", question_2)
        talk.wait(2.4)
        say(talk, "me", "Ten people paying for my app by spring.")
        talk.wait(1.8)
        say(talk, "ai", "Saving that, thank you.")
        ai_saves(
            ai, {"id": goal["result"]["node"]["id"], "fields": {"told_as": "Ten people paying for my app by spring."}}
        )
        talk.wait(2.6)
        both_mark(app, talk, "end")
        return side_by_side(app, talk, tmp)


def loop_2(browser, tmp):
    """The whole grid, then a press on one pillar and the view travels to its 3x3."""
    with serving("doug", tmp / "l2", prepare=with_a_habit_and_a_quest) as url:
        t = Take(browser, tmp, "l2")
        t.fix_date()
        t.page.goto(url)
        ready_board(t.page)
        calm(t)
        t.mark_start()
        t.wait(0.6)
        t.tap(square(t.page, "live-and-taking-payments"), 0.4)
        t.wait(1.6)
        t.mark_end()
        return t.finish(), t.start, t.end


def loop_5(browser, tmp):
    """One day: the Habit's Done (its square rises and goes green, the count moves), then the Milestone key's Done next step."""
    with serving("doug", tmp / "l5") as url:
        t = Take(browser, tmp, "l5")
        t.fix_date()
        t.page.goto(url)
        ready_board(t.page)
        calm(t)
        t.page.evaluate("window.scrollTo(0, 120)")  # the board's squares and both keys stay in view the whole time
        t.wait(0.8)
        t.mark_start()
        t.tap(
            t.page.locator(".tray").get_by_role("button", name="Done", exact=True).first, 0.3
        )  # the Habit "Laptop shut at 7 pm"
        t.wait(2.2)
        t.tap(t.page.locator(".tray").get_by_role("button", name="Done next step").first, 0.3)
        t.wait(1.8)
        t.mark_end()
        return t.finish(), t.start, t.end


PILLAR = "live-and-taking-payments"
MILESTONE = "checkout-works-on-the"


def open_the_pillar(t):
    """From the board, press the first pillar: its 3x3."""
    t.tap(square(t.page, PILLAR), 0.4)
    t.wait(1.6)


def loop_3(browser, tmp):
    """Inside a pillar: its 3x3 with a Milestone, a Habit and a Quest; a slow scroll down to the day's keys and back."""
    with serving("doug", tmp / "l3", prepare=with_a_habit_and_a_quest) as url:
        t = Take(browser, tmp, "l3")
        t.fix_date()
        t.page.goto(url)
        ready_board(t.page)
        calm(t)
        open_the_pillar(t)
        t.mark_start()
        t.wait(0.9)
        for _ in range(10):  # a slow, steady scroll down (never a jump)
            t.page.evaluate("window.scrollBy(0, 18)")
            t.wait(0.1)
        t.wait(0.7)
        for _ in range(10):
            t.page.evaluate("window.scrollBy(0, -18)")
            t.wait(0.1)
        t.wait(0.4)
        t.mark_end()
        return t.finish(), t.start, t.end


def loop_4(browser, tmp):
    """A square is a card: the Milestone's square is pressed; its card opens; the Toward row above it is pressed."""
    with serving("doug", tmp / "l4", prepare=with_a_habit_and_a_quest) as url:
        t = Take(browser, tmp, "l4")
        t.fix_date()
        t.page.goto(url)
        ready_board(t.page)
        calm(t)
        open_the_pillar(t)
        t.mark_start()
        t.tap(t.page.locator(f'[data-node="{MILESTONE}"]:visible').first, 0.4)
        t.wait(1.8)
        t.tap(t.page.locator("button.toward-row:visible").first, 0.4)  # the row above the card: where this square leads
        t.wait(1.8)
        t.mark_end()
        return t.finish(), t.start, t.end


def loop_6(browser, tmp):
    """The evening, then the next morning: the day's keys done (green), the clock moves one day, the page is brought back to the front."""
    with serving("doug", tmp / "l6", prepare=with_a_habit_and_a_quest) as url:
        t = Take(browser, tmp, "l6")
        t.fix_date()
        t.page.goto(url)
        ready_board(t.page)
        calm(t)
        for _ in range(4):  # the Habits are done; the Milestone keeps its next Step for the morning
            done = t.page.get_by_role("button", name="Done", exact=True)
            if not done.count():
                break
            t.tap(done.first, 0.3)
            t.wait(1.2)
        t.page.evaluate("window.scrollTo(0, 0)")
        t.wait(1.0)
        t.mark_start()
        t.wait(1.0)
        CLOCK["now"] = MORNING + datetime.timedelta(days=1)
        t.fix_date()
        t.page.goto(url)  # the app opened again the next morning
        ready_board(t.page)
        t.wait(1.0)
        t.mark_end()
        return t.finish(), t.start, t.end


LOOPS = {1: loop_1, 2: loop_2, 3: loop_3, 4: loop_4, 5: loop_5, 6: loop_6}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(ROOT / "docs" / "images"), help="where the GIFs go")
    ap.add_argument("--only", type=int, nargs="*", help="the loops to record (1 to 6); all by default")
    args = ap.parse_args(argv)
    from playwright.sync_api import sync_playwright

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="journey-"))
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            for n in args.only or sorted(LOOPS):
                CLOCK["now"] = MORNING
                video, start, end = LOOPS[n](browser, tmp)
                length = make_gif(
                    video,
                    start,
                    end,
                    out / NAMES[n],
                    tmp,
                    FPS_OF.get(n, FPS),
                    WIDTH_OF.get(n, SIZE[0]),
                    LOOP_1_HOLDS if n == 1 else (HOLD_FIRST, HOLD_LAST, FADE),
                )
                size = (out / NAMES[n]).stat().st_size
                print(f"{NAMES[n]}: {length:.1f} s, {size / 1e6:.2f} MB", file=sys.stderr)
            browser.close()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
