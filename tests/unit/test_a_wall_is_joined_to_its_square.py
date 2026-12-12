"""A raised thing's side wall is joined to it at every corner.

A wall drawn as ONE hard shadow moved down and to the right leaves the corners open: the thing looks like a
tile lying on another tile. A wall is drawn in steps of at most one pixel, so the side is filled from the
face down to the board. This file refuses the open-cornered drawing wherever the page's look is written.
"""

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
WHERE = [ROOT / "src" / "intendora" / "web" / "static", ROOT / "scripts"]
KINDS = {".css", ".js", ".html", ".py", ".svg"}

# One hard shadow (no blur, no spread) moved down: "<x>px <y>px 0 <colour>", not an inset one.
HARD = re.compile(r"(?<![\w.-])(-?\d+(?:\.\d+)?)px (\d+(?:\.\d+)?)px 0 (var\(--[\w-]+\)|#[0-9a-fA-F]{3,8})(?! *inset)")
DECLARATION = re.compile(r"box-shadow\s*:\s*([^;{}]+)")
STEP = 1.01  # px: the most a wall may drop from one step to the next


def open_walls(text: str) -> list[str]:
    found = []
    for declaration in DECLARATION.findall(text):
        by_colour: dict[str, list[float]] = {}
        for _x, y, colour in HARD.findall(re.sub(r"inset[^,]*", "", declaration)):
            by_colour.setdefault(colour, []).append(float(y))
        for colour, drops in by_colour.items():
            last = 0.0
            for drop in sorted(drops):
                if drop - last > STEP:
                    found.append(f"{declaration.strip()[:90]} ({colour}: {last:g}px to {drop:g}px in one step)")
                    break
                last = drop
    return found


def test_the_check_sees_an_open_wall_and_passes_a_joined_one():
    assert open_walls("a { box-shadow: 3.2px 4px 0 var(--side); }")
    assert not open_walls(
        "a { box-shadow: 0.8px 1px 0 var(--side), 1.6px 2px 0 var(--side), 2.4px 3px 0 var(--side), 3.2px 4px 0 var(--side); }"
    )
    assert not open_walls("a { box-shadow: 1px 1px 0 var(--edge) inset, 0 14px 22px -10px var(--glow); }")


def test_no_wall_is_drawn_as_one_shadow_moved_away_from_its_square():
    bad = []
    for base in WHERE:
        for path in sorted(base.rglob("*")):
            if path.suffix in KINDS and path.is_file():
                for line in open_walls(path.read_text(encoding="utf-8", errors="ignore")):
                    bad.append(f"{path.relative_to(ROOT)}: {line}")
    assert not bad, "walls with open corners:\n" + "\n".join(bad)
