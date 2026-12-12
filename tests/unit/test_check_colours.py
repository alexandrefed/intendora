"""Slice 6b: every palette passes contrast, and colour-vision distances are reported.
Written by the tester; the builder never edits tests/.

Source: Story 5.2 of the epics. Its acceptance criteria, as pinned here:
  1. Square text is at least 4.5:1 (WCAG 2.x, normal text) on every colour level of every palette, light and dark,
     and square outlines (the selection outline and the keyboard focus ring) are at least 3:1 against the board;
     the script exits 0.  [derived]
  2. The script simulates protan, deutan and tritan vision and REPORTS the distance between each of the four start
     colours and the end colour, for every palette, light and dark, WITHOUT failing on it (decision 54: the owner's
     own default palette is below the research's working threshold of 15, so a gate would fail it).  [derived]
     So there is no minimum distance here, on purpose; a test below proves a zero distance still exits 0.

Interfaces fixed here:
  src/intendora/colour.py gains three public functions and no second copy of the Oklab or mixing maths:
      contrast(hex_a, hex_b) -> float        WCAG 2.x contrast ratio (L1 + .05) / (L2 + .05), symmetric
      simulate(hex, kind)    -> '#RRGGBB'    kind in 'protan' | 'deutan' | 'tritan'; Machado, Oliveira and Fernandes 2009
                                             matrices at severity 1.0, applied to linear sRGB, clamped to 0..1;
                                             any other kind raises ValueError
      distance(hex_a, hex_b) -> float        Euclidean distance in Oklab, times 100
  scripts/check_colours.py (standard library only, plus intendora.colour):
      python scripts/check_colours.py [--tokens FILE]     FILE defaults to design/tokens.json, same JSON shape
      palettes are the token prefixes ember, sunrise, weight; levels are 0, 0.25, 0.5, 0.75, 1; priorities iu, i, u, n;
      the face is colour.mix(<palette>-<priority>[-dark], <palette>-end[-dark], level); the text colour is
      square-text (light) or square-text-dark (dark); the board is board-wash-start / -mid / -end (and -dark).
      stdout, always: one line per palette that contains the palette name and the word PASS (any case) when that
        palette passes both schemes, or FAIL when it does not; then one line per palette, scheme (light or dark) and
        kind (protan, deutan, tritan) holding all four 'iu=<n> i=<n> u=<n> n=<n>' distances, one decimal or more.
      exit 0 when every contrast check passes; exit 1 when one fails, and the output (stdout or stderr) names the
        palette, the scheme and the two colours of the failing pair as '#RRGGBB'.

The reference maths below is the tester's own and is independent of colour.py. It reproduces the numbers the
implementation-readiness page measured for Ember to Meadow in light mode (protan urgent 2.8, deutan 7.3, tritan 3.3).
"""

import ast
import json
import math
import pathlib
import re
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_colours.py"
COLOUR_PY = ROOT / "src" / "intendora" / "colour.py"
TOKENS = ROOT / "design" / "tokens.json"
PALETTES = ("ember", "sunrise", "weight")
SCHEMES = ("light", "dark")
PRIORITIES = ("iu", "i", "u", "n")
KINDS = ("protan", "deutan", "tritan")
LEVELS = (0, 0.25, 0.5, 0.75, 1)

# Machado, Oliveira and Fernandes 2009, "A Physiologically-based Model for Simulation of Color Vision Deficiency",
# IEEE TVCG 15(6), severity 1.0.
MACHADO = {
    "protan": [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
    "deutan": [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
    "tritan": [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]],
}


# ---------------------------------------------------------------- the tester's reference maths
def _lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _rgb(h):
    return [_lin(int(h[i : i + 2], 16) / 255) for i in (1, 3, 5)]


def _oklab(r):
    lc = math.cbrt(0.4122214708 * r[0] + 0.5363325363 * r[1] + 0.0514459929 * r[2])
    m = math.cbrt(0.2119034982 * r[0] + 0.6806995451 * r[1] + 0.1073969566 * r[2])
    s = math.cbrt(0.0883024619 * r[0] + 0.2817188376 * r[1] + 0.6299787005 * r[2])
    return (
        0.2104542553 * lc + 0.7936177850 * m - 0.0040720468 * s,
        1.9779984951 * lc - 2.4285922050 * m + 0.4505937099 * s,
        0.0259040371 * lc + 0.7827717662 * m - 0.8086757660 * s,
    )


def _simulated_linear(h, kind):
    r = _rgb(h)
    return [min(1.0, max(0.0, sum(MACHADO[kind][i][j] * r[j] for j in range(3)))) for i in range(3)]


def ref_distance(a, b):
    return 100 * math.dist(_oklab(_rgb(a)), _oklab(_rgb(b)))


def ref_simulated_distance(a, b, kind):
    return 100 * math.dist(_oklab(_simulated_linear(a, kind)), _oklab(_simulated_linear(b, kind)))


def ref_contrast(a, b):
    def lum(h):
        r = _rgb(h)
        return 0.2126 * r[0] + 0.7152 * r[1] + 0.0722 * r[2]

    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


# ---------------------------------------------------------------- helpers
def _tokens():
    return json.loads(TOKENS.read_text())


def _write_tokens(tmp_path, **changes):
    data = _tokens()
    data["colors"].update(changes)
    path = tmp_path / "tokens.json"
    path.write_text(json.dumps(data))
    return path


def _run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=ROOT, capture_output=True, text=True, timeout=120)


def _all(result):
    return result.stdout + "\n" + result.stderr


def _suffix(scheme):
    return "-dark" if scheme == "dark" else ""


# ---------------------------------------------------------------- colour.py: contrast
def test_contrast_gives_the_published_wcag_ratios_and_is_symmetric():
    from intendora.colour import contrast

    assert contrast("#000000", "#FFFFFF") == pytest.approx(21.0, abs=0.01)
    assert contrast("#FFFFFF", "#000000") == pytest.approx(21.0, abs=0.01)
    assert contrast("#123456", "#123456") == pytest.approx(1.0, abs=1e-9)
    assert contrast("#767676", "#FFFFFF") == pytest.approx(4.542, abs=0.01)
    assert contrast("#777777", "#FFFFFF") == pytest.approx(4.478, abs=0.01)
    assert contrast("#101418", "#F1453F") == pytest.approx(ref_contrast("#101418", "#F1453F"), abs=0.01)
    assert contrast("#F1453F", "#101418") == pytest.approx(contrast("#101418", "#F1453F"), abs=1e-9)


# ---------------------------------------------------------------- colour.py: simulate
@pytest.mark.parametrize("kind", KINDS)
def test_simulate_matches_the_machado_matrices_at_full_severity(kind):
    from intendora.colour import simulate

    for h in ("#F1453F", "#01AAC6", "#F7AC4D", "#D4DFEB", "#3FC168", "#94F6CC"):
        got = simulate(h, kind)
        assert re.fullmatch(r"#[0-9A-F]{6}", got), got
        want = [min(255, max(0, math.floor(_gam * 255 + 0.5))) for _gam in map(_gamma, _simulated_linear(h, kind))]
        have = [int(got[i : i + 2], 16) for i in (1, 3, 5)]
        assert all(abs(a - b) <= 1 for a, b in zip(have, want, strict=True)), (kind, h, got, want)


def _gamma(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def test_simulate_keeps_greys_grey_and_the_kinds_differ():
    from intendora.colour import simulate

    for kind in KINDS:
        for grey in ("#000000", "#808080", "#FFFFFF"):
            out = simulate(grey, kind)
            channels = [int(out[i : i + 2], 16) for i in (1, 3, 5)]
            assert max(channels) - min(channels) <= 2, (kind, grey, out)
    assert len({simulate("#F1453F", k) for k in KINDS}) == 3


def test_simulate_refuses_an_unknown_kind():
    from intendora.colour import simulate

    for bad in ("normal", "", "deuteranopia", "PROTAN"):
        with pytest.raises(ValueError):
            simulate("#F1453F", bad)


# ---------------------------------------------------------------- colour.py: distance
def test_distance_is_oklab_euclidean_times_one_hundred():
    from intendora.colour import distance

    assert distance("#F1453F", "#F1453F") == pytest.approx(0.0, abs=1e-9)
    assert distance("#000000", "#FFFFFF") == pytest.approx(100.0, abs=0.01)
    for a, b in (("#F1453F", "#3FC168"), ("#01AAC6", "#3FC168"), ("#D4DFEB", "#94F6CC")):
        assert distance(a, b) == pytest.approx(ref_distance(a, b), abs=0.01)
        assert distance(a, b) == pytest.approx(distance(b, a), abs=1e-9)


def test_the_oklab_matrices_live_only_in_colour_py():
    text = COLOUR_PY.read_text()
    assert text.count("0.4122214708") == 1, "a second copy of the Oklab matrix inside colour.py"
    script = SCRIPT.read_text() if SCRIPT.exists() else ""
    for constant in ("0.4122214708", "0.2104542553", "4.0767416621", "0.3963377774"):
        assert constant not in script, f"scripts/check_colours.py carries its own Oklab constant {constant}"


# ---------------------------------------------------------------- the script: shape
def test_the_script_exists_and_imports_only_the_standard_library_and_the_oracle():
    assert SCRIPT.exists(), "scripts/check_colours.py is missing"
    tree = ast.parse(SCRIPT.read_text())
    allowed = set(sys.stdlib_module_names) | {"intendora"}
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module.split(".")[0]]
        for name in names:
            assert name in allowed, f"scripts/check_colours.py imports {name}, which is not standard library"


# ---------------------------------------------------------------- the script: all pass
def test_the_script_exits_0_on_the_real_tokens_with_one_pass_line_per_palette():
    result = _run()
    assert result.returncode == 0, _all(result)
    lines = result.stdout.splitlines()
    for palette in PALETTES:
        mine = [ln for ln in lines if palette in ln.lower() and re.search(r"\bpass\b", ln, re.I)]
        assert len(mine) == 1, (palette, mine, result.stdout)
    assert not re.search(r"\bfail\b", result.stdout, re.I), result.stdout


def test_the_script_prints_a_pass_line_for_the_ramp_and_for_the_goals():
    result = _run()
    assert result.returncode == 0, _all(result)
    lines = result.stdout.splitlines()
    assert "ramp PASS" in lines and "goals PASS" in lines, result.stdout


@pytest.mark.parametrize(
    ("token", "wrong", "word"),
    [
        ("ramp-2", "#000000", "ramp"),
        ("ramp-0-dark", "#FFFFFF", "ramp"),
        ("pillar-8", "#FFFFFF", "goals"),
        ("goal-main-dark", "#101418", "goals"),
    ],
)
def test_a_ramp_or_goal_face_that_loses_its_text_exits_1_and_names_it(tmp_path, token, wrong, word):
    result = _run("--tokens", str(_write_tokens(tmp_path, **{token: wrong})))
    out = _all(result)
    assert result.returncode == 1, out
    assert f"{word} FAIL" in result.stdout and token in out


def test_the_script_reports_every_distance_for_every_palette_scheme_and_kind():
    result = _run()
    assert result.returncode == 0, _all(result)
    colours = _tokens()["colors"]
    lines = result.stdout.splitlines()
    for palette in PALETTES:
        for scheme in SCHEMES:
            for kind in KINDS:
                found = [
                    ln
                    for ln in lines
                    if palette in ln.lower() and scheme in ln.lower() and kind in ln.lower() and re.search(r"\biu=", ln)
                ]
                assert len(found) == 1, (palette, scheme, kind, result.stdout)
                suffix = _suffix(scheme)
                end = colours[f"{palette}-end{suffix}"]
                for priority in PRIORITIES:
                    m = re.search(rf"\b{priority}=(\d+(?:\.\d+)?)", found[0])
                    assert m, (palette, scheme, kind, priority, found[0])
                    want = ref_simulated_distance(colours[f"{palette}-{priority}{suffix}"], end, kind)
                    assert float(m.group(1)) == pytest.approx(want, abs=0.06), (palette, scheme, kind, priority)


def test_the_owners_ember_palette_is_reported_as_it_measures_and_does_not_fail():
    # light protan urgent-pale 'u' is 2.8 apart from the end; the story reports it and does not gate on it
    result = _run()
    assert result.returncode == 0, _all(result)
    line = next(
        ln
        for ln in result.stdout.splitlines()
        if "ember" in ln.lower() and "light" in ln.lower() and "protan" in ln.lower() and "iu=" in ln
    )
    assert float(re.search(r"\bu=(\d+(?:\.\d+)?)", line).group(1)) == pytest.approx(2.8, abs=0.06)


def test_a_zero_colour_vision_distance_is_reported_and_still_exits_0(tmp_path):
    colours = _tokens()["colors"]
    end = colours["ember-end"]
    changes = {f"ember-{p}": end for p in PRIORITIES}  # all four starts equal the end: distance 0, text still passes
    result = _run("--tokens", str(_write_tokens(tmp_path, **changes)))
    assert result.returncode == 0, _all(result)
    line = next(
        ln
        for ln in result.stdout.splitlines()
        if "ember" in ln.lower() and "light" in ln.lower() and "protan" in ln.lower() and "iu=" in ln
    )
    for priority in PRIORITIES:
        assert float(re.search(rf"\b{priority}=(\d+(?:\.\d+)?)", line).group(1)) == pytest.approx(0.0, abs=0.01)


# ---------------------------------------------------------------- the script: must refuse
def test_text_below_4_5_on_a_face_exits_1_and_names_the_pair(tmp_path):
    result = _run("--tokens", str(_write_tokens(tmp_path, **{"sunrise-i": "#000000"})))
    out = _all(result)
    assert result.returncode == 1, out
    assert "sunrise" in out.lower() and "light" in out.lower()
    assert "#000000" in out and "#101418" in out.upper()
    assert re.search(r"\bfail\b", result.stdout, re.I), result.stdout


def test_a_failure_in_dark_mode_alone_exits_1_and_names_dark(tmp_path):
    result = _run("--tokens", str(_write_tokens(tmp_path, **{"weight-u-dark": "#FFFFFF"})))
    out = _all(result)
    assert result.returncode == 1, out
    assert "weight" in out.lower() and "dark" in out.lower()
    assert "#FFFFFF" in out


@pytest.mark.parametrize("scheme", SCHEMES)
def test_an_outline_below_3_to_1_against_the_board_exits_1_and_names_it(tmp_path, scheme):
    suffix = _suffix(scheme)
    board = _tokens()["colors"][f"board-wash-mid{suffix}"]
    for token in ("focus-ring", "text-primary"):
        result = _run("--tokens", str(_write_tokens(tmp_path, **{f"{token}{suffix}": board})))
        out = _all(result)
        assert result.returncode == 1, (token, scheme, out)
        assert token in out and scheme in out.lower(), (token, scheme, out)


def test_the_script_refuses_a_tokens_file_that_does_not_exist(tmp_path):
    result = _run("--tokens", str(tmp_path / "nothing.json"))
    assert result.returncode != 0
    assert "Traceback" not in result.stderr, result.stderr
    assert "nothing.json" in _all(result), "the message must name the missing file"
