"""fix-page-2, the static half. Written by the tester; the builder never edits tests/.

Derived: the Connected AIs list writes its dates in the page's own form (`en-GB`, as keep_12c.js does), pinned in the module's file; the browser half
is tests/browser/test_page_fixes_browser_fixpage2.py.
"""

from conftest import ROOT

STATIC = ROOT / "src" / "intendora" / "web" / "static" / "modules"


def test_the_connections_module_writes_its_dates_in_en_gb_and_not_in_the_browsers_own_locale():
    src = (STATIC / "connections_12a.js").read_text(encoding="utf-8")
    assert "en-GB" in src, "the list's dates are written the British way, like the rest of the page"
    assert "toLocaleString([]" not in src, "an empty locale list is the browser's own (American) form"


def test_the_keep_module_still_writes_its_long_dates_in_en_gb():  # must-allow twin: the form the list must now match
    assert "en-GB" in (STATIC / "keep_12c.js").read_text(encoding="utf-8")
