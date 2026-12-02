"""Step 6d: the look follows the tokens and one colour model; the cleanups the review of step 6 asked for.
The static checks run everywhere; the ones that open a page need the browser test machine (INTENDORA_BROWSER=1).

Run:  uv run pytest -q tests/browser/test_look_cleanups.py
      INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_look_cleanups.py

Source: Story 5.1 and 5.2, DESIGN.md 1.1.0, AD-11 (colour is computed only in `js/colour.js`, oracle `intendora/colour.py`),
and the review of step 6, findings 11 to 15 and 10. Choices of the tester (the brief left them open), each derived from those:
  * The palette is a top-level key `palette` of `design/tokens.json` ("ember" by default, "sunrise" or "weight"; anything else
    is refused: exit 1 and no file). `scripts/gen_tokens.py` then writes `--start-iu`, `--start-i`, `--start-u`, `--start-n` and
    `--start-end` (light in `:root`, dark in the dark blocks) with the chosen palette's values; the page paints from those five
    names and from no palette name.
  * The page's contrast and mixing maths lives only in `js/colour.js`, which exports `contrast(a, b)` beside `mix`.
  * Colour tokens whose names hold `empty` (and `resting`) are the contour colours of the empty and resting squares, each with a
    `-dark` twin; `scripts/check_colours.py` fails when one is below 3:1 against any of the three board washes; `app.css` uses them.
  * `gen_tokens.py` also writes the `components` group (`--components-<name>-<property>`); app.css takes the goal contour from it.
  * The date is written in English (en-GB wording, "Monday 7 December") whatever the browser's language: no locale setting exists
    in the store, and "every interface word is English" (Story 5.1).
  * At 1280 px an element `data-region="panel"` is laid out to the right of the board, 320 px wide or more, empty until a
    square is chosen; filling it never moves the board. At 390 px it takes no room beside the board.
"""

import json
import os
import pathlib
import re
import subprocess
import sys

import pytest
from support_polling import poll_until

from conftest import ROOT, mod

ALL = pathlib.Path(ROOT)
STATIC = ALL / "src" / "intendora" / "web" / "static"
TOKENS = ALL / "design" / "tokens.json"
BROWSER = pytest.mark.skipif(
    os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test: browser test machine only (INTENDORA_BROWSER=1)"
)
PAGE_CODE = [
    STATIC / "js" / "square.js",
    STATIC / "js" / "grid.js",
    STATIC / "js" / "main.js",
    STATIC / "css" / "app.css",
]


def generate(tmp_path, palette="__none__"):
    tokens = json.loads(TOKENS.read_text())
    if palette != "__none__":
        tokens["palette"] = palette
    tmp_path.mkdir(parents=True, exist_ok=True)
    src, out = tmp_path / "tokens.json", tmp_path / "out" / "tokens.css"
    src.write_text(json.dumps(tokens))
    run = subprocess.run(
        [sys.executable, str(ALL / "scripts" / "gen_tokens.py"), "--tokens", str(src), "--out", str(out)],
        capture_output=True,
        text=True,
    )
    return run, out


def props_of(text):
    return {n: v.strip() for n, v in re.findall(r"(--[\w-]+)\s*:\s*([^;{}]+);", text)}


def sections(css):
    """(light, dark by media query, dark by attribute): the three blocks gen_tokens writes."""
    head, rest = css.split("@media", 1)
    media, attr = rest.split(':root[data-theme="dark"]', 1)
    return props_of(head), props_of(media), props_of(attr)


def resolved(props, light, name):
    value = props[name]
    m = re.fullmatch(r"var\((--[\w-]+)\)", value)
    return resolved({**light, **props}, light, m.group(1)) if m else value.upper()


# ---------------------------------------------------------------- the palette comes from the tokens
@pytest.mark.parametrize("palette", ["ember", "sunrise", "weight"])
def test_the_chosen_palette_becomes_the_five_start_names_in_light_and_dark(tmp_path, palette):
    run, out = generate(tmp_path, palette)
    assert run.returncode == 0, run.stderr
    light, media, attr = sections(out.read_text())
    colours = json.loads(TOKENS.read_text())["colors"]
    for key in ("iu", "i", "u", "n", "end"):
        assert f"--start-{key}" in light, f"--start-{key} is not written"
        assert resolved(light, light, f"--start-{key}") == colours[f"{palette}-{key}"].upper(), (palette, key)
    for props in (media, attr):
        assert "--start-iu" in props, "a dark block lacks the start names"
        for key in ("iu", "i", "u", "n", "end"):
            assert resolved(props, light, f"--start-{key}") == colours[f"{palette}-{key}-dark"].upper(), (palette, key)


def test_no_palette_key_means_ember_and_a_palette_changes_the_file(tmp_path):
    plain, out = generate(tmp_path / "a")
    assert plain.returncode == 0, plain.stderr
    ember = sections(out.read_text())[0]
    assert resolved(ember, ember, "--start-iu") == json.loads(TOKENS.read_text())["colors"]["ember-iu"].upper()
    run, out_sea = generate(tmp_path / "b", "sunrise")
    assert run.returncode == 0
    assert out_sea.read_text() != out.read_text(), "choosing another palette changes what the page paints"


def test_an_unknown_palette_is_refused_and_writes_nothing(tmp_path):
    run, out = generate(tmp_path, "no-such-palette")
    assert run.returncode == 1, (run.returncode, run.stderr)
    assert "palette" in run.stderr.lower() and not out.exists()


def test_the_shipped_stylesheet_carries_the_start_names():
    light, media, attr = sections((STATIC / "css" / "tokens.css").read_text())
    for props in (light, media, attr):
        assert all(f"--start-{k}" in props for k in ("iu", "i", "u", "n", "end"))


@BROWSER
def test_the_painted_faces_follow_the_start_names_with_no_code_change(tmp_path):
    from support_look import COMBOS, look_grid, open_page, projection, record_look_day, serve

    sync_api = pytest.importorskip("playwright.sync_api")
    colour = mod("colour")
    custom = {"iu": "#112233", "i": "#334455", "u": "#556677", "n": "#778899", "end": "#AABB00"}
    probe = {"iu": "h-count", "i": "h-cook-supper", "u": "s-clean-out", "n": "h-plain"}
    with serve(tmp_path, look_grid(), record=record_look_day) as url, sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        for viewport, scheme in COMBOS:
            context, page = open_page(browser, url, viewport, scheme)
            try:
                nodes = {n["node_id"]: n for n in projection(page)["nodes"]}

                def face(node_id, page=page):
                    return tuple(
                        int(float(x))
                        for x in re.findall(
                            r"[\d.]+",
                            page.eval_on_selector(
                                f'[role=gridcell][data-node="{node_id}"]', "e => getComputedStyle(e).backgroundColor"
                            ),
                        )[:3]
                    )

                before = {k: face(n) for k, n in probe.items()}
                for key, value in custom.items():
                    page.evaluate(f"() => document.documentElement.style.setProperty('--start-{key}', '{value}')")
                page.emulate_media(
                    color_scheme="dark" if scheme == "light" else "light"
                )  # the page repaints on a change
                wanted = {}
                for key, node_id in probe.items():
                    want = colour.mix(custom[key], custom["end"], nodes[node_id]["level"])
                    wanted[key] = tuple(int(want[i : i + 2], 16) for i in (1, 3, 5))
                poll_until(  # the repaint (and its transition) is over when every face wears its colour
                    lambda wanted=wanted: all(
                        max(abs(a - b) for a, b in zip(face(n), wanted[k], strict=True)) <= 2 for k, n in probe.items()
                    ),
                    5,
                )
                for key, node_id in probe.items():
                    want = wanted[key]
                    got = face(node_id)
                    assert max(abs(a - b) for a, b in zip(got, want, strict=True)) <= 2, (
                        viewport,
                        scheme,
                        key,
                        got,
                        want,
                    )
                    assert got != before[key], (key, "the face did not move when the palette did")
                done = face("h-target")
                end = tuple(int(custom["end"][i : i + 2], 16) for i in (1, 3, 5))
                assert max(abs(a - b) for a, b in zip(done, end, strict=True)) <= 2, (
                    "a finished square wears the end colour",
                    done,
                )
            finally:
                context.close()
        browser.close()


# ---------------------------------------------------------------- one colour model
FORMULAS = [
    r"color-mix",
    r"oklab",
    r"0\.2126",
    r"0\.7152",
    r"0\.0722",
    r"0\.04045",
    r"12\.92",
    r"\*\*\s*2\.4",
    r"\bfunction\s+(lin|luminance|contrast|mix|oklab)\w*\s*\(",
    r"\b(const|let)\s+(lin|luminance|contrast|mix)\s*=",
]


@pytest.mark.parametrize("path", PAGE_CODE, ids=lambda p: p.name)
def test_no_contrast_or_mixing_maths_is_left_in_the_page_code(path):
    text = path.read_text()
    hits = [f for f in FORMULAS if re.search(f, text, re.IGNORECASE)]
    assert not hits, f"{path.name} holds colour maths ({hits}); it belongs in js/colour.js"


def test_colour_js_is_the_one_place_and_exports_contrast_and_mix():
    text = (STATIC / "js" / "colour.js").read_text()
    assert re.search(r"export\s+(function|const)\s+contrast\b", text), "colour.js must export contrast"
    assert re.search(r"export\s+(function|const)\s+mix\b", text)
    assert re.search(r"oklab", text, re.IGNORECASE), "must-allow: the model itself stays in colour.js"


@BROWSER
def test_colour_js_contrast_and_mix_agree_with_the_python_oracle(tmp_path):
    from support_look import look_grid, serve

    sync_api = pytest.importorskip("playwright.sync_api")
    colour = mod("colour")
    pairs = [
        ("#FFFFFF", "#000000"),
        ("#7A1E64", "#FFFFFF"),
        ("#F1453F", "#29313A"),
        ("#3FC168", "#E3E6DF"),
        ("#112233", "#112233"),
    ]
    with serve(tmp_path, look_grid()) as url, sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(url + "/app")
        for a, b in pairs:
            got = page.evaluate(
                "async ([a, b]) => { const m = await import('/static/js/colour.js'); return m.contrast(a, b); }", [a, b]
            )
            assert abs(got - colour.contrast(a, b)) < 0.01, (a, b, got, colour.contrast(a, b))
        got = page.evaluate(
            "async () => { const m = await import('/static/js/colour.js'); return m.mix('#F1453F', '#3FC168', 0.4); }"
        )
        assert got.upper() == colour.mix("#F1453F", "#3FC168", 0.4).upper()
        browser.close()


# ---------------------------------------------------------------- the contour colours are tokens and are checked
def contour_tokens(word):
    colours = json.loads(TOKENS.read_text())["colors"]
    light = sorted(k for k in colours if word in k and not k.endswith("-dark"))
    return colours, light


def run_check(tmp_path, colours):
    tokens = json.loads(TOKENS.read_text())
    tokens["colors"] = colours
    src = tmp_path / "t.json"
    src.write_text(json.dumps(tokens))
    return subprocess.run(
        [sys.executable, str(ALL / "scripts" / "check_colours.py"), "--tokens", str(src)],
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("word", ["empty", "resting"])
def test_each_contour_colour_is_a_token_with_a_dark_twin_that_clears_3_to_1(word):
    colours, light = contour_tokens(word)
    assert light, f"design/tokens.json has no colour token for the {word} square's contour"
    contrast = mod("colour").contrast
    for name in light:
        assert f"{name}-dark" in colours, f"{name} has no dark twin"
        for wash in ("start", "mid", "end"):
            assert contrast(colours[name], colours[f"board-wash-{wash}"]) >= 3.0, (name, wash)
            assert contrast(colours[f"{name}-dark"], colours[f"board-wash-{wash}-dark"]) >= 3.0, (name, wash, "dark")


@pytest.mark.parametrize("word", ["empty", "resting"])
def test_check_colours_fails_when_the_contour_is_too_faint_and_passes_when_it_is_strong(tmp_path, word):
    colours, light = contour_tokens(word)
    assert light, f"no {word} contour token to check"
    assert run_check(tmp_path, colours).returncode == 0, "must-allow: the shipped tokens pass"
    strong = {**colours, **{n: "#000000" for n in light}, **{f"{n}-dark": "#FFFFFF" for n in light}}
    assert run_check(tmp_path, strong).returncode == 0, "must-allow: a strong contour passes"
    faint_light = {**colours, **{n: colours["board-wash-mid"] for n in light}}
    run = run_check(tmp_path, faint_light)
    assert run.returncode == 1, "a light contour equal to the board must fail"
    assert word in (run.stdout + run.stderr).lower() and "light" in (run.stdout + run.stderr).lower()
    faint_dark = {**colours, **{f"{n}-dark": colours["board-wash-mid-dark"] for n in light}}
    run = run_check(tmp_path, faint_dark)
    assert run.returncode == 1, "a dark contour equal to the board must fail"
    assert word in (run.stdout + run.stderr).lower() and "dark" in (run.stdout + run.stderr).lower()


def test_app_css_draws_the_empty_and_resting_contours_from_those_tokens_only():
    css = (STATIC / "css" / "app.css").read_text()
    colours, empty = contour_tokens("empty")
    _, resting = contour_tokens("resting")
    for name in empty + resting:
        assert f"var(--{name})" in css, f"app.css does not use --{name}"
    assert "--pit-line" not in css and "rgba(0, 0, 0, 0.06)" not in css, "the hand-typed hairline is gone"


# ---------------------------------------------------------------- token values, not typed ones
def test_the_components_group_is_written_and_the_goal_contour_is_two_pixels():
    sheet = sections((STATIC / "css" / "tokens.css").read_text())[0]
    assert sheet.get("--components-square-goal-border-width") == "2px", "gen_tokens must write the components group"
    assert sheet.get("--components-square-resting-border-width") == "2px"
    assert sheet.get("--motion-goal-press") == "90ms"


def test_app_css_types_no_border_width_no_duration_and_takes_the_goal_contour_from_its_token():
    css = re.sub(r"/\*.*?\*/", "", (STATIC / "css" / "app.css").read_text(), flags=re.S)
    typed_borders = re.findall(
        r"(?<![\w-])border(?:-(?:top|right|bottom|left))?(?:-width)?\s*:[^;{}]*?\d(?:\.\d+)?px", css
    )
    assert not typed_borders, f"border widths are typed: {typed_borders}"
    durations = re.findall(r"(?<![\w.-])\d+(?:\.\d+)?ms\b", css)
    assert not durations, f"durations are typed: {durations}; use the motion tokens"
    assert "var(--components-square-goal-border-width)" in css


@BROWSER
@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_the_goal_contour_is_two_pixels_and_the_centre_is_not_weaker(tmp_path, viewport):
    from support_look import look_grid, open_page, serve

    sync_api = pytest.importorskip("playwright.sync_api")
    with serve(tmp_path, look_grid()) as url, sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context, page = open_page(browser, url, viewport, "light")
        width = "(sel) => parseFloat(getComputedStyle(document.querySelector(sel), '::after').borderTopWidth)"
        related = page.evaluate(width, '[role=gridcell][data-node="g-meals"]')
        centre = page.evaluate(width, '[role=gridcell][data-node="g-kitchen"]')
        assert related == 2, related
        assert centre >= related, (centre, related)
        context.close()
        browser.close()


# ---------------------------------------------------------------- the date is English whatever the browser says
@BROWSER
@pytest.mark.parametrize("locale", ["fr-FR", "de-DE", "en-US", "en-GB", "ja-JP"])
def test_the_date_reads_in_english_whatever_the_browsers_language(tmp_path, locale):
    from support_look import look_grid, open_page, serve

    sync_api = pytest.importorskip("playwright.sync_api")
    with serve(tmp_path, look_grid()) as url, sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context, page = open_page(browser, url, "phone", "light", locale=locale)
        assert page.locator("#day-label").inner_text().strip() == "Monday 7 December", locale
        context.close()
        browser.close()


# ---------------------------------------------------------------- the panel column at 1280 px
PLACE = """() => {
  const grid = document.querySelector('[role=grid]').getBoundingClientRect();
  const region = document.querySelector('[data-region="panel"]');
  const r = region ? region.getBoundingClientRect() : null;
  return {grid: [grid.left, grid.top, grid.width, grid.height],
          region: r && {left: r.left, top: r.top, width: r.width, height: r.height, display: getComputedStyle(region).display},
          scrollW: document.documentElement.scrollWidth, innerW: innerWidth};
}"""


@BROWSER
def test_at_1280_the_panel_column_is_reserved_and_filling_it_never_moves_the_board(tmp_path):
    from support_look import look_grid, open_page, serve

    sync_api = pytest.importorskip("playwright.sync_api")
    with serve(tmp_path, look_grid()) as url, sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context, page = open_page(browser, url, "desktop", "light")
        before = page.evaluate(PLACE)
        region = before["region"]
        assert region, "no element data-region=panel"
        assert region["display"] != "none" and region["width"] >= 320, region
        gl, _, gw, _ = before["grid"]
        assert region["left"] >= gl + gw - 1, "the column sits to the right of the board"
        assert region["left"] + region["width"] <= 1280 + 1, "and inside the window"
        page.evaluate(
            "() => { const r = document.querySelector('[data-region=\"panel\"]'); const d = document.createElement('div');"
            " d.style.cssText = 'height:1600px;width:2400px'; r.append(d); }"
        )
        after = page.evaluate(PLACE)
        assert after["grid"] == before["grid"], ("the board moved when the panel filled", before["grid"], after["grid"])
        assert after["region"]["width"] == region["width"] and after["region"]["left"] == region["left"]
        context.close()
        browser.close()


@BROWSER
def test_at_390_the_panel_takes_no_room_beside_the_board_and_nothing_scrolls_sideways(tmp_path):
    from support_look import look_grid, open_page, serve

    sync_api = pytest.importorskip("playwright.sync_api")
    with serve(tmp_path, look_grid()) as url, sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        context, page = open_page(browser, url, "phone", "light")
        seen = page.evaluate(PLACE)
        assert seen["scrollW"] <= seen["innerW"], "no horizontal scroll"
        gl, _, gw, _ = seen["grid"]
        assert gw >= 340, "the board uses the phone's width"
        region = seen["region"]
        assert (
            region is None
            or region["display"] == "none"
            or region["left"] < gl + gw - 1
            or region["width"] == 0
            or region["top"] >= seen["grid"][1] + seen["grid"][3] - 1
        ), region
        context.close()
        browser.close()
