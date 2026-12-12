"""Step 6a1: the page's colours, type, spacing, relief and motion come from one generated token file.

Written by the tester; the builder never edits tests/. What the builder must produce:

  scripts/gen_tokens.py                          standard library only (no third-party import)
  src/intendora/web/static/css/tokens.css        the committed output of the script

Generator interface (fixed here):
  python scripts/gen_tokens.py                   reads design/tokens.json and writes css/tokens.css, both found relative to
                                                 the script's own folder (the repository root is the script's parent folder)
  python scripts/gen_tokens.py --tokens IN --out OUT
                                                 reads IN instead of design/tokens.json and writes OUT instead of the
                                                 committed file (parent folders of OUT are created); exit code 0, nothing
                                                 else is written. The tests use these two options so they never touch the
                                                 committed file.

Output format (fixed here):
  - Starts with a /* ... */ comment saying the file is generated from design/tokens.json by scripts/gen_tokens.py and
    must not be edited by hand. LF line endings, one trailing newline.
  - One custom property per token, names in kebab case:
        colors       --<name>                        e.g. --ember-iu: #F1453F;   (the "-dark" keys do NOT get a property
                                                     of their own: --ember-iu-dark is the dark value of --ember-iu)
        typography   --typography-<name>-<prop>      e.g. --typography-body-font-size: 16px;  (fontFamily -> font-family)
        rounded      --rounded-<name>
        spacing      --spacing-<name>
        relief       --relief-<name>
        motion       --motion-<name>
    A number is written as its number (0.8, 680, 1.45); a string is written as it is.
        components   --components-<name>-<prop>      e.g. --components-panel-width: 720px;  A reference {group.name} is written as
                                                     var(--name) for colours and var(--group-name) for rounded, spacing, relief,
                                                     motion; a reference to a typography token has no property and is left out.
        palette      --start-iu, --start-i, --start-u, --start-n, --start-end   var(--<palette>-<key>) in light and dark
                                                     ("palette" key of the tokens, "ember" when absent).
  - Light values on :root. Dark values (the "-dark" colours, under the name without "-dark") twice: inside
    @media (prefers-color-scheme: dark) { :root ... } and on :root[data-theme="dark"]. Within each block the
    declarations are sorted by property name, so generating is deterministic whatever the order of keys in the input.
"""

import ast
import json
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
SCRIPT = ROOT / "scripts" / "gen_tokens.py"
TOKENS_JSON = ROOT / "design" / "tokens.json"
CSS_DIR = ROOT / "src" / "intendora" / "web" / "static" / "css"
TOKENS_CSS = CSS_DIR / "tokens.css"
GROUPS = ("colors", "typography", "rounded", "spacing", "relief", "motion")
PREFIX = {
    "typography": "--typography-",
    "rounded": "--rounded-",
    "spacing": "--spacing-",
    "relief": "--relief-",
    "motion": "--motion-",
}
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")

MINI = {
    "version": "1.1.0",
    "source": "DESIGN.md",
    "colors": {"zeta": "#112233", "zeta-dark": "#EEDDCC", "alpha": "#445566", "alpha-dark": "#AABBCC"},
    "typography": {
        "body": {
            "fontFamily": "system-ui, 'Segoe UI', sans-serif",
            "fontSize": "16px",
            "fontWeight": 400,
            "lineHeight": 1.45,
        }
    },
    "rounded": {"sm": "6px"},
    "spacing": {"1": "4px"},
    "relief": {"flush": "0px", "side-across-per-down": 0.8},
    "motion": {"square-rise": "280ms", "sheet-damping-tap": 1.0},
    "components": {"panel": {"backgroundColor": "{colors.zeta}", "rounded": "{rounded.sm}"}},
}


def run(*args, cwd=ROOT):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], cwd=cwd, capture_output=True, text=True)


def generate(tmp_path, tokens=None, name="out/tokens.css"):
    """Run the script on `tokens` (a dict, default the real design/tokens.json) and return (result, output bytes or None)."""
    source = TOKENS_JSON
    if tokens is not None:
        source = tmp_path / "in.json"
        source.write_text(json.dumps(tokens, indent=1), encoding="utf-8")
    out = tmp_path / name
    result = run("--tokens", source, "--out", out)
    return result, (out.read_bytes() if out.is_file() else None)


# ------------------------------------------------------------------ a small CSS reader, enough for this file
def strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def declarations(body):
    found = []
    for part in body.split(";"):
        if ":" in part and part.strip().startswith("--"):
            name, value = part.split(":", 1)
            found.append((name.strip(), value.strip()))
    return found


def rules(css):
    """Top-level rules of `css` as a list of (selector, body); body keeps nested braces."""
    css, out, depth, start, sel = strip_comments(css), [], 0, 0, ""
    for i, ch in enumerate(css):
        if ch == "{":
            if depth == 0:
                sel, start = css[start:i].strip(), i + 1
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                out.append((re.sub(r"\s+", " ", sel), css[start:i]))
                start = i + 1
    assert depth == 0, "unbalanced braces"
    return out


def blocks(css):
    """Return (light, media_dark, attr_dark) as lists of (property, value)."""
    top = rules(css)
    light = [b for s, b in top if s == ":root"]
    media = [b for s, b in top if s.startswith("@media") and "prefers-color-scheme: dark" in s]
    attr = [b for s, b in top if '[data-theme="dark"]' in s and not s.startswith("@media")]
    assert len(light) == 1, "need exactly one plain :root block, found %d" % len(light)  # noqa: UP031
    assert len(media) == 1, "need exactly one @media (prefers-color-scheme: dark) block, found %d" % len(media)  # noqa: UP031
    assert len(attr) == 1, 'need exactly one :root[data-theme="dark"] block, found %d' % len(attr)  # noqa: UP031
    inner = rules(media[0])
    assert len(inner) == 1 and ":root" in inner[0][0], "the media block must hold one :root rule"
    return declarations(light[0]), declarations(inner[0][1]), declarations(attr[0])


def prop(group, key, sub=None):
    if group == "colors":
        return "--" + key
    name = PREFIX[group] + key
    if sub:
        name += "-" + re.sub(r"([A-Z])", lambda m: "-" + m.group(1).lower(), sub)
    return name


def _expected_core(tokens):
    light, dark = {}, {}
    for key, value in tokens["colors"].items():
        (dark if key.endswith("-dark") else light)[prop("colors", key.removesuffix("-dark"))] = value
    for group in GROUPS[1:]:
        for key, value in tokens[group].items():
            if isinstance(value, dict):
                for sub, v in value.items():
                    light[prop(group, key, sub)] = v
            else:
                light[prop(group, key)] = value
    return light, dark


def component_value(value):
    m = re.fullmatch(r"\{(\w+)\.([\w-]+)\}", value)
    if not m:
        return value
    group, name = m.groups()
    if group == "colors":
        return "var(--%s)" % name  # noqa: UP031
    if group == "typography":
        return None
    return "var(%s%s)" % (PREFIX[group], name)  # noqa: UP031


def expected_light_and_dark(tokens):
    light, dark = _expected_core(tokens)
    for key, props in tokens["components"].items():
        for sub, v in props.items():
            shown = component_value(v)
            if shown is not None:
                light["--components-%s-%s" % (key, re.sub(r"([A-Z])", lambda m: "-" + m.group(1).lower(), sub))] = shown  # noqa: UP031
    palette = tokens.get("palette", "ember")
    for key in ("iu", "i", "u", "n", "end"):
        light["--start-" + key] = dark["--start-" + key] = "var(--%s-%s)" % (palette, key)  # noqa: UP031
    return light, dark


def same_value(got, want):
    if isinstance(want, (int, float)) and not isinstance(want, bool):
        return re.fullmatch(r"-?\d+(\.\d+)?", got) is not None and float(got) == float(want)
    return got == want


# ------------------------------------------------------------------ the committed file (the node's own check)
def test_the_script_and_the_committed_css_exist():
    assert SCRIPT.is_file(), "scripts/gen_tokens.py is missing"
    assert TOKENS_CSS.is_file(), "src/intendora/web/static/css/tokens.css is missing"


def test_regenerating_gives_bytes_identical_to_the_committed_file(tmp_path):
    result, produced = generate(tmp_path)
    assert result.returncode == 0, result.stderr
    assert produced is not None, "the script wrote no file at --out"
    assert TOKENS_CSS.is_file() and produced == TOKENS_CSS.read_bytes()


def test_running_with_no_option_rewrites_the_committed_path_found_from_the_script_folder(tmp_path):
    # Copy the script and the token file into a throw-away tree: the default must resolve relative to the script, not to the cwd.
    (tmp_path / "scripts").mkdir()
    (tmp_path / "design").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts" / "gen_tokens.py")
    shutil.copy(TOKENS_JSON, tmp_path / "design" / "tokens.json")
    elsewhere = tmp_path / "somewhere-else"
    elsewhere.mkdir()
    result = subprocess.run(
        [sys.executable, str(tmp_path / "scripts" / "gen_tokens.py")], cwd=elsewhere, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    written = tmp_path / "src" / "intendora" / "web" / "static" / "css" / "tokens.css"
    assert written.is_file() and written.read_bytes() == TOKENS_CSS.read_bytes()
    assert list(elsewhere.iterdir()) == []


# ------------------------------------------------------------------ what the committed file holds
def test_header_comment_says_generated_and_do_not_edit():
    text = TOKENS_CSS.read_text(encoding="utf-8")
    assert text.lstrip().startswith("/*"), "the file must open with a comment"
    header = text.lstrip()[: text.lstrip().index("*/")].lower()
    assert "generated" in header and "design/tokens.json" in header and "gen_tokens.py" in header
    assert re.search(r"(do not|never|must not)[^.\n]*edit", header), header


def test_line_endings_and_trailing_newline():
    raw = TOKENS_CSS.read_bytes()
    assert b"\r" not in raw and raw.endswith(b"\n") and not raw.endswith(b"\n\n")


def test_every_light_token_has_one_property_with_its_value():
    tokens = json.loads(TOKENS_JSON.read_text(encoding="utf-8"))
    light_want, _ = expected_light_and_dark(tokens)
    light, _, _ = blocks(TOKENS_CSS.read_text(encoding="utf-8"))
    names = [n for n, _ in light]
    assert len(names) == len(set(names)), "a property is declared twice in :root"
    got = dict(light)
    assert set(got) == set(light_want), {
        "missing": sorted(set(light_want) - set(got)),
        "extra": sorted(set(got) - set(light_want)),
    }
    wrong = {n: (got[n], light_want[n]) for n in light_want if not same_value(got[n], light_want[n])}
    assert not wrong, wrong


def test_the_dark_colours_are_in_both_dark_blocks_exactly_once():
    tokens = json.loads(TOKENS_JSON.read_text(encoding="utf-8"))
    _, dark_want = expected_light_and_dark(tokens)
    assert (
        len(dark_want) == 47 + 5
    )  # 47 dark colours (palettes, ramp, pillars and goals included) and the five --start names
    _, media, attr = blocks(TOKENS_CSS.read_text(encoding="utf-8"))
    for label, block in (("media", media), ("data-theme", attr)):
        names = [n for n, _ in block]
        assert len(names) == len(set(names)), label + ": a property is declared twice"
        assert dict(block) == dark_want, label


def test_no_dark_suffixed_colour_property_exists_and_nothing_is_a_component_reference():
    tokens = json.loads(TOKENS_JSON.read_text(encoding="utf-8"))
    css = strip_comments(TOKENS_CSS.read_text(encoding="utf-8"))
    declared = {n for block in blocks(TOKENS_CSS.read_text(encoding="utf-8")) for n, _ in block}
    dark_keys = {"--" + k for k in tokens["colors"] if k.endswith("-dark")}
    assert not declared & dark_keys, sorted(declared & dark_keys)
    for ref in ("{colors.", "{rounded.", "{spacing.", "{typography."):
        assert ref not in css


def test_declarations_are_sorted_in_each_block():
    for block in blocks(TOKENS_CSS.read_text(encoding="utf-8")):
        names = [n for n, _ in block]
        assert names and names == sorted(names)


def test_every_colour_of_tokens_json_appears_in_the_css():
    tokens = json.loads(TOKENS_JSON.read_text(encoding="utf-8"))
    css = TOKENS_CSS.read_text(encoding="utf-8").upper()
    missing = sorted(k for k, v in tokens["colors"].items() if v.upper() not in css)
    assert not missing, missing


# ------------------------------------------------------------------ the generator itself, on a small input
def test_a_small_input_gives_the_fixed_property_names_and_blocks(tmp_path):
    result, produced = generate(tmp_path, MINI)
    assert result.returncode == 0, result.stderr
    light, media, attr = blocks(produced.decode("utf-8"))
    light_want, dark_want = expected_light_and_dark(MINI)
    assert dict(light).keys() == light_want.keys()
    assert all(same_value(dict(light)[k], v) for k, v in light_want.items())
    assert dict(media) == dark_want and dict(attr) == dark_want
    assert dict(light)["--typography-body-font-family"] == "system-ui, 'Segoe UI', sans-serif"
    assert dict(light)["--zeta"] == "#112233" and dict(media)["--zeta"] == "#EEDDCC"
    assert [n for n, _ in light] == sorted(n for n, _ in light)
    assert not re.search(r"\{\w+\.", produced.decode("utf-8")), (
        "a component reference must be written as var(), never left as {group.name}"
    )
    assert dict(light)["--components-panel-background-color"] == "var(--zeta)"
    assert dict(light)["--components-panel-rounded"] == "var(--rounded-sm)"
    assert dict(light)["--start-iu"] == "var(--ember-iu)" and dict(media)["--start-iu"] == "var(--ember-iu)"


def test_output_does_not_depend_on_the_order_of_keys_in_the_input(tmp_path):
    first = generate(tmp_path, MINI, "a/tokens.css")[1]
    reordered = json.loads(json.dumps(MINI))
    reordered["colors"] = dict(reversed(list(MINI["colors"].items())))
    reordered["relief"] = dict(reversed(list(MINI["relief"].items())))
    reordered = dict(reversed(list(reordered.items())))
    second = generate(tmp_path, reordered, "b/tokens.css")[1]
    assert first is not None and first == second


def test_generating_twice_gives_the_same_bytes(tmp_path):
    a = generate(tmp_path, None, "a/tokens.css")[1]
    b = generate(tmp_path, None, "b/tokens.css")[1]
    assert a is not None and a == b


def test_a_changed_token_changes_the_output(tmp_path):
    # A generator that ignores its input cannot pass this.
    changed = json.loads(json.dumps(MINI))
    changed["colors"]["zeta"] = "#0A0B0C"
    a = generate(tmp_path, MINI, "a/tokens.css")[1]
    b = generate(tmp_path, changed, "b/tokens.css")[1]
    assert a is not None and b is not None and a != b and b"#0A0B0C" in b


def test_a_missing_token_file_is_an_error_and_writes_nothing(tmp_path):
    assert SCRIPT.is_file(), "scripts/gen_tokens.py is missing"
    result = run("--tokens", tmp_path / "nope.json", "--out", tmp_path / "out.css")
    assert result.returncode != 0 and not (tmp_path / "out.css").exists()
    assert "Traceback" not in result.stderr, "a missing input must be a clean error, not a crash"


def test_a_malformed_token_file_is_an_error_and_writes_nothing(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert SCRIPT.is_file(), "scripts/gen_tokens.py is missing"
    result = run("--tokens", bad, "--out", tmp_path / "out.css")
    assert result.returncode != 0 and not (tmp_path / "out.css").exists()


# ------------------------------------------------------------------ standard library only
def test_the_script_imports_nothing_outside_the_standard_library():
    tree = ast.parse(SCRIPT.read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            imported.add(node.module.split(".")[0])
    assert imported, "the script imports nothing: is it the right file?"
    assert imported <= set(sys.stdlib_module_names), sorted(imported - set(sys.stdlib_module_names))


# ------------------------------------------------------------------ no hard-coded colour next to the tokens
def hard_coded(folder, colours, skip):
    found = []
    for path in sorted(pathlib.Path(folder).rglob("*")):
        if path.is_file() and path.name not in skip:
            for m in HEX.finditer(path.read_text(encoding="utf-8", errors="ignore")):
                if m.group(0).upper() in colours:
                    found.append((path.name, m.group(0)))
    return found


def test_the_scan_finds_a_hard_coded_token_colour_and_ignores_the_token_file_and_other_colours(tmp_path):
    (tmp_path / "tokens.css").write_text("--a: #112233;")
    (tmp_path / "app.css").write_text("a { color: #112233; } b { color: #ABCDEF; }")
    assert hard_coded(tmp_path, {"#112233"}, {"tokens.css"}) == [("app.css", "#112233")]
    assert hard_coded(tmp_path, {"#999999"}, {"tokens.css"}) == []


def test_no_other_file_in_the_css_folder_hard_codes_a_token_colour():
    tokens = json.loads(TOKENS_JSON.read_text(encoding="utf-8"))
    assert TOKENS_CSS.is_file(), "css/tokens.css is missing, so there is nothing to compare with"
    colours = {v.upper() for v in tokens["colors"].values()}
    assert hard_coded(CSS_DIR, colours, {"tokens.css"}) == []
