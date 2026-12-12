"""Build src/intendora/web/static/js/icons.js (bold) or icons-duotone.js (duotone) from the Phosphor Icons svg files.

python scripts/fetch_icons.py [--weight bold|duotone] [--from-dir DIR] [--out FILE]
Without --from-dir the files and the licence come from unpkg (@phosphor-icons/core 2.1.1). Standard library only.
Exit 1 and no file written when an icon is missing.
"""

import argparse
import re
import sys
import urllib.request
from pathlib import Path

VERSION = "2.1.1"
BASE = f"https://unpkg.com/@phosphor-icons/core@{VERSION}"
NAMES = [
    "repeat",
    "arrow-fat-line-right",
    "list-numbers",
    "flag-pennant",
    "target",
    "moon",
    "plus",
    "hourglass-medium",
    "check",
    "alarm",
    "baby-carriage",
    "barbell",
    "bed",
    "book-open-text",
    "brain",
    "briefcase",
    "broadcast",
    "broom",
    "calculator",
    "calendar-check",
    "camera",
    "carrot",
    "certificate",
    "chalkboard-teacher",
    "champagne",
    "chats-circle",
    "cheers",
    "cigarette-slash",
    "clover",
    "coffee",
    "coins",
    "compass",
    "cookie",
    "cooking-pot",
    "couch",
    "credit-card",
    "device-mobile",
    "door-open",
    "drop",
    "flower-lotus",
    "footprints",
    "fork-knife",
    "gift",
    "globe-hemisphere-east",
    "graduation-cap",
    "hand-coins",
    "hand-heart",
    "hand-waving",
    "hands-praying",
    "handshake",
    "heart",
    "heart-straight",
    "heartbeat",
    "house",
    "identification-badge",
    "kanban",
    "key",
    "ladder-simple",
    "lamp",
    "lighthouse",
    "list-checks",
    "map-trifold",
    "money",
    "mountains",
    "notebook",
    "package",
    "paint-brush",
    "paint-roller",
    "palette",
    "pants",
    "parachute",
    "pen-nib",
    "person-simple-run",
    "phone-call",
    "piano-keys",
    "piggy-bank",
    "recycle",
    "scales",
    "smiley",
    "soccer-ball",
    "stethoscope",
    "storefront",
    "suitcase-rolling",
    "sun-horizon",
    "terminal-window",
    "ticket",
    "translate",
    "tree",
    "umbrella",
    "users-four",
    "users-three",
    "wallet",
    "wind",
    "wine",
]
JS_DIR = Path(__file__).resolve().parent.parent / "src" / "intendora" / "web" / "static" / "js"
DEFAULT_OUT = {"bold": JS_DIR / "icons.js", "duotone": JS_DIR / "icons-duotone.js"}
LICENCE_FILE = "LICENSE"


def _get(url: str) -> str:
    with urllib.request.urlopen(url, timeout=30) as resp:
        return resp.read().decode("utf-8")


def _inner(svg: str) -> str:
    m = re.search(r"<svg\b[^>]*>(.*)</svg>", svg, re.S)
    if not m:
        raise ValueError("no svg element")
    return m.group(1).strip()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--weight", choices=sorted(DEFAULT_OUT), default="bold", help="which Phosphor weight to build")
    ap.add_argument("--from-dir", help="read <name>-<weight>.svg (and LICENSE, if present) from this folder")
    ap.add_argument("--out", help="file to write (default: icons.js, or icons-duotone.js for duotone)")
    args = ap.parse_args(argv)
    weight = args.weight
    # bold files are `<name>-bold.svg` under assets/bold; duotone files are `<name>-duotone.svg` under assets/duotone

    icons, missing = {}, []
    for name in NAMES:
        try:
            if args.from_dir:
                svg = (Path(args.from_dir) / f"{name}-{weight}.svg").read_text()
            else:
                svg = _get(f"{BASE}/assets/{weight}/{name}-{weight}.svg")
            icons[name] = _inner(svg)
        except (OSError, ValueError):
            missing.append(name)
    if missing:
        print(f"missing icons: {', '.join(missing)}", file=sys.stderr)
        return 1

    licence = None
    if args.from_dir:
        lic = Path(args.from_dir) / LICENCE_FILE
        if lic.is_file():
            licence = lic.read_text()
    if licence is None:
        try:
            licence = _get(f"{BASE}/{LICENCE_FILE}")
        except OSError:
            licence = _FALLBACK_LICENCE
    licence = licence.strip().replace("*/", "* /")

    lines = [f"/* Phosphor Icons, {weight} weight, from @phosphor-icons/core {VERSION} (MIT)", ""]
    lines += [f" * {ln}".rstrip() for ln in licence.splitlines()]
    lines += [" */", "", "export const VIEWBOX = '0 0 256 256';", "", "export const ICONS = {"]
    for name in NAMES:
        lines.append(f"  '{name}': {_js_string(icons[name])},")
    lines += ["};", ""]
    out = Path(args.out) if args.out else DEFAULT_OUT[weight]
    out.write_text("\n".join(lines))
    return 0


def _js_string(text: str) -> str:
    return "'" + text.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n") + "'"


_FALLBACK_LICENCE = """MIT License

Copyright (c) 2020-2023 Phosphor Icons

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE."""


if __name__ == "__main__":
    sys.exit(main())
