"""Slice 6a2: a square's face colour is the Oklab mix of its level, the same in the page and in the Python oracle.
Written by the tester; the builder never edits tests/.

Interfaces fixed here (all of them are listed again in the tester's report):
  src/intendora/colour.py (the oracle; reads design/tokens.json, types no colour value):
      mix(start_hex, end_hex, level) -> '#RRGGBB'      Oklab mix, level clamped to 0..1
      face(priority, level, scheme)  -> '#RRGGBB'      priority in iu / i / u / n; scheme 'light' or 'dark'; start colour
                                                       is ember-<priority> (-dark in dark), end colour is ember-end (-dark)
      wall_oklab(face_hex, scheme)   -> (L, a, b)      BEFORE gamut clipping: the face's Oklab with L lowered by exactly
                                                       relief.side-darkening-light / -dark (a and b unchanged); no other term
      wall(face_hex, scheme)         -> '#RRGGBB'      wall_oklab converted to sRGB with the gamut clipping, nothing added
      height(level)                  -> float          2 + 7 * level (px), level clamped to 0..1
      a bad priority or scheme raises ValueError
  src/intendora/web/static/js/colour.js (an ES module, no colour value typed in it; the page passes the token values in):
      export mix(startHex, endHex, level) -> '#RRGGBB'
      export wall(faceHex, amount)        -> '#RRGGBB'   amount is the token (0.17 or 0.10) passed by the caller
      export wallOklab(faceHex, amount)   -> [L, a, b]   the pre-clip value, as wall_oklab in colour.py
      export height(level)                -> number
  src/intendora/web/static/js/icons.js (an ES module):
      export VIEWBOX = '0 0 256 256'
      export ICONS = { name: '<path d="..."/>...' }  the inner markup of the Phosphor bold svg, nine names (see ICON_NAMES)
      a header comment carries the MIT licence text of @phosphor-icons/core 2.1.1
  scripts/fetch_icons.py (standard library only):
      python scripts/fetch_icons.py [--from-dir DIR] [--out FILE]
      --from-dir DIR  read <name>-bold.svg for each icon from DIR instead of downloading (no network)
      --out FILE      where to write (default src/intendora/web/static/js/icons.js)
      without --from-dir it downloads https://unpkg.com/@phosphor-icons/core@2.1.1/assets/bold/<name>-bold.svg
      exit 0 and a written file; exit 1 and NO file written when an icon is missing from DIR.
How the JS side runs: in Node (`node`) by importing the module from a data: URL; where Node is absent, in Playwright on a blank
page (INTENDORA_BROWSER=1); where neither exists the JS tests skip, loudly named.
"""

import ast
import base64
import json
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
TOKENS = json.loads((ROOT / "design" / "tokens.json").read_text())
COLORS = TOKENS["colors"]
RELIEF = TOKENS["relief"]
JS_DIR = ROOT / "src" / "intendora" / "web" / "static" / "js"
SAMPLE_LEVELS = [0, 0.25, 0.5, 0.75, 1]
PRIORITIES = ["iu", "i", "u", "n"]
ICON_NAMES = [
    "repeat",
    "arrow-fat-line-right",
    "list-numbers",
    "flag-pennant",
    "target",
    "moon",
    "plus",
    "hourglass-medium",
    "check",
]


# ------------------------------------------------ a reference Oklab written here, independent of the code under test
def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c):
    c = min(1.0, max(0.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def ref_to_lab(hexs):
    r, g, b = (_lin(int(hexs[i : i + 2], 16) / 255) for i in (1, 3, 5))
    lc = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (
        0.2104542553 * lc + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * lc - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * lc + 0.7827717662 * m - 0.8086757660 * s,
    )


def ref_from_lab(lab):
    L, a, b = lab  # noqa: N806
    lc = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    rgb = (
        4.0767416621 * lc - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * lc + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * lc - 0.7034186147 * m + 1.7076147010 * s,
    )
    return "#" + "".join(f"{round(_gam(c) * 255):02X}" for c in rgb)


def ref_mix(start, end, level):
    a, b = ref_to_lab(start), ref_to_lab(end)
    return ref_from_lab(tuple(x + (y - x) * level for x, y in zip(a, b, strict=True)))


def ref_wall(face_hex, amount):
    L, a, b = ref_to_lab(face_hex)  # noqa: N806
    return ref_from_lab((max(0.0, L - amount), a, b))


def close(h1, h2, tol=1):
    return all(abs(int(h1[i : i + 2], 16) - int(h2[i : i + 2], 16)) <= tol for i in (1, 3, 5))


def token(priority, scheme):
    suffix = "-dark" if scheme == "dark" else ""
    return COLORS[f"ember-{priority}{suffix}"].upper(), COLORS[f"ember-end{suffix}"].upper()


@pytest.fixture
def colour():
    import importlib

    return importlib.import_module("intendora.colour")


# ------------------------------------------------ 1. the Python oracle
def test_the_reference_in_this_file_is_sound():  # must-allow: the reference itself is right on known values
    assert ref_mix("#000000", "#FFFFFF", 0) == "#000000"
    assert ref_mix("#000000", "#FFFFFF", 1) == "#FFFFFF"
    assert ref_to_lab("#FFFFFF")[0] == pytest.approx(1.0, abs=1e-3)


def test_level_zero_is_the_start_colour_and_level_one_the_end_colour(colour):
    for scheme in ("light", "dark"):
        for p in PRIORITIES:
            start, end = token(p, scheme)
            assert colour.face(p, 0, scheme) == start
            assert colour.face(p, 1, scheme) == end


def test_the_five_sample_levels_equal_the_independent_oklab_mix(colour):
    start, end = token("iu", "light")
    got = [colour.face("iu", lv, "light") for lv in SAMPLE_LEVELS]
    for lv, hexs in zip(SAMPLE_LEVELS, got, strict=True):
        assert re.fullmatch(r"#[0-9A-F]{6}", hexs), hexs
        assert close(hexs, ref_mix(start, end, lv)), (lv, hexs, ref_mix(start, end, lv))
    assert len(set(got)) == 5, "the five levels must give five different colours"


def test_the_mix_is_in_oklab_not_in_srgb(colour):  # must-refuse: a straight sRGB blend must not pass
    start, end = token("iu", "light")
    srgb_mid = "#" + "".join(f"{(int(start[i : i + 2], 16) + int(end[i : i + 2], 16)) // 2:02X}" for i in (1, 3, 5))
    mid = colour.face("iu", 0.5, "light")
    assert not close(mid, srgb_mid, 3), "the midpoint is the sRGB average, not the Oklab mix"
    assert close(mid, ref_mix(start, end, 0.5))


def test_every_priority_and_scheme_matches_the_reference_at_every_sample(colour):
    for scheme in ("light", "dark"):
        for p in PRIORITIES:
            start, end = token(p, scheme)
            for lv in SAMPLE_LEVELS:
                assert close(colour.face(p, lv, scheme), ref_mix(start, end, lv)), (p, scheme, lv)


def test_a_level_outside_zero_to_one_is_clamped(colour):
    assert colour.face("i", -0.5, "light") == colour.face("i", 0, "light")
    assert colour.face("i", 1.7, "light") == colour.face("i", 1, "light")
    assert colour.height(-1) == 2 and colour.height(3) == 9


def test_the_wall_is_the_face_darkened_in_oklab_lightness(colour):
    for scheme, key in (("light", "side-darkening-light"), ("dark", "side-darkening-dark")):
        for lv in SAMPLE_LEVELS:
            face = colour.face("u", lv, scheme)
            got = colour.wall(face, scheme)
            assert close(got, ref_wall(face, RELIEF[key])), (scheme, lv, got)
            assert ref_to_lab(got)[0] < ref_to_lab(face)[0], "the wall must be darker than the face"


def _all_faces():
    for scheme, key in (("light", "side-darkening-light"), ("dark", "side-darkening-dark")):
        for p in PRIORITIES:
            for lv in SAMPLE_LEVELS:
                yield scheme, RELIEF[key], colour_face(p, lv, scheme)


def colour_face(p, lv, scheme):
    start, end = token(p, scheme)
    return ref_mix(start, end, lv)


def test_the_pre_clip_wall_is_the_face_lightness_minus_exactly_the_amount(colour):
    for scheme, amount, face in _all_faces():
        big_l, a, b = colour.wall_oklab(face, scheme)
        fl, fa, fb = ref_to_lab(face)
        assert big_l == pytest.approx(fl - amount, abs=1e-9), (scheme, face, big_l, fl - amount)
        assert a == pytest.approx(fa, abs=1e-9) and b == pytest.approx(fb, abs=1e-9), (scheme, face)


def test_light_mode_darkens_more_than_dark_mode(colour):  # must-refuse: one amount used for both schemes fails
    face = colour.face("i", 0.5, "light")
    light = colour.wall_oklab(face, "light")[0]
    dark = colour.wall_oklab(face, "dark")[0]
    assert ref_to_lab(face)[0] - light == pytest.approx(RELIEF["side-darkening-light"], abs=1e-9)
    assert ref_to_lab(face)[0] - dark == pytest.approx(RELIEF["side-darkening-dark"], abs=1e-9)
    assert light < dark


def test_the_wall_hex_is_the_clipped_conversion_of_exactly_l_minus_the_amount(colour):  # must-allow beside the next
    for scheme, amount, face in _all_faces():
        assert close(colour.wall(face, scheme), ref_wall(face, amount)), (scheme, face)


def _distance(h1, h2):
    return sum(abs(int(h1[i : i + 2], 16) - int(h2[i : i + 2], 16)) for i in (1, 3, 5))


def test_no_extra_darkening_term_is_hidden_in_the_wall(colour):  # must-refuse: a 0.002 fudge must not pass
    exact_total = extra_total = 0
    for scheme, amount, face in _all_faces():
        got = colour.wall(face, scheme)
        exact_total += _distance(got, ref_wall(face, amount))
        extra_total += _distance(got, ref_wall(face, amount + 0.002))
    assert exact_total < extra_total or exact_total == 0, (exact_total, extra_total)


def test_neither_colour_file_carries_an_extra_darkening_term():
    for path in (ROOT / "src" / "intendora" / "colour.py", JS_DIR / "colour.js"):
        text = path.read_text().lower()
        assert path.is_file()
        for word in ("extra_max", "shortfall", "0.002"):
            assert word not in text, f"{path.name} still has {word!r}: the wall is L minus the amount, nothing more"


def test_height_is_two_plus_seven_times_the_level(colour):
    assert [colour.height(lv) for lv in SAMPLE_LEVELS] == pytest.approx([2, 3.75, 5.5, 7.25, 9])


def test_a_bad_priority_or_scheme_is_refused_and_a_good_one_is_not(colour):
    assert colour.face("n", 0.5, "dark")  # must-allow
    with pytest.raises(ValueError):
        colour.face("x", 0.5, "light")
    with pytest.raises(ValueError):
        colour.face("iu", 0.5, "sepia")
    with pytest.raises(ValueError):
        colour.wall("#336699", "sepia")


def test_colour_py_types_no_colour_value_of_its_own():
    text = (ROOT / "src" / "intendora" / "colour.py").read_text().upper()
    typed = [v for k, v in COLORS.items() if k.startswith("ember") and v.upper() in text]
    assert typed == [], f"colour.py types token values instead of reading design/tokens.json: {typed}"


# ------------------------------------------------ 2. the page's colour.js equals colour.py
def run_js(source_path, expression):
    """Import the module from a data: URL and print JSON of `expression` (which may use `m`). Node first, else Playwright."""
    code = base64.b64encode(pathlib.Path(source_path).read_bytes()).decode()
    url = f"data:text/javascript;base64,{code}"
    if shutil.which("node"):
        script = f"const m = await import({json.dumps(url)}); console.log(JSON.stringify({expression}));"
        done = subprocess.run(
            ["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60, cwd=str(ROOT)
        )
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)
    import os

    if os.environ.get("INTENDORA_BROWSER") != "1":
        pytest.skip("neither node nor INTENDORA_BROWSER=1: the JS side cannot run here")
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto("about:blank")
        out = page.evaluate(f"async () => {{ const m = await import({json.dumps(url)}); return {expression}; }}")
        browser.close()
        return out


def test_colour_js_exists_and_exports_the_three_functions():
    path = JS_DIR / "colour.js"
    assert path.is_file(), "src/intendora/web/static/js/colour.js is missing"
    assert set(run_js(path, "Object.keys(m)")) >= {"mix", "wall", "wallOklab", "height"}


def test_the_page_colour_equals_colour_py_for_the_five_sample_levels(colour):
    path = JS_DIR / "colour.js"
    assert path.is_file(), "src/intendora/web/static/js/colour.js is missing"
    for scheme in ("light", "dark"):
        for p in PRIORITIES:
            start, end = token(p, scheme)
            got = run_js(
                path, f"{json.dumps(SAMPLE_LEVELS)}.map(l => m.mix({json.dumps(start)}, {json.dumps(end)}, l))"
            )
            assert got == [colour.face(p, lv, scheme) for lv in SAMPLE_LEVELS], (p, scheme)


def test_the_page_wall_and_height_equal_colour_py(colour):
    path = JS_DIR / "colour.js"
    assert path.is_file(), "src/intendora/web/static/js/colour.js is missing"
    for scheme, key in (("light", "side-darkening-light"), ("dark", "side-darkening-dark")):
        faces = [colour.face("iu", lv, scheme) for lv in SAMPLE_LEVELS]
        got = run_js(path, f"{json.dumps(faces)}.map(f => m.wall(f, {RELIEF[key]}))")
        assert got == [colour.wall(f, scheme) for f in faces], scheme
    assert run_js(path, f"{json.dumps(SAMPLE_LEVELS)}.map(l => m.height(l))") == pytest.approx(
        [colour.height(lv) for lv in SAMPLE_LEVELS]
    )


def test_the_page_pre_clip_wall_equals_colour_py_and_is_l_minus_the_amount(colour):
    path = JS_DIR / "colour.js"
    assert path.is_file(), "src/intendora/web/static/js/colour.js is missing"
    for scheme, amount, face in _all_faces():
        got = run_js(path, f"m.wallOklab({json.dumps(face)}, {amount})")
        want = colour.wall_oklab(face, scheme)
        assert got == pytest.approx(list(want), abs=1e-9), (scheme, face)
        assert got[0] == pytest.approx(ref_to_lab(face)[0] - amount, abs=1e-9), (scheme, face)


def test_the_page_clamps_the_level_like_the_oracle(colour):  # noqa: ARG001
    path = JS_DIR / "colour.js"
    assert path.is_file(), "src/intendora/web/static/js/colour.js is missing"
    start, end = token("i", "light")
    got = run_js(
        path,
        f"[m.mix({json.dumps(start)}, {json.dumps(end)}, -0.5), m.mix({json.dumps(start)}, {json.dumps(end)}, 1.7)]",
    )
    assert got == [start, end]


def test_colour_js_types_no_token_colour_value_of_its_own():  # AD-11 and AD-12: the page is given the values
    path = JS_DIR / "colour.js"
    assert path.is_file(), "src/intendora/web/static/js/colour.js is missing"
    text = path.read_text().upper()
    typed = [v for k, v in COLORS.items() if k.startswith("ember") and v.upper() in text]
    assert typed == [], f"colour.js types token values: {typed}"


# ------------------------------------------------ 3. icons.js and fetch_icons.py
def icons_text():
    path = JS_DIR / "icons.js"
    assert path.is_file(), "src/intendora/web/static/js/icons.js is missing"
    return path.read_text()


def test_icons_js_carries_the_nine_icons_as_inline_svg_markup():
    icons_text()
    got = run_js(JS_DIR / "icons.js", "{viewbox: m.VIEWBOX, icons: m.ICONS}")
    assert got["viewbox"] == "0 0 256 256"
    assert set(ICON_NAMES) <= set(got["icons"])  # node 6e adds the per-goal icons beside the nine
    for name, markup in got["icons"].items():
        assert re.search(r'<path d="[^"]+"', markup), name
        assert "<svg" not in markup, f"{name}: the svg wrapper belongs to the caller"


def test_icons_js_carries_the_phosphor_mit_licence_text():
    text = icons_text()
    for needle in (
        "@phosphor-icons/core",
        "2.1.1",
        "MIT",
        "Permission is hereby granted, free of charge",
        "Phosphor Icons",
    ):
        assert needle in text, f"icons.js lacks {needle!r}"
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in text


def write_svgs(folder, icons, skip=()):
    for name, inner in icons.items():
        if name in skip:
            continue
        (folder / f"{name}-bold.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" fill="currentColor">{inner}</svg>'
        )


def run_fetch(*args):
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "fetch_icons.py"), *args],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=str(ROOT),
    )


def test_fetch_icons_regenerates_icons_js_byte_identical_from_a_local_folder(tmp_path):
    committed = JS_DIR / "icons.js"
    icons = run_js(committed, "m.ICONS")
    svgs = tmp_path / "svg"
    svgs.mkdir()
    write_svgs(svgs, icons)
    out = tmp_path / "icons.js"
    done = run_fetch("--from-dir", str(svgs), "--out", str(out))
    assert done.returncode == 0, done.stderr
    assert out.read_bytes() == committed.read_bytes()
    again = tmp_path / "again.js"
    assert run_fetch("--from-dir", str(svgs), "--out", str(again)).returncode == 0
    assert again.read_bytes() == out.read_bytes(), "two runs differ"


def test_fetch_icons_refuses_a_folder_missing_an_icon_and_writes_nothing(tmp_path):
    icons = run_js(JS_DIR / "icons.js", "m.ICONS")
    svgs = tmp_path / "svg"
    svgs.mkdir()
    write_svgs(svgs, icons, skip=("moon",))
    out = tmp_path / "icons.js"
    done = run_fetch("--from-dir", str(svgs), "--out", str(out))
    assert done.returncode == 1
    assert "moon" in done.stdout + done.stderr
    assert not out.exists()


def test_fetch_icons_needs_only_the_standard_library():
    path = ROOT / "scripts" / "fetch_icons.py"
    assert path.is_file(), "scripts/fetch_icons.py is missing"
    tree = ast.parse(path.read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imported.add(node.module.split(".")[0])
    assert imported, "the script imports nothing, so nothing was checked"
    assert not (imported - set(sys.stdlib_module_names)), imported - set(sys.stdlib_module_names)
    assert "--from-dir" in path.read_text() and "--out" in path.read_text()
