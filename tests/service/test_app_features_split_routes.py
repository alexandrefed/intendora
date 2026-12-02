"""Page split: the /app shell loads its features from a folder, so adding a feature adds files and edits nothing shared.
Written by the tester; the builder never edits tests/.

Contract pinned here (the builder makes it true):
    src/intendora/web/static/features/   one `<name>.js` per feature, and its `<name>.css` when it has one. Each `.js` exports
                                         `mount(app)`; mount order is file-name order. A name that starts with `_` is left out.
    GET /app-features.js     text/javascript: one import per `features/*.js` in file-name order (the path in each import is
                             `/static/features/<name>.js`) and an exported `mountAll(app)` that calls each one's `mount(app)`.
                             With no feature it is still a valid module (200, no import, `mountAll` still exported).
    GET /app-features.css    text/css: ONE stylesheet that joins every `features/*.css` in file-name order, each file's contents preceded by
                             a comment holding its file name; never an @import (serial requests would break the first-paint budget).
    Order                    where order matters the file name says it with a numeric prefix (`20-marked_ai.js`, `50-confirm.js`);
                             `50-b.js`, `20-a.js`, `c.js` mount as 20-a, 50-b, c.
    create_app(..., app_features_dir=<folder>)  where the two answers read from (default: the folder above); the name is the
                             tester's, derived from `page_modules_dir`.
    Headers                  the same as `/page-modules.js` gives (content-security-policy, nosniff, cache-control).
    static/app.html          styles: tokens.css, app.css and /app-features.css only; scripts: the JSON day block and main.js only.
    static/js/main.js        imports /app-features.js and no single feature file.
    Both routes are in the route golden and declared as phone routes (APP_PHONE_ROUTES or a route module's PHONE_ROUTES).
"""

import json
import re
import shutil
import subprocess

import pytest
from support_record_and_patch import CLOCK_MON, open_loaded

from conftest import ROOT, mod

STATIC = ROOT / "src" / "intendora" / "web" / "static"
FEATURES = STATIC / "features"
ROUTES = ("/app-features.js", "/app-features.css")


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


def feature_paths(text, ext):
    return re.findall(rf"""/static/features/([^"'\s;)]+\.{ext})""", text)


def made_folder(tmp_path, names):
    folder = tmp_path / "features"
    folder.mkdir()
    for name in names:
        stem = name.rsplit(".", 1)[0].replace("-", "_")
        if name.endswith(".js"):
            body = f'export function mount(app) {{ app.log.push("{name}"); }}\n'
        else:
            body = f".rule_{stem} {{ color: red; }}\n"
        (folder / name).write_text(body, encoding="utf-8")
    return folder


MIXED = (
    "50-b.js", "20-a.js", "c.js", "_skip.js", "20-a.css", "50-b.css", "c.css", "_skip.css", "README.md", "c.mjs", "d.txt",
)  # fmt: skip


# ------------------------------------------------------------------ the script answer
def test_the_script_imports_each_feature_in_file_name_order_and_leaves_out_the_rest(client, store, tmp_path):
    folder = made_folder(tmp_path, MIXED)
    r = client(store, app_features_dir=folder, clock=CLOCK_MON).get("/app-features.js")
    assert r.status_code == 200 and "text/javascript" in r.headers["content-type"], (r.status_code, r.headers)
    assert feature_paths(r.text, "js") == ["20-a.js", "50-b.js", "c.js"], r.text
    for left_out in ("_skip", "README", "c.mjs", "d.txt", ".css"):
        assert left_out not in r.text, left_out


def test_the_script_exports_mountAll_and_calls_mount_of_each(client, store, tmp_path):  # noqa: N802
    folder = made_folder(tmp_path, MIXED)
    text = client(store, app_features_dir=folder).get("/app-features.js").text
    assert re.search(r"\bexport\b[^;\n]*\bmountAll\b", text), text
    assert "mount" in text.replace("mountAll", ""), "the answer never calls a feature's mount"
    assert text.index("20-a.js") < text.index("50-b.js") < text.index("c.js")


def test_with_no_feature_the_script_is_an_empty_module_not_an_error(
    client, store, tmp_path
):  # the twin of the list above
    folder = made_folder(tmp_path, ("README.md", "_off.js", "x.css"))
    r = client(store, app_features_dir=folder).get("/app-features.js")
    assert r.status_code == 200 and "text/javascript" in r.headers["content-type"], r.text
    assert feature_paths(r.text, "js") == []
    assert re.search(r"\bexport\b[^;\n]*\bmountAll\b", r.text), (
        "an empty folder must still give a module that exports mountAll"
    )


def test_mountAll_mounts_in_file_name_order_where_a_numeric_prefix_says_so(client, store, tmp_path):  # noqa: N802
    """The answer is run for real: its imports are pointed at the temporary folder and `mountAll` is awaited."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    folder = made_folder(tmp_path, MIXED)
    text = client(store, app_features_dir=folder).get("/app-features.js").text
    text = text.replace("/static/features/", folder.as_uri() + "/")
    script = tmp_path / "run.mjs"
    script.write_text(
        text + "\nconst app = { log: [] };\nawait mountAll(app);\nconsole.log(JSON.stringify(app.log));\n",
        encoding="utf-8",
    )
    out = subprocess.run([node, str(script)], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    assert json.loads(out.stdout.strip().splitlines()[-1]) == ["20-a.js", "50-b.js", "c.js"], out.stdout


# ------------------------------------------------------------------ the style answer
def test_the_styles_are_one_sheet_that_joins_each_feature_css_in_file_name_order(client, store, tmp_path):
    folder = made_folder(tmp_path, MIXED)
    r = client(store, app_features_dir=folder, clock=CLOCK_MON).get("/app-features.css")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/css"), (r.status_code, r.headers)
    assert "@import" not in r.text, "a serial request per feature would break the first-paint budget"
    rules = [".rule_20_a", ".rule_50_b", ".rule_c"]
    assert all(rule in r.text for rule in rules), r.text
    assert [r.text.index(x) for x in rules] == sorted(r.text.index(x) for x in rules), (
        "the files are not joined in file-name order"
    )
    for name, rule in zip(
        ("20-a.css", "50-b.css", "c.css"), rules, strict=True
    ):  # each file's contents are preceded by a comment with its name
        assert re.search(rf"/\*[^*]*{re.escape(name)}[^*]*\*/\s*{re.escape(rule)}", r.text), (name, r.text)
    for left_out in ("_skip", "README", ".mjs", "d.txt", ".rule_c_mjs"):
        assert left_out not in r.text, left_out


def test_with_no_feature_css_the_styles_are_empty_and_ok(client, store, tmp_path):  # the twin of the list above
    folder = made_folder(tmp_path, ("only.js", "_off.css"))
    r = client(store, app_features_dir=folder).get("/app-features.css")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/css"), r.text
    assert "@import" not in r.text and ".rule_" not in r.text


# ------------------------------------------------------------------ headers and methods
@pytest.mark.parametrize("path", ROUTES)
def test_each_answer_carries_the_same_headers_as_the_page_modules_answer(client, store, path):
    c = client(store)
    mine, old, shell = c.get(path), c.get("/page-modules.js"), c.get("/")
    assert mine.status_code == 200, path
    assert mine.headers["content-security-policy"] == shell.headers["content-security-policy"]
    assert "unsafe-inline" not in mine.headers["content-security-policy"]
    assert mine.headers["x-content-type-options"] == "nosniff"
    assert mine.headers.get("cache-control") == old.headers.get("cache-control"), (mine.headers, old.headers)


@pytest.mark.parametrize("path", ROUTES)
def test_only_a_read_is_answered(client, store, path):
    c = client(store)
    assert c.get(path).status_code == 200  # the allowed twin
    assert c.post(path, json={}).status_code in (403, 404, 405), path
    assert c.delete(path).status_code in (403, 404, 405), path


def test_a_feature_file_is_served_from_the_static_mount(client, store):
    assert client(store).get("/static/features/no_such_feature.js").status_code == 404
    assert client(store).get("/static/js/main.js").status_code == 200


# ------------------------------------------------------------------ the real folder and the real shell
def test_the_default_folder_exists_and_the_default_answers_list_what_it_holds(client, store):
    assert FEATURES.is_dir(), f"{FEATURES} does not exist yet"
    js = sorted(p.name for p in FEATURES.glob("[!_]*.js"))
    css = sorted(p.name for p in FEATURES.glob("[!_]*.css"))
    assert js, "the features the shell had before main.js was split must be in the folder"
    c = client(store)
    assert feature_paths(c.get("/app-features.js").text, "js") == js
    sheet = c.get("/app-features.css").text
    assert "@import" not in sheet
    assert [sheet.index(name) for name in css] == sorted(sheet.index(name) for name in css), "joined out of order"
    for name in css:
        assert (FEATURES / name).read_text(encoding="utf-8").strip() in sheet, f"{name} is not in the joined sheet"


def test_each_real_feature_file_exports_mount_and_is_served(client, store):
    assert FEATURES.is_dir(), f"{FEATURES} does not exist yet"
    c = client(store)
    for p in sorted(FEATURES.glob("[!_]*.js")):
        assert re.fullmatch(r"(?:[0-9]+-)?[a-z][a-z0-9_]*\.js", p.name), (
            f"a feature is one lower-case file name, with a numeric prefix where order matters: {p.name}"
        )
        text = p.read_text(encoding="utf-8")
        assert re.search(
            r"export\s+(?:async\s+)?function\s+mount\b|export\s+(?:const|let)\s+mount\b|export\s*\{[^}]*\bmount\b", text
        ), f"{p.name} does not export mount"
        assert c.get(f"/static/features/{p.name}").status_code == 200


def test_the_shell_links_only_the_three_styles_and_loads_only_main_as_a_script(client, store):
    html = client(store).get("/app", headers={"accept": "text/html"}).text
    sheets = re.findall(r"""<link\b[^>]*\brel\s*=\s*["']stylesheet["'][^>]*>""", html, flags=re.I)
    hrefs = [re.search(r"""href\s*=\s*["']([^"']+)["']""", s).group(1) for s in sheets]
    assert hrefs == ["/static/css/tokens.css", "/static/css/app.css", "/app-features.css"], hrefs
    srcs = re.findall(r"""<script\b[^>]*\bsrc\s*=\s*["']([^"']+)["']""", html, flags=re.I)
    assert srcs == ["/static/js/main.js"], srcs
    assert not re.search(r"<style\b", html, flags=re.I)


def test_the_source_shell_is_the_same_in_the_file(store):  # noqa: ARG001
    text = (STATIC / "app.html").read_text(encoding="utf-8")
    assert "/app-features.css" in text
    assert "marked_ai.css" not in text, (
        "a feature's stylesheet is imported by /app-features.css, not linked by the shell"
    )


def test_main_imports_the_features_answer_and_no_single_feature_file():
    text = (STATIC / "js" / "main.js").read_text(encoding="utf-8")
    assert re.search(r"""["']/app-features\.js["']""", text), "main.js does not import /app-features.js"
    assert "mountAll" in text, "main.js never calls mountAll"
    assert not re.search(r"""["'][^"']*\bfeatures/""", text), "main.js names a features/ path"
    assert FEATURES.is_dir(), f"{FEATURES} does not exist yet"
    for p in FEATURES.glob("*.js"):
        assert not re.search(rf"""import[^;]*["'][^"']*/{re.escape(p.name)}["']""", text), f"main.js imports {p.name}"


# ------------------------------------------------------------------ the route lists
def test_both_answers_are_served_and_the_old_route_stays(client, store):
    c = client(store)
    for path in (*ROUTES, "/page-modules.js"):  # the last is the allowed twin: the old route stays
        assert c.get(path).status_code == 200, path


def test_both_answers_are_declared_phone_routes():
    reach = mod("web.phone_reach")
    routes, _operations = reach.collect("intendora.web.routes")
    declared = {*reach.APP_PHONE_ROUTES, *routes}
    for path in ROUTES:
        assert path in declared, f"{path} is not a declared phone route"
    assert {"/app", "/page-modules.js"} <= declared  # the allowed twin: what was declared stays


# ------------------------------------------------------------------ the offline worker (step 17b; checked once its worker is on main)
def test_the_offline_worker_lists_both_answers_and_every_feature_file(client, store):
    if not (STATIC / "sw.js").is_file():
        pytest.skip("the offline worker is not on main yet")
    r = client(store).get("/sw.js")
    assert r.status_code == 200, r.status_code
    listed = json.loads(re.search(r"const STATIC_FILES = (\[.*?\]);", r.text, flags=re.S).group(1))
    for path in ROUTES:
        assert path in listed, f"the worker does not keep {path} for offline: {listed}"
    assert "/static/js/main.js" in listed  # the allowed twin: what was kept stays
    assert FEATURES.is_dir(), f"{FEATURES} does not exist yet"
    for p in FEATURES.iterdir():
        if p.is_file():
            assert f"/static/features/{p.name}" in listed, p.name
    assert listed.index("/app-features.js") != listed.index("/app-features.css")


@pytest.mark.parametrize("path", ROUTES)
def test_the_worker_listed_answers_carry_the_headers_the_other_static_files_carry(client, store, path):
    if not (STATIC / "sw.js").is_file():
        pytest.skip("the offline worker is not on main yet")
    c = client(store)
    static = c.get("/static/js/main.js")
    mine = c.get(path)
    assert mine.status_code == 200
    assert mine.headers.get("cache-control") == static.headers.get("cache-control"), (mine.headers, static.headers)
