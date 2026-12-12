"""The README's moving picture: one invented grid built up day by day, on the real app.

Run (one command, about a minute):  uv run --group browser python scripts/build_readme_animation.py --out docs/images

What it does, in order:
1. Writes a fuller invented grid for one invented person (no real person, no real product) and, for each day, loads the part of it
   that exists by that day into a scratch store with the app's own loader. Day 1 is the main goal and one pillar with a square
   or two; each day adds more, until on the last day all eight pillars have all eight squares.
2. Serves that store with the real service (a fixed test clock) and photographs the 9x9 board alone, twice: in the morning
   (nothing done) and in the evening (that day's Steps, Quests and Habits done through the service's own `record_event`, so every
   height and colour is the app's own).
3. Draws the caption ("Day 1" ...) under each board by the page itself, in the system font and the page's text colour, then
   joins the pictures with ffmpeg: morning, a short cross-fade to evening, then the next day's morning; the last frame holds, then fades out to the page colour and the first fades in.
Nothing is recoloured by hand: change the app's look, run the command again, and the picture follows.
"""

import argparse
import base64
import datetime
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

DAYS = 8
FIRST_DAY = datetime.date(2026, 12, 1)
LOOP_SECONDS = 10.0
FINAL_HOLD = 1.5
WIDTH = 720
MAX_BYTES = 4_000_000
FPS = 10

MAIN = {
    "id": "reach-ten-thousand",
    "type": "Goal",
    "title": "10,000 paying users",
    "important": False,
    "urgent": False,
    "owner": "person",
    "centre": True,
    "told_as": "Grow my small budgeting app to 10,000 paying users.",
    "test_of_done": "Ten thousand people are paying for it this month.",
    "target_date": "2028-12-31",
}

# Eight pillars: (id, title, icon, the day it first appears, its eight squares). Each square is (kind, title, important, urgent).
# A square's position around its pillar is its place in the list. Quests are helped along by an agent, the rest by the person.
PILLARS = [
    (
        "solid-product",
        "Solid product",
        "terminal-window",
        1,
        [
            ("Milestone", "Sync works offline", 1, 1),
            ("Step", "Fix the import bug", 1, 1),
            ("Habit", "Ship one small fix", 1, 0),
            ("Quest", "Write the release notes", 0, 1),
            ("Step", "Add a dark theme", 0, 0),
            ("Milestone", "Ten releases without a rollback", 1, 0),
            ("Habit", "Read the crash reports", 0, 1),
            ("Step", "Delete one unused setting", 0, 0),
        ],
    ),
    (
        "clear-pricing",
        "Clear pricing",
        "notebook",
        2,
        [
            ("Step", "Write the pricing page", 1, 1),
            ("Milestone", "Pricing page converts", 1, 0),
            ("Quest", "Compare three rival prices", 0, 1),
            ("Habit", "Read one pricing teardown", 0, 0),
            ("Step", "Add a yearly plan", 1, 0),
            ("Step", "Show the price in the app", 0, 1),
            ("Milestone", "Yearly plan live", 1, 1),
            ("Habit", "Check the price page weekly", 0, 0),
        ],
    ),
    (
        "talk-to-users",
        "Talk to users",
        "phone-call",
        2,
        [
            ("Habit", "One user call", 1, 0),
            ("Step", "Book five calls", 1, 1),
            ("Milestone", "Twenty calls done", 1, 0),
            ("Quest", "Summarise the call notes", 0, 1),
            ("Step", "Ask what they almost left for", 0, 0),
            ("Habit", "Reply to every feedback email", 0, 1),
            ("Step", "Tag the notes by theme", 0, 0),
            ("Milestone", "Top three requests known", 1, 1),
        ],
    ),
    (
        "word-of-mouth",
        "Word of mouth",
        "users-three",
        3,
        [
            ("Step", "Add an invite link", 1, 0),
            ("Milestone", "First hundred invited", 1, 1),
            ("Habit", "Thank one new user", 0, 0),
            ("Quest", "Draft a short thank-you note", 0, 1),
            ("Step", "Ask five users for a quote", 0, 0),
            ("Step", "Put quotes on the site", 0, 1),
            ("Milestone", "Ten shared stories", 1, 0),
            ("Habit", "Answer one forum question", 0, 0),
        ],
    ),
    (
        "smooth-payments",
        "Smooth payments",
        "credit-card",
        4,
        [
            ("Milestone", "Checkout works live", 1, 1),
            ("Step", "Test a refund", 1, 1),
            ("Quest", "List every payment error", 0, 1),
            ("Habit", "Check failed payments", 1, 0),
            ("Step", "Send receipts by email", 0, 0),
            ("Milestone", "No failed payment unread", 1, 0),
            ("Step", "Add a second currency", 0, 1),
            ("Habit", "Reconcile the week's income", 0, 0),
        ],
    ),
    (
        "steady-health",
        "Steady health",
        "bed",
        5,
        [
            ("Habit", "In bed by 11", 1, 0),
            ("Habit", "A walk at lunch", 1, 1),
            ("Milestone", "Three calm months", 1, 0),
            ("Step", "Book a check-up", 0, 1),
            ("Step", "Buy a better chair", 0, 0),
            ("Quest", "Find a standing-desk plan", 0, 1),
            ("Habit", "No screen after 10", 0, 0),
            ("Milestone", "A holiday booked", 1, 1),
        ],
    ),
    (
        "keep-them-paying",
        "Keep them paying",
        "list-checks",
        6,
        [
            ("Step", "Email people who cancelled", 1, 1),
            ("Milestone", "Cancellations halved", 1, 0),
            ("Habit", "Read one cancel reason", 0, 1),
            ("Quest", "Group the cancel reasons", 0, 0),
            ("Step", "Offer a pause instead", 1, 0),
            ("Step", "Add a welcome series", 0, 0),
            ("Milestone", "Most users still here after a year", 1, 1),
            ("Habit", "Send one useful tip", 0, 1),
        ],
    ),
    (
        "finish-first",
        "Finish first",
        "target",
        7,
        [
            ("Step", "List every open project", 1, 1),
            ("Milestone", "Only two projects open", 1, 0),
            ("Habit", "One thing at a time", 0, 1),
            ("Quest", "Archive the old repos", 0, 0),
            ("Step", "Close two side projects", 1, 0),
            ("Step", "Write the not-doing list", 0, 1),
            ("Milestone", "A full month of finishing", 1, 1),
            ("Habit", "Review the list on Sunday", 0, 0),
        ],
    ),
]


def appears_on(pillar_day, index):
    """The day square number `index` (0 to 7) of a pillar first exists: the squares spread over the days left to build."""
    return pillar_day + (index * (DAYS + 1 - pillar_day)) // (DAYS + 1)


def slug(text):
    return "-".join("".join(c if c.isalnum() else " " for c in text.lower()).split())


def grid_for_day(day):
    """The invented grid as it stands on day `day` (1 to DAYS), in the loader's own file format."""
    today = FIRST_DAY + datetime.timedelta(days=day - 1)
    nodes, links = [MAIN], []
    rank = 0
    for pid, title, icon, first_day, squares in PILLARS:
        if first_day > day:
            continue
        rank += 1
        nodes.append(
            {
                "id": pid,
                "type": "Goal",
                "title": title,
                "important": False,
                "urgent": False,
                "owner": "person",
                "role": "pillar",
                "lasting": True,
                "icon": icon,
            }
        )
        links.append(
            {
                "type": "SUPPORTS",
                "from": pid,
                "to": MAIN["id"],
                "position": rank,
                "rank": rank,
                "reason_source": "person",
                "reason": f"{title} is one of the eight things that have to hold for this to happen.",
            }
        )
        for index, (kind, name, important, urgent) in enumerate(squares):
            if appears_on(first_day, index) > day:
                continue
            node = {
                "id": f"{pid}-{slug(name)}",
                "type": kind,
                "title": name,
                "important": bool(important),
                "urgent": bool(urgent),
                "owner": "agent:helper" if kind == "Quest" else "person",
            }
            if kind == "Step":
                node["due_date"] = today.isoformat()
            elif kind == "Habit":
                node.update(
                    {
                        "minimum": "Do the smallest version of it.",
                        "daily_target": 1,
                        "mode": "count",
                        "time_slots": [],
                        "schedule": {"kind": "daily"},
                    }
                )
            elif kind == "Milestone":
                node.update({"test_of_done": f"{name}, and I can show it.", "target_date": "2027-06-30"})
            elif kind == "Quest":
                node["result"] = f"{name}: done and left for me to read."
            nodes.append(node)
            links.append(
                {
                    "type": "SUPPORTS",
                    "from": node["id"],
                    "to": pid,
                    "position": index + 1,
                    "rank": index + 1,
                    "reason_source": "person",
                    "reason": f"It moves {title.lower()} forward in a small, real way.",
                }
            )
            if kind == "Quest":  # a Quest is Steps to a result: one Step, in its own block, for the agent to finish
                step = {
                    "id": node["id"] + "-step",
                    "type": "Step",
                    "title": "Do it and leave the result",
                    "important": False,
                    "urgent": False,
                    "owner": "agent:helper",
                    "due_date": today.isoformat(),
                }
                nodes.append(step)
                links.append({"type": "STEP_OF", "step": step["id"], "quest": node["id"], "pos": 1})
    return {
        "format": "intendora-grid/1",
        "note": "An invented person's grid, written for the README animation only: no real person, no real product.",
        "settings": {"time_zone": "UTC", "day_start": "04:00", "start_goal": PILLARS[0][0], "daily_time": "01:00"},
        "nodes": nodes,
        "links": links,
    }


class Service:
    """The real service over a scratch store holding one day's grid, on a clock that never moves."""

    def __init__(self, day, work):
        import uvicorn

        from intendora import loader
        from intendora.store import open_store
        from intendora.web.app import create_app

        self.today = FIRST_DAY + datetime.timedelta(days=day - 1)
        self.now = datetime.datetime.combine(self.today, datetime.time(9, 0), tzinfo=datetime.UTC)
        self.grid = grid_for_day(day)
        self.path = work / f"store-day-{day}"
        self.store = open_store(str(self.path))
        loader.load_grid(self.store, self.grid, now=self.now)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        app = create_app(self.store, allowed_origins=[self.url], clock=lambda: self.now)
        self.server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        self.thread = threading.Thread(target=lambda: self.server.run(sockets=[sock]), daemon=True)
        self.thread.start()
        end = time.monotonic() + 20
        while not self.server.started and time.monotonic() < end:
            time.sleep(0.05)
        if not self.server.started:
            raise RuntimeError("the service did not start")

    def close(self):
        self.server.should_exit = True
        self.thread.join(timeout=10)
        self.store.close()
        shutil.rmtree(self.path, ignore_errors=True)  # the next scheme builds this day again from nothing

    def done_everything(self, page):
        """The evening: every Step and Habit of the day marked done through the page's own write path. A Quest is an agent's: the
        agent finishes it (the service's own record, as the agent's door would) and the person accepts it through the page."""
        from intendora.ops import record

        ids = [n["id"] for n in self.grid["nodes"] if n["type"] in ("Step", "Habit") and n["owner"] == "person"]
        out = page.evaluate(
            """async (ids) => {
              const out = [];
              for (const id of ids) {
                const r = await fetch('/api/ops/record_event', {method: 'POST', headers: {'Content-Type': 'application/json'},
                  body: JSON.stringify({kind: 'done', node_id: id, idempotency_key: 'anim-' + id})});
                out.push([id, r.status]);
              }
              return out;
            }""",
            ids,
        )
        events = []
        for n in self.grid["nodes"]:
            if n["type"] == "Quest":
                done = record.record_event(
                    self.store,
                    {
                        "kind": "done",
                        "node_id": n["id"],
                        "idempotency_key": "anim-agent-" + n["id"],
                        "evidence": n["result"],
                    },
                    actor="agent:helper",
                    via="mcp",
                    now=self.now,
                )
                events.append((n["id"], done["result"]["event_id"]))
        if events:
            out += page.evaluate(
                """async (events) => {
                  const out = [];
                  for (const [id, event] of events) {
                    const r = await fetch('/api/ops/acknowledge', {method: 'POST', headers: {'Content-Type': 'application/json'},
                      body: JSON.stringify({event_id: event, outcome: 'accept', idempotency_key: 'anim-ack-' + id})});
                    out.push([id, r.status]);
                  }
                  return out;
                }""",
                events,
            )
        return out


BOARD = ".stage > .views > .board"


def settle(page):
    """The page loaded and showing the whole 9x9: with one pillar the app opens that pillar's 3x3, so press its own Overview key."""
    page.locator("[role=gridcell] >> visible=true").first.wait_for(timeout=20000)
    page.wait_for_load_state("networkidle")
    overview = page.get_by_role("button", name="Overview", exact=True)
    if overview.count() and overview.first.is_visible():
        overview.first.click()
    page.wait_for_function(
        "(sel) => { const b = [...document.querySelectorAll(sel)].find((e) => e.getBoundingClientRect().width > 0);"
        " return !!b && b.querySelectorAll('[role=gridcell]').length === 81; }",
        arg=BOARD,
        timeout=20000,
    )
    page.add_style_tag(
        content="*{transition:none!important;animation:none!important}.badge-layer{display:none!important}"
        # Only the board is photographed: everything else on the page is made invisible (it keeps its place, so the board does not
        # move), and the app's own "start here" and "next key" rings and the key numbers, which belong to the day's tray, are left out of a picture of the grid.
        ".is-next .tk,[data-first-visit]{outline:none!important}body *{visibility:hidden!important}"
        ".stage > .views > .board, .stage > .views > .board *{visibility:visible!important}"
    )
    page.mouse.move(0, 0)
    page.evaluate("() => document.activeElement && document.activeElement.blur()")
    page.wait_for_timeout(500)


def photograph(page, service, path):
    """Open the page fresh and photograph the 9x9 board alone."""
    page.goto(service.url)
    settle(page)
    box = page.locator(f"{BOARD} >> visible=true").first.bounding_box()
    pad = 26  # room for the squares' shadows and the panel's own, which fall outside the element's box
    page.screenshot(
        path=str(path),
        animations="disabled",
        clip={
            "x": box["x"] - pad,
            "y": box["y"] - pad,
            "width": box["width"] + 2 * pad,
            "height": box["height"] + 2 * pad,
        },
    )


def compose(page, board_png, out_png, text, colours, size):
    data = base64.b64encode(board_png.read_bytes()).decode()
    w, h = size
    page.set_viewport_size({"width": w, "height": h})
    page.set_content(
        f"""<html><body style="margin:0;background:{colours["page"]};width:{w}px;height:{h}px;display:flex;flex-direction:column;
        align-items:center;justify-content:center;gap:22px;font-family:system-ui,-apple-system,'Segoe UI',sans-serif">
        <img id="b" src="data:image/png;base64,{data}" style="display:block;width:{w - 80}px;height:auto">
        <div style="color:{colours["text"]};font-size:36px;font-weight:680;letter-spacing:-0.01em;height:44px;line-height:44px">{text}</div>
        </body></html>"""
    )
    page.wait_for_function("document.getElementById('b').complete")
    page.screenshot(path=str(out_png))


def page_colours(page):
    return page.evaluate(
        """() => { const s = getComputedStyle(document.body);
          return {page: s.backgroundColor, text: s.color}; }"""
    )


def shoot_everything(work, scheme):
    from playwright.sync_api import sync_playwright

    frames = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(
            viewport={"width": 1280, "height": 1000},
            device_scale_factor=2,
            color_scheme=scheme,
            locale="en",
            bypass_csp=True,
        )
        page = context.new_page()
        compose_page = context.new_page()
        colours = None
        boards = []
        for day in range(1, DAYS + 1):
            service = Service(day, work)
            try:
                morning = work / f"{scheme}-day{day}-morning.png"
                evening = work / f"{scheme}-day{day}-evening.png"
                photograph(page, service, morning)
                if colours is None:
                    colours = page_colours(page)
                result = service.done_everything(page)
                bad = [r for r in result if r[1] != 200]
                if bad:
                    raise RuntimeError(f"day {day}: the service refused {bad}")
                photograph(page, service, evening)
            finally:
                service.close()
            boards.append((day, morning, evening))
        # One size for every picture: the largest board, so nothing jumps.
        from struct import unpack

        def png_size(path):
            with open(path, "rb") as f:
                head = f.read(24)
            return unpack(">II", head[16:24])

        board_w, board_h = max((png_size(b[2]) for b in boards), key=lambda s: s[0] * s[1])
        size = (board_w + 80, board_h + 150)
        for day, morning, evening in boards:
            for state, path in (("morning", morning), ("evening", evening)):
                out = work / f"{scheme}-frame-day{day}-{state}.png"
                compose(compose_page, path, out, f"Day {day}", colours, size)
                frames.append(out)
        browser.close()
    return frames, size


def corner_colour(png):
    """The colour of a frame's own top-left pixel (the page background), as 0xRRGGBB for ffmpeg's fade filter."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(png), "-vf", "crop=1:1:0:0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return f"0x{raw[0]:02X}{raw[1]:02X}{raw[2]:02X}"


def make_gif(frames, out_gif):
    """Morning, fade to evening, hold, fade to the next morning; the last evening holds."""
    n = len(frames)
    days = n // 2
    final = FINAL_HOLD
    per_day = (LOOP_SECONDS - final) / days
    fade = 0.28
    morning_hold = max(per_day * 0.34, fade)
    evening_hold = max(per_day - morning_hold - 2 * fade, 0.1)
    inputs, chain, lengths = [], [], []
    for i, f in enumerate(frames):
        hold = (morning_hold if i % 2 == 0 else evening_hold) + (fade if i < n - 1 else 0)
        if i == n - 1:
            hold = final + fade
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{hold + fade:.3f}", "-i", str(f)]
        lengths.append(hold + fade)
    prev = "[0:v]"
    offset = 0.0
    for i in range(1, n):
        hold_prev = (morning_hold if (i - 1) % 2 == 0 else evening_hold) + fade
        offset += hold_prev
        label = f"[x{i}]"
        chain.append(f"{prev}[{i}:v]xfade=transition=fade:duration={fade}:offset={offset - fade:.3f}{label}")
        prev = label
    # The loop point: the last grid faded out to the page colour and the first faded in from it, never two frames on top of each other.
    colour = corner_colour(frames[0])
    length = sum(float(x) for x in lengths) - (n - 1) * fade
    chain.append(
        f"{prev}tpad=start_mode=clone:start_duration=0.3:stop_mode=clone:stop_duration=0.3,"
        f"fade=t=in:st=0:d=0.3:color={colour},fade=t=out:st={length + 0.3:.3f}:d=0.3:color={colour},"
        f"fps={FPS},scale={WIDTH}:-2:flags=lanczos,split[a][b];[a]palettegen=max_colors=256:stats_mode=diff[p];"
        f"[b][p]paletteuse=dither=bayer:bayer_scale=5"
    )
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        *inputs,
        "-filter_complex",
        ";".join(chain),
        "-loop",
        "0",
        str(out_gif),
    ]
    subprocess.run(cmd, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", default="docs/images", help="the folder the GIFs are written to")
    parser.add_argument("--keep", default=None, help="a folder to keep the frames in (they are deleted otherwise)")
    parser.add_argument("--only", choices=["light", "dark"], default=None)
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="readme-animation-"))
    try:
        for scheme in [args.only] if args.only else ["light", "dark"]:
            started = time.monotonic()
            frames, size = shoot_everything(work, scheme)
            name = "grid-through-the-days.gif" if scheme == "light" else "grid-through-the-days-dark.gif"
            make_gif(frames, out / name)
            kb = (out / name).stat().st_size / 1000
            print(f"{out / name}: {kb:.0f} kB, {DAYS} days, {time.monotonic() - started:.0f} s")
            if kb * 1000 > MAX_BYTES:
                print("  over the 4 MB limit", file=sys.stderr)
            if args.keep:
                keep = Path(args.keep)
                keep.mkdir(parents=True, exist_ok=True)
                for f in frames:
                    shutil.copy(f, keep / f.name)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
