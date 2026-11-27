"""Slice r-split: page parts, each in its own file under web/static/modules/. Written by the tester; the builder never edits tests/.

What the builder must implement:
    GET /page-modules.js   text/javascript; one line `import "/static/modules/<file>";` per `.js` file of the modules folder
                           (`create_app(..., page_modules_dir=<folder>)`, default src/intendora/web/static/modules), in file-name
                           order, leaving out names that start with an underscore and every file that is not `.js`; with none, an
                           empty module (no import line). Served under the same content-security policy as every response.
    index.html             one `<div id="modules"></div>` and one `<script type="module" src="/page-modules.js"></script>`; still no
                           inline script, style or handler (the three existing shell guards were moved from one script to two).
    page.js                listens for the window event `intendora:refetch` (the behaviour is a browser matter; here by text)
    static/modules/README.md   two lines; no `.js` file ships in the folder yet
"""

import re

import pytest
from support_2d import CLOCK_MON, open_loaded

from conftest import ROOT

SRC_MODULES = ROOT / "src" / "intendora" / "web" / "static" / "modules"


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


def imports(text):
    return re.findall(r"""import\s+["']([^"']+)["']\s*;""", text)


def test_the_loader_imports_each_js_file_in_file_name_order_and_leaves_out_the_rest(client, store, tmp_path):
    folder = tmp_path / "mods"
    folder.mkdir()
    for name in ("b_two.js", "a_one.js", "_off.js", "c_style.css", "README.md", "d_three.mjs"):
        (folder / name).write_text("// x\n", encoding="utf-8")
    r = client(store, page_modules_dir=folder, clock=CLOCK_MON).get("/page-modules.js")
    assert r.status_code == 200 and "text/javascript" in r.headers["content-type"], r.headers
    assert imports(r.text) == ["/static/modules/a_one.js", "/static/modules/b_two.js"], r.text
    assert "_off" not in r.text and "c_style" not in r.text and "README" not in r.text and "d_three" not in r.text


def test_with_no_module_the_answer_is_an_empty_module_not_an_error(
    client, store, tmp_path
):  # the twin of the list above
    folder = tmp_path / "none"
    folder.mkdir()
    (folder / "README.md").write_text("two\nlines\n", encoding="utf-8")
    r = client(store, page_modules_dir=folder).get("/page-modules.js")
    assert r.status_code == 200 and "text/javascript" in r.headers["content-type"], r.text
    assert imports(r.text) == [] and "import" not in r.text, r.text


def test_the_default_folder_ships_only_slice_named_scripts_and_a_readme_of_two_lines():
    assert SRC_MODULES.is_dir(), f"{SRC_MODULES} does not exist yet"
    stray = [p.name for p in SRC_MODULES.glob("*.js") if not re.fullmatch(r"[a-z][a-z0-9_]*_[0-9]+[a-z]*\.js", p.name)]
    assert stray == [], f"a page part is one file named <name>_<slice>.js: {stray}"  # r-split shipped none; each slice adds its own
    lines = [ln for ln in (SRC_MODULES / "README.md").read_text(encoding="utf-8").splitlines() if ln.strip()]
    assert len(lines) == 2, lines


def test_the_default_answer_lists_whatever_the_real_folder_holds(client, store):
    r = client(store).get("/page-modules.js")
    assert r.status_code == 200 and "text/javascript" in r.headers["content-type"], r.text
    assert imports(r.text) == [f"/static/modules/{p.name}" for p in sorted(SRC_MODULES.glob("[!_]*.js"))]


def test_the_page_modules_answer_carries_the_same_policy_as_every_response(client, store, tmp_path):
    r = client(store).get("/page-modules.js")
    shell = client(store).get("/")
    assert r.status_code == 200
    assert r.headers["content-security-policy"] == shell.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "unsafe-inline" not in r.headers["content-security-policy"]


def test_a_module_file_is_served_from_the_static_mount(client, store):  # GUARD: the import lines resolve to a real file
    assert client(store).get("/static/page.js").status_code == 200
    assert client(store).get("/static/modules/no_such_module.js").status_code == 404


def test_the_shell_holds_the_modules_container_and_the_module_script(client, store):
    html = client(store).get("/").text
    assert len(re.findall(r"""\bid\s*=\s*["']modules["']""", html)) == 1, html
    tags = re.findall(r"<script\b[^>]*>", html, flags=re.I)
    assert len(tags) == 2, tags
    assert re.search(r"""\bsrc\s*=\s*["']/page-modules\.js["']""", tags[1]) and re.search(
        r"""\btype\s*=\s*["']module["']""", tags[1]
    )
    assert re.search(r"""\bsrc\s*=\s*["']/static/page\.js["']""", tags[0])


def test_the_shell_is_still_free_of_inline_code_and_the_grid_is_still_there(client, store):  # GUARD, the 3f twin
    html = client(store).get("/").text
    assert re.findall(r"<script\b[^>]*>(.*?)</script\s*>", html, flags=re.I | re.S) == ["", ""]
    assert not re.search(r"<style\b", html, flags=re.I)
    assert not re.search(r"<[^>]*\sstyle\s*=", html, flags=re.I)
    assert not re.search(r"<[^>]*\son[a-z]+\s*=", html, flags=re.I)
    for i in ("grid", "err", "toggle", "crumbs", "notice", "agent-work", "empty-state"):
        assert re.search(r"""\bid\s*=\s*["']""" + i + r"""["']""", html), i


def test_the_page_script_listens_for_the_refetch_event(client, store):
    js = client(store).get("/static/page.js").text
    assert "intendora:refetch" in js and "addEventListener" in js


def test_the_page_script_still_names_its_old_endpoints(client, store):  # GUARD, the twin of the refetch check
    js = client(store).get("/static/page.js").text
    assert "/api/day" in js and "/api/grid" in js
