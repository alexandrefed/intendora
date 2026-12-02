"""Slice 11b-1: helpers shared by the two sign-in test files. Written by the tester; the builder never edits tests/.

Everything here is invented: the GitHub account ids, the client id and secret, the signing key, the public name (`connector.example.org`)
and the device addresses. Nothing leaves the machine: the real `GitHubProvider` is built with these values and never asked to call GitHub;
where a signed-in token is needed, a `StaticTokenVerifier` stands in for the provider (`public_auth=`), as the step 11a trial's tests do.

Two ways to drive the app, both without a network:

    door_client(app, peer=..., ...)    a Starlette TestClient over `create_app(...)`, whose peer address is chosen, so the door's device
                                       rule (peer, then `X-Forwarded-For`) is exercised exactly as Tailscale Serve would exercise it
    serve_stand_in(store, tmp_path)    a COPY of the connector package plus one throwaway tool module, served live with
                                       `build_auth(store, public_auth=<stand-in>, owner_github_id=OWNER_ID)`: the FastMCP client can then
                                       speak to it as the owner, as another account, as no account, or with a private token

`PROBE_TOOLS` gives two tools to the copy: `peek` (reads) and `note` (writes through the operations' own door, so the writer check applies).
Both return the caller the wrapper worked out, which is how a test sees `via` and `connection`.
"""

import json
import logging

import httpx2 as httpx
from cryptography.fernet import Fernet
from fastmcp.server.auth.providers.jwt import StaticTokenVerifier
from starlette.testclient import TestClient
from support_connector_serve import INIT, MCP_HEADERS, serve_copy, tool_module
from support_record_and_patch import CLOCK_MON, ORIGIN

from conftest import mod

HOST = "connector.example.org"
BASE = f"https://{HOST}"
PERSON = "100.64.0.9"  # the one 100.x address the private-address scan allows
CONNECTOR = "198.51.100.20"  # a documentation address: the VPS is a device of its own
CONNECTOR6 = "fd7a:115c:a1e0::20"
STRANGER = "192.0.2.99"
DEVICE_RULE = "this_device_cannot_open_this_grid"
PRIVATE_RULE = "a_private_token_works_only_on_your_network"
OWNER_REFUSAL = "This connector belongs to one person."
OWNER_ID = "4242"
OTHER_ID = "999"
CHATGPT_REDIRECTS = (
    "https://chatgpt.com/connector_platform_oauth_redirect",
    "https://chatgpt.com/connector/oauth/abc",
)
SEVEN = (
    "INTENDORA_PUBLIC_BASE_URL",
    "INTENDORA_OWNER_GITHUB_ID",
    "INTENDORA_OAUTH_STATE_DIR",
    "INTENDORA_GITHUB_CLIENT_ID",
    "INTENDORA_GITHUB_CLIENT_SECRET",
    "INTENDORA_JWT_SIGNING_KEY",
    "INTENDORA_STORAGE_ENCRYPTION_KEY",
)
FAKE_CLIENT_ID = "fake-client-id-0001"
FAKE_CLIENT_SECRET = "fake-client-secret-DO-NOT-LEAK-7f3a"
FAKE_JWT_KEY = "fake-jwt-signing-key-DO-NOT-LEAK-" + "x" * 40
OWNER_TOKEN = "static-owner-token-DO-NOT-LEAK-aaa111"
OTHER_TOKEN = "static-other-token-DO-NOT-LEAK-bbb222"
NOSUB_TOKEN = "static-nosub-token-DO-NOT-LEAK-ccc333"
OWNER_CLIENT = "https://chatgpt.com/cimd/owner-client"
PLAIN_CLIENT = "plain-client-no-host"
UNKNOWN_PRIVATE = "itd_DO-NOT-LEAK-never-made-0000000000000000"


def sign_in_env(tmp_path, **override):
    """The seven settings, complete and invented. A key of `override` replaces that value (None removes the variable)."""
    env = {
        "INTENDORA_PUBLIC_BASE_URL": BASE,
        "INTENDORA_OWNER_GITHUB_ID": OWNER_ID,
        "INTENDORA_OAUTH_STATE_DIR": str(tmp_path / "oauth-state"),
        "INTENDORA_GITHUB_CLIENT_ID": FAKE_CLIENT_ID,
        "INTENDORA_GITHUB_CLIENT_SECRET": FAKE_CLIENT_SECRET,
        "INTENDORA_JWT_SIGNING_KEY": FAKE_JWT_KEY,
        "INTENDORA_STORAGE_ENCRYPTION_KEY": Fernet.generate_key().decode(),
    }
    env.update(override)
    return {k: v for k, v in env.items() if v is not None}


def put_env(monkeypatch, env):
    """The process environment holds exactly `env` of the seven settings (the others are removed)."""
    for name in SEVEN:
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)


def stand_in():
    """A signed-in token source: the owner (sub 4242 on a chatgpt.com client), another account (999), and one with no account."""
    return StaticTokenVerifier(
        tokens={
            OWNER_TOKEN: {"client_id": OWNER_CLIENT, "scopes": [], "sub": OWNER_ID},
            OTHER_TOKEN: {"client_id": OWNER_CLIENT, "scopes": [], "sub": OTHER_ID},
            NOSUB_TOKEN: {"client_id": OWNER_CLIENT, "scopes": []},
        }
    )


def door_app(store, **kw):
    """The real app. Defaults: the gate on, this machine plus PERSON, CONNECTOR as the connector device, HOST as the public name."""
    kw.setdefault("clock", CLOCK_MON)
    kw.setdefault("allowed_origins", [ORIGIN])
    kw.setdefault("person_devices", (PERSON,))
    kw.setdefault("connector_devices", (CONNECTOR, CONNECTOR6))
    kw.setdefault("public_hosts", (HOST,))
    kw.setdefault("local_peers", ("127.0.0.1", "::1"))
    return mod("web.app").create_app(store, **kw)


def door_client(app, peer="127.0.0.1"):
    """A TestClient (use it in a `with`: the connector's lifespan runs) whose connection comes from `peer`. Redirects are not followed."""
    return TestClient(app, base_url="http://127.0.0.1", client=(peer, 50000), follow_redirects=False)


def rule_of(response):
    try:
        return response.json()["error"]["rule"]
    except (ValueError, KeyError, TypeError):
        return None  # HTML, JavaScript, an OAuth body or a success


def via(device, host=None, **more):
    """Headers of a request that Serve forwarded from `device`, for `host` (None keeps the loopback Host)."""
    headers = {"X-Forwarded-For": device, **more}
    if host is not None:
        headers["Host"] = host
    return headers


def mcp_headers(token=None, **more):
    sent = {**MCP_HEADERS, **more}
    if token is not None:
        sent["Authorization"] = f"Bearer {token}"
    return sent


def initialize(client, token=None, **more):
    return client.post("/mcp", json=INIT, headers=mcp_headers(token, **more))


def connections(store):
    """Every Connection node's properties, oldest first."""
    rows = store.query("MATCH (c:Connection) RETURN properties(c) AS props ORDER BY c.created_at, c.id")
    return [r["props"] for r in rows]


def oauth_connections(store):
    return [c for c in connections(store) if c.get("kind") == "oauth"]


# ---------------------------------------------------------------- the stand-in connector, served live
PROBE_TOOLS = tool_module(("peek", "CALLER", False), ("note", "CALLER", True))


def serve_stand_in(store, tmp_path, public=None, owner=OWNER_ID):
    """The connector package copied, with `peek` and `note` added, served with the stand-in sign-in. Returns `(live, name)`."""
    auth = mod("mcp.auth").build_auth(store, env={}, public_auth=public or stand_in(), owner_github_id=owner)
    return serve_copy(store, tmp_path, {"probe_11b1.py": PROBE_TOOLS}, auth=auth)


def raw_get(live, path, headers=None):
    with httpx.Client(base_url=live.url, timeout=20, follow_redirects=False) as client:
        return client.get(path, headers=headers or {})


# ---------------------------------------------------------------- logs
class InfoLogs:
    """Every log record at INFO and above, from every logger, as one string (the trial's `info_logs`)."""

    def __init__(self):
        self.records = []
        outer = self

        class Handler(logging.Handler):
            def emit(self, record):
                outer.records.append(record)

        self.handler = Handler(level=logging.INFO)
        self.attached = []

    def start(self):
        root = logging.getLogger()
        self.old = root.level
        root.addHandler(self.handler)
        root.setLevel(logging.INFO)
        for name in list(logging.root.manager.loggerDict):
            logger = logging.getLogger(name)
            if not isinstance(logger, logging.PlaceHolder) and not logger.propagate:
                logger.addHandler(self.handler)
                self.attached.append(logger)
        return self

    def stop(self):
        root = logging.getLogger()
        root.removeHandler(self.handler)
        root.setLevel(self.old)
        for logger in self.attached:
            logger.removeHandler(self.handler)

    def text(self):
        return "\n".join(f"{r.getMessage()} {r.args or ''} {r.exc_text or ''}" for r in self.records)


def body_of(response):
    """Everything a response shows: its status line headers and its body, as text."""
    return json.dumps(dict(response.headers)) + response.text
