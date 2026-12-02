"""Guard: every signal one part of the page sends to another has a part that answers it.

A page event is sent with `new CustomEvent("<name>"` or `new Event("<name>"`. If nothing under `static/` calls `addEventListener("<name>"`, the signal goes nowhere: a key that
looks alive does nothing (a dead Undo, a placed idea that no screen hears). This reads the page's own source and needs no browser.

Report-only until the strict switch is turned on: with INTENDORA_GUARDS_STRICT unset a finding is an expected failure listing every offender (shown by `pytest -rx`); with
INTENDORA_GUARDS_STRICT=1 it fails with the same list.

The scanner is tested first on small invented trees (a signal with no listener must be named; one with a listener, in any quote style or file, must not), so a scanner that
names everything, or nothing, cannot pass.
"""

import os
import re
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "src" / "intendora" / "web" / "static"
STRICT = os.environ.get("INTENDORA_GUARDS_STRICT") == "1"
QUOTED = r"""\(\s*(["'`])([^"'`\n]+)\1"""
SENT = re.compile(r"new\s+(?:Custom)?Event" + QUOTED)
HEARD = re.compile(r"addEventListener" + QUOTED)


def code_only(text):
    """The source without comments (a listener named only in a comment answers nothing)."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//"))


def unanswered(sources):
    """`sources` is {path: text}. Returns [(event name, path that sends it)] for every event sent and never listened for anywhere."""
    heard = {m.group(2) for text in sources.values() for m in HEARD.finditer(code_only(text))}
    found = []
    for path, text in sorted(sources.items()):
        for m in SENT.finditer(code_only(text)):
            if m.group(2) not in heard and (m.group(2), path) not in found:
                found.append((m.group(2), path))
    return found


def read_static():
    return {str(p.relative_to(STATIC)): p.read_text(encoding="utf-8") for p in sorted(STATIC.rglob("*.js"))}


# ---- the scanner itself: must-refuse beside must-allow
def test_a_signal_nobody_listens_for_is_named_with_its_file():
    got = unanswered({"a.js": 'document.dispatchEvent(new CustomEvent("lonely", {detail: 1}));'})
    assert got == [("lonely", "a.js")]


def test_a_signal_with_a_listener_in_another_file_is_not_named():
    sources = {
        "a.js": 'document.dispatchEvent(new CustomEvent("heard"));',
        "b/c.js": 'document.addEventListener("heard", () => {});',
    }
    assert unanswered(sources) == []


@pytest.mark.parametrize("quote", ["'", '"', "`"])
def test_every_quote_style_counts_on_both_sides(quote):
    sources = {
        "a.js": f"window.dispatchEvent(new Event({quote}x:y{quote}));",
        "b.js": f"window.addEventListener({quote}x:y{quote}, f);",
    }
    assert unanswered(sources) == []
    assert unanswered({"a.js": sources["a.js"]}) == [("x:y", "a.js")]


def test_a_listener_only_in_a_comment_does_not_answer():
    sources = {
        "a.js": 'new CustomEvent("quiet");',
        "b.js": '// document.addEventListener("quiet", f)\n/* addEventListener("quiet", g) */',
    }
    assert unanswered(sources) == [("quiet", "a.js")]


def test_a_different_name_does_not_answer():
    assert unanswered({"a.js": 'new CustomEvent("one"); addEventListener("two", f);'}) == [("one", "a.js")]


# ---- the page's own source
def test_the_page_has_scripts_to_read():
    assert len(read_static()) > 20, "no scripts found under static/: the guard would pass over nothing"


def test_every_signal_the_page_sends_has_a_listener():
    offenders = unanswered(read_static())
    if not offenders:
        return
    lines = [f"{name!r} is sent by {path} and nothing under static/ listens for it" for name, path in offenders]
    report = f"{len(lines)} signal(s) with no listener:\n" + "\n".join(lines)
    if STRICT:
        pytest.fail(report, pytrace=False)
    pytest.xfail(report)
