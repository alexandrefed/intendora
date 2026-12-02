"""Helpers for the checks of the slice 2 review follow-ups (test_guide_followups_*.py).

`in_order_once(text, *parts)`   like support_guide.in_order, and each part is on the screen exactly once (a line printed twice fails).
`after_page(text)`              the screen from the "Page:" line on: what `start` printed, the guide's own questions left out.
`first_local_run(w, app)`       the whole path L for one app with Return at every consent; returns the terminal and the served port,
                                with the screen quiet (every line that will be printed is printed).
`find_constant(fragment)`       the name of the one constant of guide_words whose text holds `fragment` (None when there is none).
`stopped_is_true(w, t)`         the truth rule of finding 5: when share.json exists on exit, the screen never says STOPPED and names
                                share.json in the "What Intendora changed" block.
"""

import re

from support_guide import in_order, squash, word
from support_guide_first_run import consent, go, page_port

NOT_WRITTEN_FRAGMENT = "does not write this file"
OLD_CONNECT_LINE = "To connect an AI, run `intendora connect"
LOCAL_MENU = {"cursor": "APP_CURSOR", "claude-desktop": "APP_CLAUDE_DESKTOP", "claude-code": "APP_CLAUDE_CODE"}


def in_order_once(text, *parts):
    flat = squash(text)
    for part in parts:
        count = flat.count(squash(part))
        assert count == 1, f"{squash(part)[:120]!r} is on the screen {count} times, not once\n--- output ---\n{flat}"
    return in_order(text, *parts)


def after_page(text):
    at = text.find("Page: http")
    assert at >= 0, f"no Page line:\n{text}"
    return text[at:]


def first_local_run(w, app):
    t = w.terminal()
    go(t, "PLACE_HERE", LOCAL_MENU[app])
    if app == "claude-code":
        t.asked(word("CC_CONSENT"))
    else:
        consent(t, app, existing=False)
    t.send("")
    port = page_port(t)
    label = {"cursor": "Cursor", "claude-desktop": "Claude Desktop", "claude-code": "Claude Code"}[app]
    t.asked(word("NOW_SEND", app=label))
    t.drain()
    return t, port, label


def find_constant(fragment):
    import importlib

    module = importlib.import_module("intendora.guide_words")
    for name in dir(module):
        value = getattr(module, name)
        if isinstance(value, str) and fragment in value:
            return name
    return None


def stopped_is_true(w, t):
    """Finding 5's rule: a stop never says "Nothing was changed" while a file of this run is on disk."""
    flat = squash(t.text)
    share = w.data / "share.json"
    if not share.exists():
        return True
    assert squash(word("STOPPED")) not in flat, f"STOPPED said while {share} exists:\n{t.text}"
    assert in_order(t.text, word("CHANGED_HEAD"), word("CHANGED_SHARE", path=str(share)))
    return True


ESCAPES = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def lines_after(text, marker):
    """The lines printed after the last `marker` (squashed). Not counted: blank lines, bare terminal escapes, and the one-second-later
    complaint of the browser opener (`osascript: command not found`: the child's PATH is only the stubs, so no browser can open)."""
    flat = text.replace("\r", "")
    at = flat.rfind(marker)
    assert at >= 0, f"not on the screen: {marker!r}\n{flat}"
    lines = [squash(ESCAPES.sub("", line)) for line in flat[at + len(marker) :].splitlines()]
    return [line for line in lines if line and "osascript" not in line]


def control_c_count(text):
    return len(re.findall(r"Control-C", after_page(text)))
