"""Draw the home-screen icons from design/brand/icon.svg with resvg-py (pinned in the dev group); same input, same bytes.

    python scripts/gen_icons.py [--out DIR]     (default: src/intendora/web/static/icons)

The master is a full-bleed square with its block inside the central safe zone, so the one drawing serves the plain, the
maskable and the apple-touch icons. The PNGs are re-encoded without any text or time chunk.
"""

import argparse
import pathlib
import struct
import zlib

import resvg_py

ROOT = pathlib.Path(__file__).resolve().parent.parent
MASTER = ROOT / "design" / "brand" / "icon.svg"
DEFAULT_OUT = ROOT / "src" / "intendora" / "web" / "static" / "icons"
SIZES = {"icon-192.png": 192, "icon-512.png": 512, "icon-maskable-512.png": 512, "apple-touch-icon.png": 180}


def _chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def _clean(png):
    """Keep only IHDR, IDAT and IEND, so nothing about the machine or the moment is left in the file."""
    keep, pos = [], 8
    while pos < len(png):
        (length,) = struct.unpack(">I", png[pos : pos + 4])
        kind = png[pos + 4 : pos + 8]
        if kind in (b"IHDR", b"IDAT", b"IEND"):
            keep.append(png[pos : pos + 12 + length])
        pos += 12 + length
    return png[:8] + b"".join(keep)


def render(svg_text, size):
    return _clean(bytes(resvg_py.svg_to_bytes(svg_string=svg_text, width=size, height=size)))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    svg = MASTER.read_text(encoding="utf-8")
    for name, size in SIZES.items():
        (out / name).write_bytes(render(svg, size))


if __name__ == "__main__":
    main()
