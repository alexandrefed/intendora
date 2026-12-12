"""The five-colour ramp: where a square starts by priority and how a count walks it, the same in colour.py and colour.js."""

import base64
import json
import pathlib
import shutil
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
COLOURS = json.loads((ROOT / "design" / "tokens.json").read_text())["colors"]
COLOUR_JS = ROOT / "src" / "intendora" / "web" / "static" / "js" / "colour.js"

# The table of the spec: the index after 0, 1, 2 ... presses, for an important-and-urgent start and for any other start.
TABLE = {
    1: ([0, 4], [1, 4]),
    2: ([0, 1, 4], [1, 2, 4]),
    3: ([0, 1, 2, 4], [1, 2, 3, 4]),
    4: ([0, 1, 2, 3, 4], [1, 1, 2, 3, 4]),
    5: ([0, 0, 1, 2, 3, 4], [1, 1, 2, 2, 3, 4]),
    8: ([0, 0, 1, 1, 2, 2, 3, 3, 4], [1, 1, 1, 2, 2, 2, 3, 3, 4]),
}
OTHERS = ("i", "u", "n")


@pytest.fixture(scope="module")
def colour():
    from intendora import colour as module

    return module


@pytest.mark.parametrize("target", TABLE)
def test_the_important_and_urgent_start_walks_the_table(colour, target):
    got = [colour.ramp_index("iu", done, target) for done in range(target + 1)]
    assert got == TABLE[target][0]


@pytest.mark.parametrize("target", TABLE)
@pytest.mark.parametrize("priority", OTHERS)
def test_every_other_start_walks_the_table(colour, priority, target):
    got = [colour.ramp_index(priority, done, target) for done in range(target + 1)]
    assert got == TABLE[target][1]


def test_past_the_count_stays_green_and_no_count_is_off_the_ramp(colour):
    assert colour.ramp_index("iu", 5, 3) == 4
    assert colour.ramp_index("n", 99, 1) == 4
    assert colour.ramp_index("iu", 0, 0) is None
    assert colour.ramp_index("n", 2, 0) is None


def test_the_face_is_the_token_in_light_and_dark(colour):
    assert colour.ramp_face("iu", 1, 1, "light") == COLOURS["ramp-4"]  # done: green
    assert colour.ramp_face("iu", 0, 3, "light") == COLOURS["ramp-0"]
    assert colour.ramp_face("iu", 0, 3, "dark") == COLOURS["ramp-0-dark"]
    assert colour.ramp_face("n", 0, 3, "light") == COLOURS["ramp-1"]
    assert colour.ramp_face("n", 2, 3, "dark") == COLOURS["ramp-3-dark"]
    assert colour.ramp_face("n", 3, 3, "dark") == COLOURS["ramp-4-dark"]
    assert colour.ramp_face("n", 0, 0, "light") is None


def test_a_bad_scheme_is_refused(colour):
    with pytest.raises(ValueError, match="scheme"):
        colour.ramp_face("n", 0, 3, "sepia")


def test_the_five_stops_exist_in_both_schemes_and_are_hex():
    for i in range(5):
        for key in (f"ramp-{i}", f"ramp-{i}-dark"):
            assert key in COLOURS and len(COLOURS[key]) == 7


def _node(expression):
    code = base64.b64encode(COLOUR_JS.read_bytes()).decode()
    url = f"data:text/javascript;base64,{code}"
    script = f"const m = await import({json.dumps(url)}); console.log(JSON.stringify({expression}));"
    done = subprocess.run(
        ["node", "--input-type=module", "-e", script], capture_output=True, text=True, timeout=60, cwd=str(ROOT)
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="NODE ABSENT: colour.js rampIndex is not checked here")
def test_colour_js_ramp_index_gives_the_same_table_as_colour_py(colour):
    cases = [(p, d, t) for p in ("iu", "i", "u", "n") for t in (0, 1, 2, 3, 4, 5, 8, 12) for d in range(t + 3)]
    got = _node(f"{json.dumps(cases)}.map(([p, d, t]) => m.rampIndex(p, d, t))")
    assert got == [colour.ramp_index(p, d, t) for p, d, t in cases]
    assert None not in [g for g, (_, _, t) in zip(got, cases, strict=True) if t > 0]


def test_colour_js_types_no_colour_in_the_ramp_code():
    text = COLOUR_JS.read_text()
    assert "rampIndex" in text
    assert not any(v.upper() in text.upper() for k, v in COLOURS.items() if k.startswith(("ramp-", "pillar-")))
