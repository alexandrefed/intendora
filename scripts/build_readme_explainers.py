"""The README's explainer animations. Three are drawn with the app's own look; the fourth, how it uses Relate, is the page docs/how-it-uses-relate.html.

Run (one command):  uv run --group browser python scripts/build_readme_explainers.py --out docs/images

Each explainer is a small HTML page under scripts/readme_explainers/ that imports the app's own stylesheet and square code from src/intendora/web/static: a square in it is
the app's square (paintSquare, the relief, the kinds' icons, the ramp from Ember to Meadow, the pillars' night-to-sea colours, the board wash, the system font). A page
exposes window.DURATION and window.render(t) and draws one instant at a time, so every frame is exact. This script serves the two folders to a browser, asks for each
frame, and ffmpeg joins them: the first frame is held 1.0 s (it is the page's own first 1.0 s), the last frame 1.8 s, then faded out to the page colour and the first frame faded in from it (0.3 s each), so
the loop point is calm and no two frames are ever drawn on top of each other. Change the app's look, run the command again, and the pictures follow.

The Relate explainer is a stepped page made with the visual-explainer kit (source: scripts/readme_explainers/how-it-uses-relate.src.html, rendered by the kit into the
self-contained docs/how-it-uses-relate.html; the kit is not part of this repository). Its picture is made from that rendered page: this script opens it, clicks Next through the
steps, takes one picture of each step, and holds each for the time its caption takes to read, with the same calm loop point.
"""

import argparse
import mimetypes
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "src" / "intendora" / "web" / "static"
PAGES_DIR = ROOT / "scripts" / "readme_explainers"
BASE = "http://explainers.test"
NAMES = ["explain-main-goal-and-pillars", "explain-inside-a-pillar", "explain-one-day"]
KIT_PAGES = {
    "how-it-uses-relate": "explain-how-it-uses-relate"
}  # the rendered page in docs/ and the file name of its GIF
KIT_WIDTH = 840  # the picture of a kit page is wider than the others: the diagram and its caption
FPS = 12
WIDTH = 720
LAST_HOLD = 1.8
FADE = 0.3
MAX_BYTES = 3_000_000


def serve(route):
    path = route.request.url.removeprefix(BASE)
    folder, rest = ("/app/", STATIC) if path.startswith("/app/") else ("/ex/", PAGES_DIR)
    if path.startswith("/page/"):
        folder, rest, path = "/page/", PAGES_DIR, "/page/" + path.removeprefix("/page/")
    target = rest / path.removeprefix(folder).split("?")[0]
    if not target.is_file():
        route.fulfill(status=404, body="not found")
        return
    kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    route.fulfill(
        status=200,
        body=target.read_bytes(),
        content_type=kind + ("; charset=utf-8" if kind.startswith(("text/", "application/javascript")) else ""),
    )


def shoot(playwright, name, scheme, frames):
    browser = playwright.chromium.launch()
    # a page may draw on a smaller canvas (window.CANVAS css px, square) that is shown larger: its text and squares grow with it
    probe = browser.new_page()
    probe.route(f"{BASE}/**", serve)
    probe.goto(f"{BASE}/page/{name}.html")
    canvas = probe.evaluate("() => window.CANVAS || 720")
    probe.close()
    context = browser.new_context(
        viewport={"width": canvas, "height": canvas},
        device_scale_factor=2 * WIDTH / canvas,
        color_scheme=scheme,
        locale="en",
    )
    context.route(f"{BASE}/**", serve)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.goto(f"{BASE}/page/{name}.html")
    page.wait_for_function("window.__ready !== undefined && window.DURATION > 0", timeout=20000)
    page.evaluate("() => window.__ready")
    duration = page.evaluate("() => window.DURATION")
    count = int(round(duration * FPS)) + 1
    for i in range(count):
        page.evaluate("(t) => window.render(t)", i / FPS)
        page.screenshot(path=str(frames / f"f{i + 1:04d}.png"))
    browser.close()
    if errors:
        raise RuntimeError(f"{name} ({scheme}): the page reported {errors[:3]}")
    return count


def corner_colour(png):
    """The colour of a frame's own top-left pixel (the page background), as 0xRRGGBB for ffmpeg's fade filter."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(png), "-vf", "crop=1:1:0:0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return f"0x{raw[0]:02X}{raw[1]:02X}{raw[2]:02X}"


def join(frames, count, out_gif, width=WIDTH):
    """First frame faded in from the page colour, the action, the last frame held, then faded out to the page colour: two different frames are never drawn on top of each other."""
    scale = f"scale={width}:-2:flags=lanczos,setsar=1"  # -2: the height follows the frame (square for the drawn pages)
    colour = corner_colour(frames / "f0001.png")
    body = count / FPS + LAST_HOLD  # where the fade out starts
    graph = (
        f"[0:v]{scale},tpad=start_mode=clone:start_duration={FADE}:stop_mode=clone:stop_duration={LAST_HOLD + FADE},"
        f"fade=t=in:st=0:d={FADE}:color={colour},fade=t=out:st={body + FADE:.3f}:d={FADE}:color={colour},fps={FPS},split[a][b];"
        "[a]palettegen=max_colors=256:stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a:diff_mode=rectangle"
    )
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-framerate", str(FPS), "-i", str(frames / "f%04d.png"),
        "-filter_complex", graph, "-loop", "0", str(out_gif),
    ]  # fmt: skip
    subprocess.run(cmd, check=True)


def shoot_kit_page(playwright, name, scheme, frames):
    """One picture per step of a rendered kit page (docs/<name>.html), each held for the time its caption takes to read. Returns the frame count."""
    page_file = ROOT / "docs" / f"{name}.html"
    browser = playwright.chromium.launch()
    context = browser.new_context(
        viewport={"width": 1000, "height": 900}, device_scale_factor=2, color_scheme=scheme, locale="en"
    )
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    outside = []
    page.on("request", lambda r: outside.append(r.url) if not r.url.startswith(("file:", "data:")) else None)
    page.goto(page_file.as_uri())
    figure = page.locator("figure.ve-steps")
    steps = page.locator(".ve-cap li").count()
    for _ in range(steps):  # the page opens on its last step; go back to the first
        page.locator('button[data-go="-1"]').click()
    # the controls and the footer line are for a reader; the picture keeps the diagram and the caption, at one fixed height
    page.add_style_tag(
        content="figure.ve-steps { padding: 12px; } .ve-player > :not(.ve-cap), figcaption { display: none !important; } .ve-player { margin-top: 12px; } .ve-cap { min-height: 5.6em; }"
    )
    index = 0
    for step in range(steps):
        page.wait_for_timeout(1500)  # the drawing's own transitions finish before the picture
        words = len(page.locator(".ve-cap li").nth(step).inner_text().split())
        hold = 1.8 + 0.1 * words
        png = frames / f"step{step + 1:02d}.png"
        figure.screenshot(path=str(png))
        for _ in range(max(1, round(hold * FPS))):
            index += 1
            shutil.copyfile(png, frames / f"f{index:04d}.png")
        if step < steps - 1:
            page.keyboard.press("ArrowRight")
    browser.close()
    if errors or outside:
        raise RuntimeError(f"{name} ({scheme}): the page reported {errors[:3]} and asked outside for {outside[:3]}")
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", default="docs/images")
    parser.add_argument("--only", default=None, help="one or more explainer names, comma separated")
    parser.add_argument("--scheme", choices=["light", "dark"], default=None)
    parser.add_argument("--keep", default=None, help="a folder to keep the frames in (deleted otherwise)")
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright

    names = args.only.split(",") if args.only else NAMES + list(KIT_PAGES)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="readme-explainers-"))
    try:
        with sync_playwright() as p:
            for name in names:
                for scheme in [args.scheme] if args.scheme else ["light", "dark"]:
                    started = time.monotonic()
                    frames = work / f"{name}-{scheme}"
                    frames.mkdir()
                    kit = name in KIT_PAGES
                    count = shoot_kit_page(p, name, scheme, frames) if kit else shoot(p, name, scheme, frames)
                    gif = out / f"{KIT_PAGES.get(name, name)}{'' if scheme == 'light' else '-dark'}.gif"
                    join(frames, count, gif, KIT_WIDTH if kit else WIDTH)
                    size = gif.stat().st_size
                    print(
                        f"{gif}: {size / 1000:.0f} kB, {count / FPS + LAST_HOLD + 2 * FADE:.1f} s, {time.monotonic() - started:.0f} s",
                        flush=True,
                    )
                    if size > MAX_BYTES:
                        print("  over the 3 MB limit", file=sys.stderr)
                    if args.keep:
                        shutil.copytree(frames, Path(args.keep) / frames.name, dirs_exist_ok=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
