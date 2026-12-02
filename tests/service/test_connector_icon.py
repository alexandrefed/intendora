"""The connector shows Intendora's logo in the AI app (Alexandre's ask, 1 Dec morning). Written by the lead.

The MCP answer to `initialize` names the server's icons (MCP 2025-11-25 `Implementation.icons`, FastMCP's `icons=`) and its `websiteUrl`, as
addresses under the public base: the app icon of decision 0008 as PNG 192 and 512, then the SVG. Clients that look for the domain's favicon find
one too. On the public route (the VPS, or the public host name) exactly these four files answer, to GET and HEAD only; every other file and page
stays refused (403 for the connector device, 404 under the public name), and a write to one of them is refused. Without a public base the server
names no icon, since an icon is an address the AI app must be able to reach.
"""

import json

import pytest
from support_connector_serve import make_store
from support_public_sign_in import (
    BASE,
    CONNECTOR,
    DEVICE_RULE,
    HOST,
    OWNER_ID,
    OWNER_TOKEN,
    door_app,
    door_client,
    initialize,
    put_env,
    rule_of,
    stand_in,
    via,
)

FILES = {
    "/favicon.ico": "image/png",
    "/static/icons/icon-192.png": "image/png",
    "/static/icons/icon-512.png": "image/png",
    "/static/icons/icon-tab.svg": "image/svg+xml",
}
OTHERS = ("/static/icons/icon-mono.svg", "/static/icons/apple-touch-icon.png", "/static/app.css", "/favicon.png")


def server_info(response):
    data = next(line[5:].strip() for line in response.text.splitlines() if line.startswith("data:"))
    return json.loads(data)["result"]["serverInfo"]


@pytest.fixture
def app_with(tmp_path, monkeypatch):
    made = []

    def make(env):
        put_env(monkeypatch, env)
        store = make_store(tmp_path / f"s{len(made)}")
        made.append(store)
        return door_app(store, public_auth=stand_in(), owner_github_id=OWNER_ID)

    yield make
    for store in made:
        store.close()


def test_initialize_names_the_logo_under_the_public_base_png_first(app_with):
    with door_client(app_with({"INTENDORA_PUBLIC_BASE_URL": BASE})) as c:
        r = initialize(c, OWNER_TOKEN, **via(CONNECTOR, HOST))
    assert r.status_code == 200, r.text[:200]
    info = server_info(r)
    icons = info.get("icons") or []
    assert [i["src"] for i in icons] == [  # must-match
        f"{BASE}/static/icons/icon-192.png",
        f"{BASE}/static/icons/icon-512.png",
        f"{BASE}/static/icons/icon-tab.svg",
    ]
    assert [i["mimeType"] for i in icons] == ["image/png", "image/png", "image/svg+xml"]
    assert [i["sizes"] for i in icons] == [["192x192"], ["512x512"], ["any"]]
    assert info.get("websiteUrl") == BASE


def test_without_a_public_base_no_icon_is_named(app_with):
    with door_client(app_with({})) as c:
        r = initialize(c, OWNER_TOKEN, **via(CONNECTOR, HOST))
    assert r.status_code == 200, r.text[:200]
    assert not server_info(r).get("icons")


@pytest.mark.parametrize(
    "headers", [via(CONNECTOR), via(CONNECTOR, HOST), {"Host": HOST}], ids=["vps", "vps-public-name", "public-name"]
)
def test_the_four_logo_files_answer_on_the_public_route_and_nothing_else_does(app_with, headers):
    with door_client(app_with({"INTENDORA_PUBLIC_BASE_URL": BASE})) as c:
        for path, kind in FILES.items():
            r = c.get(path, headers=headers)
            assert r.status_code == 200 and r.headers["content-type"].startswith(kind), (
                path,
                r.status_code,
            )  # must-match
            assert c.head(path, headers=headers).status_code == 200, path
        for path in OTHERS:
            r = c.get(path, headers=headers)
            assert r.status_code in (403, 404), (path, r.status_code)
            if headers == via(CONNECTOR):
                assert rule_of(r) == DEVICE_RULE, path
        assert c.post("/favicon.ico", json={}, headers=headers).status_code in (403, 404, 405)


def test_the_favicon_is_the_app_icon_for_the_person_too(app_with):
    with door_client(app_with({})) as c:
        r = c.get("/favicon.ico")
        icon = c.get("/static/icons/icon-192.png")
    assert r.status_code == 200 and r.content == icon.content
