"""Slice r-split: the page-module loader. Written by the tester; the builder never edits tests/.

What the loader does (`GET /page-modules.js`, `create_app(..., page_modules_dir=<folder>)`): text/javascript; one line `import "/static/modules/<file>";`
per `.js` file of the folder, in file-name order, leaving out names that start with an underscore and every file that is not `.js`; with none, or when
the folder does not exist, an empty module (no import line); served under the same content-security policy as every response.
What stays here is the loader on folders of its own. The checks of the real folder (`static/modules/`) and of the old page's `index.html` and `page.js`
retired with those files; the copy of this file as it was is in `_retired-20261129/`. The shell no longer loads this module: the route stays until a later tidy.
"""

import re

import pytest
from support_record_and_patch import CLOCK_MON, open_loaded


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


def test_a_folder_that_does_not_exist_answers_an_empty_module_not_an_error(
    client, store, tmp_path
):  # the twin once the real folder is gone
    r = client(store, page_modules_dir=tmp_path / "gone").get("/page-modules.js")
    assert r.status_code == 200 and "text/javascript" in r.headers["content-type"], (r.status_code, r.text)
    assert imports(r.text) == [] and "import" not in r.text, r.text


MODULE_NAME = re.compile(r"[a-z][a-z0-9]*_[0-9]+[a-z]+[0-9]*\.js")


@pytest.mark.parametrize(
    ("name", "ok"),
    [
        ("draftblock_12b4.js", True),
        ("grid_12a2.js", True),
        ("modal_7a1.js", True),
        ("split_13d2.js", True),
        ("rail_7b.js", True),
        ("draftblock.js", False),
        ("Draft_12b4.js", False),
        ("draftblock_12.js", False),
        ("draftblock_12b4.css", False),
        ("draftblock_12b4.mjs", False),
    ],
)
def test_the_module_name_pattern_takes_node_ids_with_a_trailing_number(name, ok):
    assert bool(MODULE_NAME.fullmatch(name)) is ok, name


def test_the_page_modules_answer_carries_the_same_policy_as_every_response(client, store, tmp_path):  # noqa: ARG001
    r = client(store).get("/page-modules.js")
    shell = client(store).get("/")
    assert r.status_code == 200
    assert r.headers["content-security-policy"] == shell.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "unsafe-inline" not in r.headers["content-security-policy"]
