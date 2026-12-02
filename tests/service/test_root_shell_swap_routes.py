"""The shell takes `/`: what the service answers at the root, in every mode, once the old page has retired.
Written by the tester; the builder never edits tests/.

Contract fixed here (derived from the swap plan; the looks and wording are not asked of anyone):
  * `GET /` answers the shell: 200 text/html, exactly ONE `<script type="application/json" id="day">` whose JSON is what `GET /api/day` answers,
    and `/static/js/main.js`. It has none of the old page: no `/static/page.js`, no `/page-modules.js`, no `id="grid"`.
  * `GET /app` keeps answering the very same text (one handler at two paths, not a redirect, for now).
  * The title is `Intendora` by default and the escaped label when one is given; the page still has exactly two `<script` tags.
  * A signed-in phone's `/` carries `<meta name="intendora-csrf">` with its own value; a phone with no session is sent to `/signin` from `/`
    (and `/api/day` is 401 for it); with `demo=True` the root carries `<meta name="intendora-demo" content="1">`, without it does not.
  * On a public host `/` is 404 `no_such_route` (only the connector's paths answer there).
  * The old page's files are no longer served (`/static/page.js`, `/static/page.css`, `/static/index.html`, `/static/modules/keep_12c.js`
    answer 404); the shell's own files are (`/static/js/main.js`, `/static/js/grid.js`). `/page-modules.js` still answers, with an empty
    module, until the later tidy retires its route.
  * The manifest's `start_url` is `/`, and `GET` of it is the shell. (`POST /demo/choose` answering 303 to `/` needs the running demo's own
    state, so it is pinned in `test_demo_entry.py`, which runs the real command.)
"""

import json
import re

import pytest
from starlette.testclient import TestClient
from support_public_sign_in import HOST as PUBLIC_HOST
from support_record_and_patch import CLOCK_MON, LOADED_AT
from test_phone_door import env, make, sign_in  # noqa: F401  (the phone world of the door's own tests)

from conftest import mod

JSON_BLOCK = re.compile(
    r'<script\b(?=[^>]*\btype="application/json")(?=[^>]*\bid="day")[^>]*>(.*?)</script\s*>', re.I | re.S
)
OLD_PAGE_FILES = ["page.js", "page.css", "index.html", "modules/keep_12c.js", "modules/connections_12a.js"]


def build(tmp_path, grid, **app):
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, grid, now=LOADED_AT)
    kw = {"clock": CLOCK_MON, **app}
    return store, mod("web.app").create_app(store, **kw)


@pytest.fixture
def client(tmp_path, demo):
    store, app = build(tmp_path, demo)
    with TestClient(app, base_url="http://localhost") as c:
        yield c
    store.close()


def embedded(html):
    found = JSON_BLOCK.findall(html)
    assert len(found) == 1, f'expected one <script type="application/json" id="day">, found {len(found)}'
    return json.loads(found[0])


def without_ok(body):
    return {k: v for k, v in body.items() if k != "ok"}


# ---------------------------------------------------------------- the root is the shell
def test_the_root_is_the_shell_with_the_day_embedded_and_the_main_script(client):
    r = client.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert without_ok(embedded(r.text)) == without_ok(client.get("/api/day").json())
    assert "/static/js/main.js" in r.text


def test_the_root_has_nothing_of_the_old_page(client):  # must-refuse, beside the allowed shell above
    text = client.get("/").text
    assert "/static/page.js" not in text and "/static/page.css" not in text
    assert "/page-modules.js" not in text
    assert 'id="grid"' not in text and 'id="empty-state"' not in text and 'id="modules"' not in text


def test_the_app_path_answers_the_same_text_as_the_root(client):
    assert client.get("/app").status_code == 200  # the twin: the old path still works
    assert client.get("/").text == client.get("/app").text


# ---------------------------------------------------------------- the title
def test_the_title_is_intendora_by_default(client):
    assert "<title>Intendora</title>" in client.get("/").text


def test_a_chosen_label_is_the_title_escaped_and_the_page_keeps_two_script_tags(tmp_path, demo):
    store, app = build(tmp_path, demo, label="<b>x</b> & co")
    try:
        with TestClient(app, base_url="http://localhost") as c:
            text = c.get("/").text
            assert "<title>&lt;b&gt;x&lt;/b&gt; &amp; co</title>" in text
            assert "<b>x</b>" not in text  # must-refuse: the label is never markup
            assert text.count("<script") == 2
            assert c.get("/app").text == text
    finally:
        store.close()


# ---------------------------------------------------------------- the phone
def test_a_signed_in_phones_root_carries_its_own_csrf_value(env):  # noqa: F811
    s = sign_in(env)
    other = sign_in(env, device="198.51.100.8")
    meta = '<meta name="intendora-csrf" content="{}">'
    page = env.req("GET", "/", cookie=s.cookie)
    assert page.status_code == 200 and "/static/js/main.js" in page.text and "/static/page.js" not in page.text
    assert meta.format(env.phones.csrf_for(s.token)) in page.text
    assert meta.format(env.phones.csrf_for(other.token)) not in page.text, "the value is the phone's own"
    local = env.req("GET", "/", way="local")
    assert local.status_code == 200 and "intendora-csrf" not in local.text  # twin: this computer carries none


def test_a_phone_with_no_session_is_sent_to_sign_in_from_the_root_and_refused_the_day(env):  # noqa: F811
    r = env.req("GET", "/")
    assert r.status_code == 303 and r.headers["location"] == "/signin"
    assert env.req("GET", "/api/day").status_code == 401
    s = sign_in(env)  # twin: with a session the root is served
    assert env.req("GET", "/", cookie=s.cookie).status_code == 200


# ---------------------------------------------------------------- the demo
def test_a_demo_service_marks_the_root_and_a_normal_one_does_not(tmp_path, demo):
    store, app = build(tmp_path, demo, demo=True)
    try:
        with TestClient(app, base_url="http://localhost") as c:
            assert '<meta name="intendora-demo" content="1">' in c.get("/").text
    finally:
        store.close()
    plain = tmp_path / "plain"
    plain.mkdir()
    store, app = build(plain, demo)
    try:
        with TestClient(app, base_url="http://localhost") as c:
            assert "intendora-demo" not in c.get("/").text
    finally:
        store.close()


# ---------------------------------------------------------------- the public host
def test_on_a_public_host_the_root_is_not_found_and_this_machine_still_has_it(tmp_path, demo):
    store, app = build(tmp_path, demo, public_hosts=(PUBLIC_HOST,))
    try:
        with TestClient(app, base_url="http://127.0.0.1", follow_redirects=False) as c:
            r = c.get("/", headers={"Host": PUBLIC_HOST})
            assert r.status_code == 404 and r.json()["error"]["rule"] == "no_such_route"
            here = c.get("/")
            assert here.status_code == 200 and "/static/js/main.js" in here.text  # twin: this machine
    finally:
        store.close()


# ---------------------------------------------------------------- the static files
@pytest.mark.parametrize("name", OLD_PAGE_FILES)
def test_the_old_pages_files_are_no_longer_served(client, name):
    assert client.get(f"/static/{name}").status_code == 404


@pytest.mark.parametrize("name", ["js/main.js", "js/grid.js"])
def test_the_shells_own_files_are_served(client, name):  # the twin of the retired files above
    r = client.get(f"/static/{name}")
    assert r.status_code == 200 and "javascript" in r.headers["content-type"]


def test_the_page_module_loader_still_answers_with_an_empty_module(client):
    r = client.get("/page-modules.js")
    assert r.status_code == 200 and "text/javascript" in r.headers["content-type"]
    assert not re.findall(r"""import\s+["']""", r.text), r.text


# ---------------------------------------------------------------- the manifest
def test_the_manifest_opens_the_root_and_the_root_is_the_shell(client):
    manifest = client.get("/manifest.webmanifest").json()
    assert manifest["start_url"] == "/" and manifest["scope"] == "/"
    opened = client.get(manifest["start_url"])
    assert opened.status_code == 200 and opened.text == client.get("/app").text
    assert len(JSON_BLOCK.findall(opened.text)) == 1
