"""The ring check (question 4.10) draws its eight places from the shared place-name list, not from a private copy.
Written by the tester; the builder never edits tests/. The source check runs anywhere; the page check is BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  uv run pytest -q tests/browser/test_ring_check_shared_names_page.py   (and with INTENDORA_BROWSER=1 and `--group browser` for the page check)

The fault: `js/ring_check.js` keeps its own `const NAMES = {1: "Top left", ...}` while `js/sitting_b.js` exports the one list that `sitting_c1.js` and `keep.js` import since the clean-up.
Pinned (source reading, like tests/unit/test_css_vars_defined.py): ring_check.js holds no place name of its own and imports `NAMES` from a module that exports it; the list is defined once in the whole static tree.
Pinned (page): the ring screen still shows the same eight names, in order, on `Add one`. Nothing else in tests/ pins these visible names (tests/browser/test_ring_check_add_one_page.py reaches the places by
`data-place` only), so the page check is here; it is green today and must stay green: it keeps a change from dropping or renaming a name while sharing the list.
"""

import pathlib
import re

import pytest
import support_setup_app
from support_setup_app import BROWSER
from test_ring_check_add_one_page import WEEK_LATER, open_ring_check, ring_check_due, tile

service = support_setup_app.service  # the fixtures, by name
pages = support_setup_app.pages

JS = pathlib.Path(__file__).resolve().parent.parent.parent / "src" / "intendora" / "web" / "static" / "js"
NAMES = ["Top left", "Top", "Top right", "Right", "Bottom right", "Bottom", "Bottom left", "Left"]
IMPORT = re.compile(r"""import\s*\{([^}]*)\}\s*from\s*["']([^"']+)["']""")


def test_ring_check_holds_no_place_name_of_its_own():
    text = (JS / "ring_check.js").read_text()
    assert '"Top left"' not in text and "'Top left'" not in text, (
        "ring_check.js still carries a private place-name table"
    )
    assert not re.search(r"(?:const|let|var)\s+NAMES\b", text), "ring_check.js still defines its own NAMES"


def test_ring_check_imports_the_shared_list_which_is_defined_once():
    text = (JS / "ring_check.js").read_text()
    wanted = [path for body, path in IMPORT.findall(text) if re.search(r"\bNAMES\b", body)]
    assert len(wanted) == 1, "ring_check.js does not import NAMES from a shared module"
    shared = (JS / wanted[0]).resolve()
    assert shared.is_file() and re.search(r"export\s+const\s+NAMES\b[^\n]*Top left", shared.read_text()), shared
    owners = [p.name for p in JS.parent.rglob("*.js") if "Top left" in p.read_text()]
    assert owners == [shared.name], f"the place names must be defined in exactly one file, found {owners}"


@pytest.mark.browser
@BROWSER
def test_the_ring_screen_still_shows_the_same_eight_names_in_order(service, pages):
    url, _store, _ = service(ring_check_due, now=WEEK_LATER)
    p = pages(url)
    open_ring_check(p)
    p.tap(tile(p, "Add one"))
    places = p.q("4.10").locator("[data-place]")
    p.expect(places).to_have_count(8)
    assert [places.nth(i).inner_text().strip() for i in range(8)] == NAMES
