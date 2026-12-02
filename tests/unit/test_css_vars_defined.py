"""Every var(--name) the page's CSS and JS use must be defined somewhere the page loads.

An undefined custom property fails silently (the declaration is dropped), so no other test notices when a token is renamed
or removed (the review of step 6: five queued branches still used --pit-line, which step 6d removes).

Defined means one of:
  * a declaration `--name:` in any stylesheet under src/intendora/web/static (tokens.css, app.css, features/*.css, ...);
  * a name the page's own JS sets: element.style.setProperty("--name", ...) or any string literal "--name" it passes to a helper (square.js's put), or `--name:` inside a style string it writes
    (a name built with ${...} defines every name that starts with the part before it).
A var(--name, fallback) is still checked for its name: the fallback does not make an undefined name acceptable.
On failure each undefined name is listed with its file and line.
"""

import pathlib
import re

STATIC = pathlib.Path(__file__).resolve().parent.parent.parent / "src" / "intendora" / "web" / "static"
FILES = sorted(p for p in STATIC.rglob("*") if p.suffix in (".css", ".js") and p.is_file())

USE = re.compile(r"var\(\s*(--[\w-]+)")
DECLARED = re.compile(r"(?<![\w-])(--[\w-]+)\s*:")
# a name the JS writes as a string literal: setProperty("--x", ...), or through a helper such as put("--x", ...)
JS_SET = re.compile(r"[\"'`](--[\w-]*)(\$\{)?[^\"'`]*[\"'`]")
JS_DYNAMIC = re.compile(r"[\"'`](--[\w-]*)\$\{[^}]*\}[\w-]*\s*:")


def strip_comments(text, suffix):
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    if suffix == ".js":
        text = re.sub(r"(?m)(?<![:\"'`\\])//.*$", "", text)
    return text


def scan(files):
    """(uses as [(name, path, line)], exact defined names, defined prefixes)."""
    uses, defined, prefixes = [], set(), set()
    for path in files:
        text = strip_comments(path.read_text(encoding="utf-8"), path.suffix)
        for m in USE.finditer(text):
            uses.append((m.group(1), path, text.count("\n", 0, m.start()) + 1))
        if path.suffix == ".css":
            defined |= {m.group(1) for m in DECLARED.finditer(text)}
        else:
            defined |= {m.group(1) for m in DECLARED.finditer(text)}
            for m in JS_SET.finditer(text):
                (prefixes if m.group(2) else defined).add(m.group(1))
            prefixes |= {m.group(1) for m in JS_DYNAMIC.finditer(text)}
    return uses, defined, prefixes


def undefined(files):
    uses, defined, prefixes = scan(files)
    return [
        (name, path, line)
        for name, path, line in uses
        if name not in defined and not any(name.startswith(p) for p in prefixes if p != "--")
    ]


def test_the_scan_sees_the_page_files():
    names = {p.name for p in FILES}
    assert {"tokens.css", "app.css", "square.js"} <= names, names
    assert any(p.parent.name == "features" and p.suffix == ".css" for p in FILES)


def test_every_var_used_by_the_page_is_defined():
    missing = undefined(FILES)
    assert not missing, "undefined custom properties:\n" + "\n".join(
        f"  {name}  {path.relative_to(STATIC)}:{line}" for name, path, line in missing
    )


def test_the_scan_refuses_an_undefined_name_even_with_a_fallback_and_allows_defined_ones(tmp_path):
    (tmp_path / "tokens.css").write_text(":root { --a: 1px; }")
    (tmp_path / "x.css").write_text(
        "p { margin: var(--a); }\n/* var(--in-comment) */\nq { top: var(--pit-line, 2px); }\n"
        "r { left: var(--set-by-js); width: var(--tile-3); }"
    )
    (tmp_path / "x.js").write_text(
        "el.style.setProperty('--set-by-js', '1px');\nel.style.cssText = `--tile-${n}: 4px`;\n// var(--also-comment)\n"
    )
    files = sorted(tmp_path.iterdir())
    assert [(n, p.name, line) for n, p, line in undefined(files)] == [("--pit-line", "x.css", 3)]


def test_a_removed_token_is_caught_in_a_copy_of_a_real_file(tmp_path):
    real = (STATIC / "css" / "app.css").read_text(encoding="utf-8")
    copy = tmp_path / "css"
    copy.mkdir()
    (copy / "app.css").write_text(real + "\n.scratch { border-color: var(--pit-line); }\n")
    others = [p for p in FILES if p.name != "app.css"]
    found = [n for n, _, _ in undefined(others + [copy / "app.css"])]
    assert found == ["--pit-line"], found
