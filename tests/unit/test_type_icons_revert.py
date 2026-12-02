"""The Quest's type icon is the Phosphor `list-numbers` and the Habit's is `repeat`; the exclamation-mark PNGs and their markup are gone.
Written by the tester; the builder never edits tests/. Every contract line is derived from the owner's decision of 1 Dec 2026.

Run:  uv run pytest -q -p no:cacheprovider tests/unit/test_type_icons_revert.py

  * icons.js holds `list-numbers` with exactly the path of @phosphor-icons/core 2.1.1 `assets/bold/list-numbers-bold.svg`. The repo's
    rule is the BOLD weight (scripts/fetch_icons.py: "Phosphor Icons, bold weight"), not the regular one, so the new icon is bold like
    the other 90; it enters through scripts/fetch_icons.py NAMES, never typed by hand.
  * `stairs` leaves NAMES and icons.js (list-numbers takes its place as the Quest type icon; the picker offers every icon that is not
    a type icon, so a `stairs` left behind would become a 86th goal icon). `repeat` stays.
  * static/icons/quest-mark.png and routine-mark.png no longer exist, and nothing the page loads (js, css, html, service worker)
    names them or a `data-type-mark`.
Must-allow: `repeat`, `moon`, `arrow-fat-line-right`, `flag-pennant`, `target` stay in icons.js; the home-screen icons stay.
"""

import importlib.util
import re

from conftest import ROOT

STATIC = ROOT / "src" / "intendora" / "web" / "static"
# the inner markup of @phosphor-icons/core 2.1.1 assets/bold/list-numbers-bold.svg (read from unpkg on 1 Dec 2026)
LIST_NUMBERS_BOLD = (
    '<path d="M228,128a12,12,0,0,1-12,12H116a12,12,0,0,1,0-24H216A12,12,0,0,1,228,128ZM116,76H216a12,12,0,0,0,0-24H116a12,12,0,0,0,0,24Z'
    "M216,180H116a12,12,0,0,0,0,24H216a12,12,0,0,0,0-24ZM44,59.31V104a12,12,0,0,0,24,0V40A12,12,0,0,0,50.64,29.27l-16,8a12,12,0,0,0,9.36,22"
    "Zm39.73,96.86a27.7,27.7,0,0,0-11.2-18.63A28.89,28.89,0,0,0,32.9,143a27.71,27.71,0,0,0-4.17,7.54,12,12,0,0,0,22.55,8.21,4,4,0,0,1,.58-1,"
    "4.78,4.78,0,0,1,6.5-.82,3.82,3.82,0,0,1,1.61,2.6,3.63,3.63,0,0,1-.77,2.77l-.13.17L30.39,200.82A12,12,0,0,0,40,220H72a12,12,0,0,0,0-24"
    'H64l14.28-19.11A27.48,27.48,0,0,0,83.73,156.17Z"/>'
)


def icons_js():
    text = (STATIC / "js" / "icons.js").read_text()
    return dict(re.findall(r"'([a-z0-9-]+)':\s*'(.*?)',?\n", text))


def fetch_names():
    spec = importlib.util.spec_from_file_location("fetch_icons_revert", ROOT / "scripts" / "fetch_icons.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.NAMES


def test_icons_js_holds_list_numbers_with_the_phosphor_bold_path():
    held = icons_js()
    assert "list-numbers" in held, "icons.js has no `list-numbers`"
    assert held["list-numbers"] == LIST_NUMBERS_BOLD


def test_list_numbers_comes_in_through_fetch_icons_and_stairs_leaves():
    names = fetch_names()
    assert "list-numbers" in names, "scripts/fetch_icons.py NAMES must list list-numbers (the file is generated)"
    assert "stairs" not in names, "`stairs` is no longer a type icon: it leaves NAMES"
    assert "stairs" not in icons_js(), "`stairs` leaves icons.js"


def test_the_other_type_icons_stay():
    held, names = icons_js(), fetch_names()
    for name in (
        "repeat",
        "moon",
        "arrow-fat-line-right",
        "flag-pennant",
        "target",
        "plus",
        "hourglass-medium",
        "check",
    ):
        assert held.get(name), f"must-allow: icons.js keeps `{name}`"
        assert name in names, f"must-allow: fetch_icons keeps `{name}`"


def test_the_mark_pngs_are_gone_and_the_home_screen_icons_stay():
    for gone in ("quest-mark.png", "routine-mark.png"):
        assert not (STATIC / "icons" / gone).exists(), f"{gone} must be deleted"
    for kept in ("icon-192.png", "icon-512.png", "icon-maskable-512.png", "apple-touch-icon.png"):
        assert (STATIC / "icons" / kept).is_file(), f"must-allow: {kept} stays"


def test_nothing_the_page_loads_names_the_mark_images_or_the_mark_attribute():
    hits = []
    for path in sorted(STATIC.rglob("*")):
        if path.suffix not in {".js", ".css", ".html", ".webmanifest"} or not path.is_file():
            continue
        text = path.read_text()
        for needle in ("quest-mark.png", "routine-mark.png", "data-type-mark", "dataset.typeMark", "type-mark"):
            if needle in text:
                hits.append((str(path.relative_to(STATIC)), needle))
    assert not hits, hits
