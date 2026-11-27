"""Slice 2m, what the plain page must do about findings 1 and 2, checked on the Mac without a browser. Written by the tester; the builder
never edits tests/. By TEXT, which is the last resort the brief allows: the behaviour itself is in tests/browser/*_2m.py (gaming PC).

    finding 1: no assignment of `view` (the grid whose id goes out as `?centre=`) depends on the breadcrumb.
    finding 2: the function that applies a write's answer reads the answer's `day` and compares it with `pageDay`, the day of the last full read.
    GUARDS (pass today): the patch is still applied only when `base_seq` is the page's own `seq`, and `centreQuery` still exists.
"""

import pathlib
import re

import pytest

PAGE_JS = pathlib.Path(__file__).resolve().parents[2] / "src" / "intendora" / "web" / "static" / "page.js"


@pytest.fixture(scope="module")
def js():
    return PAGE_JS.read_text(encoding="utf-8")


def function_body(js, name):
    m = re.search(r"(?:async\s+)?function\s+" + re.escape(name) + r"\s*\(", js)
    assert m, f"page.js has no function {name}"
    rest = js[m.end():]
    nxt = re.search(r"\n(?:async\s+)?function\s|\nconst\s|\nlet\s|\ndocument\.", rest)
    return rest[: nxt.start()] if nxt else rest


def test_the_breadcrumbs_length_decides_nothing_about_the_centre_that_is_sent(js):
    assignments = re.findall(r"\bview\s*=[^=][^;\n]*", js)
    assert assignments, "page.js no longer assigns `view`: this check lost its subject"
    assert not [a for a in assignments if "breadcrumb" in a or ".length" in a], assignments


def test_the_page_still_sends_the_centre_with_every_read_and_write_it_names(js):  # GUARD
    assert "function centreQuery" in js and js.count("centreQuery(") >= 3  # its definition, loadDay and post


def test_a_write_answer_is_checked_against_the_day_of_the_last_full_read(js):
    body = function_body(js, "applyPatch")
    assert re.search(r"\bout\.day\b", body), "applyPatch does not read the answer's `day`"
    assert re.search(r"\bpageDay\b", body), "applyPatch does not compare it with the day of the last read"


def test_the_patch_is_still_applied_only_on_the_pages_own_seq(js):  # GUARD
    assert re.search(r"base_seq\s*===\s*pageSeq", function_body(js, "applyPatch"))
