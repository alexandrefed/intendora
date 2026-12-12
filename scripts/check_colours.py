"""Slice 6b: text and outline contrast must pass in every palette and scheme, on the five ramp stops and on the gold and pillar faces; colour-vision distances are reported only.

Usage: python scripts/check_colours.py [--tokens FILE]   (FILE defaults to design/tokens.json)
Exit 0 when every contrast check passes, 1 when one fails (palette, scheme and both colours are named), 2 on a bad file.
Colour-vision distances are reported and never fail (Story 5.2, decision 54).
"""

import argparse
import json
import sys
from pathlib import Path

from intendora.colour import contrast, mix, simulated_distance

PALETTES = ("ember", "sunrise", "weight")
PRIORITIES = ("iu", "i", "u", "n")
KINDS = ("protan", "deutan", "tritan")
LEVELS = (0, 0.25, 0.5, 0.75, 1)
SCHEMES = (("light", ""), ("dark", "-dark"))
BOARD = ("board-wash-start", "board-wash-mid", "board-wash-end")
CONTOURS = ("empty", "resting")
DEFAULT = Path(__file__).resolve().parents[1] / "design" / "tokens.json"


def failures(colours: dict, palette: str, scheme: str, suffix: str) -> list[str]:
    found = []
    text = colours[f"square-text{suffix}"]
    end = colours[f"{palette}-end{suffix}"]
    for priority in PRIORITIES:
        start = colours[f"{palette}-{priority}{suffix}"]
        for level in LEVELS:
            face = mix(start, end, level)
            ratio = contrast(text, face)
            if ratio < 4.5:
                found.append(
                    f"{palette} {scheme}: text {text} on face {face} ({priority} level {level}) is {ratio:.2f}:1, need 4.5:1"
                )
    for token in ("text-primary", "focus-ring"):
        outline = colours[f"{token}{suffix}"]
        for wash in BOARD:
            board = colours[f"{wash}{suffix}"]
            ratio = contrast(outline, board)
            if ratio < 3.0:
                found.append(f"{palette} {scheme}: {token} {outline} on {wash} {board} is {ratio:.2f}:1, need 3:1")
    return found


def contour_failures(colours: dict, scheme: str, suffix: str) -> list[str]:
    """The outline of an empty or resting square must stand out from the board at 3:1 (the real outline colour, not a hairline)."""
    found = []
    for word in CONTOURS:
        names = sorted(k for k in colours if word in k and not k.endswith("-dark"))
        if not names:
            raise KeyError(f"a colour for the {word} square's contour")
        for name in names:
            outline = colours[f"{name}{suffix}"]
            for wash in BOARD:
                board = colours[f"{wash}{suffix}"]
                ratio = contrast(outline, board)
                if ratio < 3.0:
                    found.append(
                        f"{scheme}: {word} contour {name}{suffix} {outline} on {wash} {board} is {ratio:.2f}:1, need 3:1"
                    )
    return found


def ramp_failures(colours: dict, scheme: str, suffix: str) -> list[str]:
    """The square text must read at 4.5:1 on each of the five ramp stops."""
    text = colours[f"square-text{suffix}"]
    found = []
    for i in range(5):
        face = colours[f"ramp-{i}{suffix}"]
        ratio = contrast(text, face)
        if ratio < 4.5:
            found.append(f"{scheme}: text {text} on ramp-{i}{suffix} {face} is {ratio:.2f}:1, need 4.5:1")
    return found


def goal_failures(colours: dict, scheme: str, suffix: str) -> list[str]:
    """White on each of the eight pillars, and the main goal's own text on gold, at 4.5:1."""
    found = []
    white = colours[f"goal-default-text{suffix}"]
    for i in range(1, 9):
        face = colours[f"pillar-{i}{suffix}"]
        ratio = contrast(white, face)
        if ratio < 4.5:
            found.append(f"{scheme}: text {white} on pillar-{i}{suffix} {face} is {ratio:.2f}:1, need 4.5:1")
    gold = colours[f"goal-main{suffix}"]
    ink = colours[f"goal-main-text{suffix}"]
    ratio = contrast(ink, gold)
    if ratio < 4.5:
        found.append(f"{scheme}: text {ink} on goal-main{suffix} {gold} is {ratio:.2f}:1, need 4.5:1")
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tokens", default=str(DEFAULT))
    path = Path(parser.parse_args().tokens)
    try:
        colours = json.loads(path.read_text())["colors"]
    except (OSError, ValueError, KeyError) as exc:
        print(f"check_colours: cannot read tokens file {path}: {exc}", file=sys.stderr)
        return 2
    try:
        bad = {}
        for palette in PALETTES:
            bad[palette] = []
            for scheme, suffix in SCHEMES:
                bad[palette] += failures(colours, palette, scheme, suffix)
        bad["contours"] = []
        bad["ramp"] = []
        bad["goals"] = []
        for scheme, suffix in SCHEMES:
            bad["contours"] += contour_failures(colours, scheme, suffix)
            bad["ramp"] += ramp_failures(colours, scheme, suffix)
            bad["goals"] += goal_failures(colours, scheme, suffix)
        reports = []
        for palette in PALETTES:
            for scheme, suffix in SCHEMES:
                end = colours[f"{palette}-end{suffix}"]
                for kind in KINDS:
                    parts = []
                    for priority in PRIORITIES:
                        start = colours[f"{palette}-{priority}{suffix}"]
                        parts.append(f"{priority}={simulated_distance(start, end, kind):.1f}")
                    reports.append(f"{palette} {scheme} {kind} distance to end: {' '.join(parts)}")
    except KeyError as exc:
        print(f"check_colours: token {exc} missing from {path}", file=sys.stderr)
        return 2
    for palette in (*PALETTES, "contours", "ramp", "goals"):
        sep = " " if palette in ("ramp", "goals") else ": "
        print(f"{palette}{sep}{'FAIL' if bad[palette] else 'PASS'}")
    for line in reports:
        print(line)
    for palette in (*PALETTES, "contours", "ramp", "goals"):
        for line in bad[palette]:
            print(f"FAIL {line}", file=sys.stderr)
    return 1 if any(bad.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
