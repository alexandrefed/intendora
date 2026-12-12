"""The Oklab oracle for a square's face colour; the page's colour.js must give the same hex.

Colours are read from design/tokens.json; none is typed here. Matrices are Ottosson's published Oklab ones.
Rounding is half away from zero on 0..255 after clamping, the same as colour.js.
"""

import json
import math
from pathlib import Path

_TOKENS = Path(__file__).resolve().parents[2] / "design" / "tokens.json"
PRIORITIES = ("iu", "i", "u", "n")
SCHEMES = ("light", "dark")


def _tokens() -> dict:
    return json.loads(_TOKENS.read_text())


def _lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c: float) -> float:
    c = min(1.0, max(0.0, c))
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _to_lab(hexs: str) -> tuple[float, float, float]:
    return _lab_of_linear(*(_lin(int(hexs[i : i + 2], 16) / 255) for i in (1, 3, 5)))


def _lab_of_linear(r: float, g: float, b: float) -> tuple[float, float, float]:
    lc = math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m = math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s = math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return (
        0.2104542553 * lc + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * lc - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * lc + 0.7827717662 * m - 0.8086757660 * s,
    )


def _byte(c: float) -> int:
    return min(255, max(0, math.floor(_gam(c) * 255 + 0.5)))


def _linear_rgb(big_l: float, a: float, b: float) -> tuple[float, float, float]:
    lc = (big_l + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (big_l - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (big_l - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (
        4.0767416621 * lc - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * lc + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * lc - 0.7034186147 * m + 1.7076147010 * s,
    )


def _from_lab(lab: tuple[float, float, float]) -> str:
    rgb = _linear_rgb(*lab)
    return "#" + "".join(f"{_byte(c):02X}" for c in rgb)


def _clamp(level: float) -> float:
    return min(1.0, max(0.0, level))


def mix(start_hex: str, end_hex: str, level: float) -> str:
    level = _clamp(level)
    if level == 0:
        return start_hex.upper()
    if level == 1:
        return end_hex.upper()
    a, b = _to_lab(start_hex), _to_lab(end_hex)
    return _from_lab(tuple(x + (y - x) * level for x, y in zip(a, b, strict=True)))


def _check_scheme(scheme: str) -> str:
    if scheme not in SCHEMES:
        raise ValueError(f"scheme must be one of {SCHEMES}, got {scheme!r}")
    return "-dark" if scheme == "dark" else ""


def face(priority: str, level: float, scheme: str, palette: str | None = None) -> str:
    """The face of a square: the chosen palette (the tokens' `palette`, ember when none is named) mixed toward its end colour."""
    if priority not in PRIORITIES:
        raise ValueError(f"priority must be one of {PRIORITIES}, got {priority!r}")
    suffix = _check_scheme(scheme)
    tokens = _tokens()
    colors = tokens["colors"]
    palette = palette or tokens.get("palette", "ember")
    return mix(colors[f"{palette}-{priority}{suffix}"], colors[f"{palette}-end{suffix}"], level)


def ramp_index(priority: str, done: int, target: int) -> int | None:
    """The ramp stop (0 reddest, 4 green) of a counted square; None when it has no count today."""
    if target <= 0:
        return None
    if done >= target:
        return 4
    start = 0 if priority == "iu" else 1
    room = 4 - start
    return start + (done if target <= room else done * room // target)


def ramp_face(priority: str, done: int, target: int, scheme: str) -> str | None:
    """The face of a counted square on the ramp, read from the tokens; None when it has no count today."""
    suffix = _check_scheme(scheme)
    index = ramp_index(priority, done, target)
    return None if index is None else _tokens()["colors"][f"ramp-{index}{suffix}"]


def wall_oklab(face_hex: str, scheme: str) -> tuple[float, float, float]:
    """The wall's Oklab before gamut clipping: the face's L lowered by exactly the scheme's amount."""
    _check_scheme(scheme)
    amount = _tokens()["relief"][f"side-darkening-{scheme}"]
    big_l, a, b = _to_lab(face_hex)
    return (max(0.0, big_l - amount), a, b)


def wall(face_hex: str, scheme: str) -> str:
    return _from_lab(wall_oklab(face_hex, scheme))


def height(level: float) -> float:
    return math.floor(2 + 3 * _clamp(level) + 0.5)


def _rgb_linear(hexs: str) -> tuple[float, float, float]:
    return tuple(_lin(int(hexs[i : i + 2], 16) / 255) for i in (1, 3, 5))


def contrast(hex_a: str, hex_b: str) -> float:
    """WCAG 2.x contrast ratio, (L1 + 0.05) / (L2 + 0.05), symmetric."""

    def lum(h: str) -> float:
        r, g, b = _rgb_linear(h)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    hi, lo = sorted((lum(hex_a), lum(hex_b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# Machado, Oliveira and Fernandes 2009, severity 1.0, applied to linear sRGB.
_MACHADO = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}


def simulate(hexs: str, kind: str) -> str:
    return "#" + "".join(f"{_byte(c):02X}" for c in _simulated_linear(hexs, kind))


def _simulated_linear(hexs: str, kind: str) -> tuple[float, float, float]:
    if kind not in _MACHADO:
        raise ValueError(f"kind must be one of {tuple(_MACHADO)}, got {kind!r}")
    rgb = _rgb_linear(hexs)
    return tuple(_clamp(sum(m * c for m, c in zip(row, rgb, strict=True))) for row in _MACHADO[kind])


def simulated_distance(hex_a: str, hex_b: str, kind: str) -> float:
    """distance() between the two colours as seen with the given colour-vision kind, before byte rounding."""
    a, b = (_lab_of_linear(*_simulated_linear(h, kind)) for h in (hex_a, hex_b))
    return 100 * math.dist(a, b)


def distance(hex_a: str, hex_b: str) -> float:
    """Euclidean distance in Oklab, times 100."""
    return 100 * math.dist(_to_lab(hex_a), _to_lab(hex_b))
