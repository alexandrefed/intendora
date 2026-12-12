"""The README's three explainer animations, drawn with the app's own look.

Run (one command):  uv run --group browser python scripts/build_readme_explainers.py --out docs/images

Each explainer is a small HTML page under scripts/readme_explainers/ that imports the app's own stylesheet and square code from src/intendora/web/static: a square in it is
the app's square (paintSquare, the relief, the kinds' icons, the ramp from Ember to Meadow, the pillars' night-to-sea colours, the board wash, the system font). A page
exposes window.DURATION and window.render(t) and draws one instant at a time, so every frame is exact. This script serves the two folders to a browser, asks for each
frame, and ffmpeg joins them: the first frame is held 1.0 s (it is the page's own first 1.0 s), the last frame 1.8 s, then faded out to the page colour and the first frame faded in from it (0.3 s each), so
the loop point is calm and no two frames are ever drawn on top of each other. Change the app's look, run the command again, and the pictures follow.
"""

import argparse
import json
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
NAMES = ["explain-main-goal-and-pillars", "explain-inside-a-pillar", "explain-one-day", "how-it-uses-relate"]
OUT_NAME = {
    "how-it-uses-relate": "explain-how-it-uses-relate"
}  # the file name of a page whose own name differs from its GIF
FPS = 12
WIDTH = 720
LAST_HOLD = 1.8
FADE = 0.3
MAX_BYTES = 3_000_000


def relate_data():
    """The words and numbers of the Relate explainer, read from a scratch copy of the committed store demo/store-doug (never opened in place)."""
    import json as _json

    from intendora.store import open_store

    work = Path(tempfile.mkdtemp(prefix="readme-relate-store-"))
    try:
        shutil.copytree(ROOT / "demo" / "store-doug", work / "store")
        store = open_store(str(work / "store"))
        try:
            ask = lambda c: store.query(c, {})  # noqa: E731
            nodes = {r["id"]: r["t"] for r in ask("MATCH (n:Node) RETURN n.id AS id, n.title AS t")}
            reasons = {
                f"{r['a']}>{r['b']}": r["r"]
                for r in ask("MATCH (a)-[r:SUPPORTS]->(b) RETURN a.id AS a, b.id AS b, r.reason AS r")
            }
            events = [
                {"kind": r["k"], "actor": r["actor"], "at": r["at"].isoformat()}
                for r in ask(
                    "MATCH (e:Event) WHERE e.kind = 'done' AND e.node_id = 'laptop-shut-at-7' "
                    "RETURN e.kind AS k, e.actor AS actor, e.at AS at ORDER BY e.at LIMIT 3"
                )
            ]
        finally:
            store.close()
        # the setup's counts are the script's own, by the formula tests/unit/test_readme_numbers_are_the_stores.py uses for the README (the store also holds the
        # always-open listening question L.0, which belongs to no part)
        doc = _json.loads((ROOT / "src" / "intendora" / "content" / "sessions.json").read_text())
        questions = sum(
            len(p["questions"]) + sum(len(b["questions"]) for b in (p.get("branches") or [])) for p in doc["sessions"]
        )
        counts = {"parts": len(doc["sessions"]), "questions": questions, "moments": len(doc["moments"])}
        return {"nodes": nodes, "reasons": reasons, "events": events, "counts": counts, "rules": len(doc["rules"])}
    finally:
        shutil.rmtree(work, ignore_errors=True)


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
    init = f"window.RELATE = {json.dumps(relate_data())};"
    probe = browser.new_page()
    probe.add_init_script(init)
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
    context.add_init_script(init)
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
    snaps = []
    for end in page.evaluate(
        "() => window.STEP_ENDS || []"
    ):  # a stepped page: the stage as it stands at the end of each step, for the reader's page
        page.evaluate("(t) => window.render(t)", end)
        snaps.append(page.evaluate("() => document.getElementById('stage').innerHTML"))
    if snaps:
        snaps.append(
            page.evaluate("() => document.documentElement.style.cssText")
        )  # the colours the app derives for its keys and panels (set on the page root); the last item
    browser.close()
    if errors:
        raise RuntimeError(f"{name} ({scheme}): the page reported {errors[:3]}")
    return count, snaps


def corner_colour(png):
    """The colour of a frame's own top-left pixel (the page background), as 0xRRGGBB for ffmpeg's fade filter."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(png), "-vf", "crop=1:1:0:0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return f"0x{raw[0]:02X}{raw[1]:02X}{raw[2]:02X}"


def join(frames, count, out_gif):
    """First frame faded in from the page colour, the action, the last frame held, then faded out to the page colour: two different frames are never drawn on top of each other."""
    scale = f"scale={WIDTH}:{WIDTH}:flags=lanczos,setsar=1"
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


def write_reader_page(name, by_scheme):
    """docs/<name>.html: the steps of a stepped explainer as one self-contained page the reader moves through with Previous and Next (or the arrow keys).

    The stage of each step is the page's own DOM at the end of that step, drawn once for light and once for dark (a square's colours are set when it is painted), and the app's stylesheets are
    inlined: nothing is fetched from outside.
    """
    css = (
        "\n".join((STATIC / "css" / f).read_text() for f in ("tokens.css", "app.css"))
        + "\n"
        + (PAGES_DIR / "explainers.css").read_text()
    )
    html = (PAGES_DIR / f"{name}.html").read_text()
    own = html[html.index("<style>") + 7 : html.index("</style>")]
    title = html[html.index("<title>") + 7 : html.index("</title>")]
    steps = len(by_scheme["light"]) - 1
    stages = "".join(
        f'<div class="stage-copy {scheme}" data-step="{i}" hidden>{snaps[i]}</div>'
        for scheme, snaps in by_scheme.items()
        for i in range(steps)
    )
    roots = f":root {{ {by_scheme['light'][-1]} }} @media (prefers-color-scheme: dark) {{ :root {{ {by_scheme['dark'][-1]} }} }}"
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>{css}
{roots}
{own}
body {{ display: flex; flex-direction: column; align-items: center; gap: 18px; padding: 18px 12px 28px; min-height: 100vh; box-sizing: border-box; }}
.stage-copy {{ flex: none; border-radius: 22px; }}
.stage-copy.dark {{ display: none !important; }}
@media (prefers-color-scheme: dark) {{ .stage-copy.light {{ display: none !important; }} .stage-copy.dark {{ display: block !important; }} }}
.stage-copy[hidden] {{ display: none !important; }}
.stage-copy .pos {{ display: none; }}
.nav {{ display: flex; align-items: center; gap: 4px; width: min(720px, 100%); box-sizing: border-box; padding: 0 12px; font-size: 17px; }}
.nav button {{ min-height: 44px; padding: 0 14px; border: 0; border-radius: 8px; font: inherit; font-weight: 600; color: var(--text-primary); background: transparent; cursor: pointer; touch-action: manipulation; }}
.nav button:hover:not(:disabled) {{ background: var(--key-low); }}
.nav button:disabled {{ color: var(--text-secondary); opacity: 0.45; cursor: default; }}
.nav output {{ min-width: 4.5em; text-align: center; color: var(--text-secondary); font-variant-numeric: tabular-nums; }}
.nav .play {{ margin-left: auto; }}
</style></head><body>
{stages}
<div class="nav" role="group" aria-label="Steps"><button type="button" class="prev">Previous</button><output aria-live="polite"></output><button type="button" class="next">Next</button><button type="button" class="play">Play</button></div>
<script>
(function () {{
  var steps = {steps}, at = 0, prev = document.querySelector(".prev"), next = document.querySelector(".next"), out = document.querySelector("output"), play = document.querySelector(".play"), timer = null;
  function show(n) {{
    at = Math.max(0, Math.min(steps - 1, n));
    document.querySelectorAll(".stage-copy").forEach(function (el) {{ el.hidden = Number(el.dataset.step) !== at; }});
    prev.disabled = at === 0; next.disabled = at === steps - 1;
    out.textContent = (at + 1) + " / " + steps;
  }}
  function stop() {{ if (timer) {{ clearInterval(timer); timer = null; }} play.textContent = "Play"; }}
  prev.addEventListener("click", function () {{ stop(); show(at - 1); }});
  next.addEventListener("click", function () {{ stop(); show(at + 1); }});
  play.addEventListener("click", function () {{
    if (timer) {{ stop(); return; }}
    show(0); play.textContent = "Stop";
    timer = setInterval(function () {{ if (at >= steps - 1) stop(); else show(at + 1); }}, 3500);
  }});
  document.addEventListener("keydown", function (e) {{
    if (e.key === "ArrowRight" || e.key === "ArrowDown") show(at + 1);
    if (e.key === "ArrowLeft" || e.key === "ArrowUp") show(at - 1);
  }});
  function fit() {{ var z = Math.min(1, (document.documentElement.clientWidth - 24) / 720); document.querySelectorAll(".stage-copy").forEach(function (el) {{ el.style.zoom = z; }}); }}
  window.addEventListener("resize", fit); fit();
  show(steps - 1);
}})();
</script></body></html>
"""
    target = ROOT / "docs" / f"{name}.html"
    target.write_text(page)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", default="docs/images")
    parser.add_argument("--only", default=None, help="one or more explainer names, comma separated")
    parser.add_argument("--scheme", choices=["light", "dark"], default=None)
    parser.add_argument("--keep", default=None, help="a folder to keep the frames in (deleted otherwise)")
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright

    names = args.only.split(",") if args.only else NAMES
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="readme-explainers-"))
    snapshots = {}
    try:
        with sync_playwright() as p:
            for name in names:
                for scheme in [args.scheme] if args.scheme else ["light", "dark"]:
                    started = time.monotonic()
                    frames = work / f"{name}-{scheme}"
                    frames.mkdir()
                    count, snaps = shoot(p, name, scheme, frames)
                    if snaps:
                        snapshots.setdefault(name, {})[scheme] = snaps
                    gif = out / f"{OUT_NAME.get(name, name)}{'' if scheme == 'light' else '-dark'}.gif"
                    join(frames, count, gif)
                    size = gif.stat().st_size
                    print(
                        f"{gif}: {size / 1000:.0f} kB, {count / FPS + LAST_HOLD + 2 * FADE:.1f} s, {time.monotonic() - started:.0f} s",
                        flush=True,
                    )
                    if size > MAX_BYTES:
                        print("  over the 3 MB limit", file=sys.stderr)
                    if args.keep:
                        shutil.copytree(frames, Path(args.keep) / frames.name, dirs_exist_ok=True)
        for name, by_scheme in snapshots.items():
            if len(by_scheme) == 2:
                page = write_reader_page(name, by_scheme)
                print(f"{page}: {page.stat().st_size / 1000:.0f} kB", flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
