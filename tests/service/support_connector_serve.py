"""Slice m-split: helpers shared by the connector tests. Written by the tester; the builder never edits tests/.

Two ways to serve the connector, both on a free 127.0.0.1 port in a daemon thread (as the step 11a trial's `start_live`):

    live_app(store, **create_app_kw)        the real `intendora.web.app.create_app`, `/mcp` mounted inside it (the door, the day roll,
                                            the page and the connector in one app)
    serve_copy(store, tmp_path, files)      a COPY of the real package `src/intendora/mcp` loaded under another name, plus the module
                                            files given; `intendora.mcp.build_mcp(store, auth=build_auth(store), tools_package=<copy>)`
                                            then `http_app(path="/mcp")`. Nothing is ever written into src/. A refusal may be raised when
                                            the copy is built (a duplicate tool), so a test wraps the whole call.

`connect` makes a private token on the store (the token is generated; it is never printed). `McpClient` helpers speak MCP either with the
FastMCP client (`run_client`) or with raw HTTP (`raw_post`), whichever the check needs. Every secret-looking string here is invented.
"""

import asyncio
import importlib
import importlib.util
import json
import logging
import shutil
import socket
import sys
import threading
import time
from dataclasses import dataclass
from itertools import count

import httpx2 as httpx
import uvicorn
from support_record_and_patch import CLOCK_MON, NOW_MON, open_loaded

from conftest import ROOT, mod

REAL_MCP = ROOT / "src" / "intendora" / "mcp"
GUIDE_FILE = ROOT / "src" / "intendora" / "content" / "guide.md"
GUIDE_TITLE = "Read the Intendora method guide"
UNKNOWN_TOKEN = "itd_DO-NOT-LEAK-unknown-0000000000000000000000"
_ids = count()
MCP_HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}},
}


# ---------------------------------------------------------------- the store
def make_store(path, reads_why=None):
    """A loaded store with the constraints of every slice; `reads_why` None leaves `Settings.ai_reads_why` unset."""
    store = open_loaded(path)
    mod("schema").ensure(store)
    if reads_why is not None:
        set_ai_reads_why(store, reads_why)
    return store


def set_ai_reads_why(store, value):
    store.query("MATCH (s:Settings {key: 'settings'}) SET s.ai_reads_why = $v RETURN s.key AS k", {"v": value})


def connect(store, name="Walker", read_only=False):
    """A private-token connection made as the person on the page. Returns `(token, connection id)`."""
    made = mod("ops.connections").connect_ai(
        store, {"name": name, "read_only": read_only}, actor="person", via="web", now=NOW_MON
    )
    return made["result"]["token"], made["result"]["connection"]["id"]


def revoke(store, connection_id):
    mod("ops.connections").revoke_ai(store, {"connection_id": connection_id}, actor="person", via="web", now=NOW_MON)


def guide_body():
    """The guide as shipped, after its frontmatter's closing `---` line (read by path, not through the package under test)."""
    lines = GUIDE_FILE.read_text(encoding="utf-8").split("\n")
    assert lines[0] == "---"
    closing = lines.index("---", 1)
    return "\n".join(lines[closing + 1 :])


# ---------------------------------------------------------------- a live server
@dataclass
class Live:
    url: str
    app: object
    server: uvicorn.Server
    thread: threading.Thread

    @property
    def mcp_url(self):
        return self.url + "/mcp"

    def stop(self):
        self.server.should_exit = True
        self.thread.join(timeout=10)


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_live(app):
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 15
    while not server.started:
        assert time.time() < deadline and thread.is_alive(), "the test server did not start"
        time.sleep(0.05)
    return Live(f"http://127.0.0.1:{port}", app, server, thread)


def live_app(store, **kw):
    """The real app with `/mcp` mounted, listening. `kw` goes to `create_app` (allowed_hosts, person_devices ...)."""
    kw.setdefault("clock", CLOCK_MON)
    return start_live(mod("web.app").create_app(store, **kw))


# ---------------------------------------------------------------- a copy of the connector package
def serve_copy(store, tmp_path, files, auth=None):
    """Copy `src/intendora/mcp` into `tmp_path`, add `files` ({name.py: text}), build the connector over the copy and serve it.

    Returns `(live, copy_name)`. The copy's modules reach the real classes through `from intendora.mcp import Tool`.
    """
    assert REAL_MCP.is_dir(), f"{REAL_MCP} does not exist yet (m-split creates it)"
    name = f"mcopy_{next(_ids)}"
    folder = tmp_path / name
    shutil.copytree(REAL_MCP, folder, ignore=shutil.ignore_patterns("__pycache__"))
    for fname, text in files.items():
        (folder / fname).write_text(text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        name, folder / "__init__.py", submodule_search_locations=[str(folder)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    built = mod("mcp")
    auth_module = mod("mcp.auth")
    server = built.build_mcp(store, auth=auth or auth_module.build_auth(store), tools_package=name)
    return start_live(server.http_app(path="/mcp", host_origin_protection=False)), name


def forget_copies():
    for key in list(sys.modules):
        if key.startswith("mcopy_"):
            del sys.modules[key]


def tool_module(*tools):
    """The text of a throwaway tool module. Each tool is `(name, result, writes)`; `result` is returned as it is, or when it is the
    string `"CALLER"` the tool returns the caller it was given; `writes` True makes the tool write through the operations' own door,
    so it passes the writer check."""
    lines = [
        "from intendora.mcp import Tool",
        "from intendora.ops import run",
        "",
        "",
        "def _result(store, caller, which, writes, **arguments):",
        "    if writes:",
        "        run.service_write(store, actor=caller['actor'], via=caller['via'], connection=caller['connection'],",
        "                          work=lambda tx, ctx: None)",
        "    return {'caller': dict(caller)} if which == 'CALLER' else which",
        "",
        "",
        "TOOLS = []",
    ]
    for name, result, writes in tools:
        lines += [
            f"TOOLS.append(Tool(name={name!r}, title={name!r}, writes={writes!r},",
            f"                 run=lambda store, caller, _r={result!r}, _w={writes!r}, **a: _result(store, caller, _r, _w, **a)))",
        ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- speaking MCP
def run_client(live, token, fn, headers=None):
    """Open a FastMCP client over streamable HTTP as `token`, run `await fn(client)`, return its result."""
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport

    async def go():
        transport = StreamableHttpTransport(live.mcp_url, auth=token, headers=headers or {})
        async with Client(transport) as client:
            return await fn(client)

    return asyncio.run(go())


def text_of(result):
    return "".join(getattr(block, "text", "") for block in result.content)


def call_text(live, token, name, arguments=None):
    """The text the client receives from one tool call (an error is raised as the client raises it)."""
    return text_of(run_client(live, token, lambda c: c.call_tool(name, arguments or {})))


def call_json(live, token, name, arguments=None):
    return json.loads(call_text(live, token, name, arguments))


def tool_names(live, token, headers=None):
    return sorted(t.name for t in run_client(live, token, lambda c: c.list_tools(), headers))


def refusal_in(exc):
    """The error body a refused tool call carries: `json.dumps(error_body(exc))` is the text of the client's error."""
    text = str(exc)
    start, end = text.find("{"), text.rfind("}")
    assert 0 <= start < end, f"the refusal is not the one error shape: {text!r}"
    return json.loads(text[start : end + 1])["error"]


def raw_post(live, body, token=None, headers=None, session=None, path="/mcp"):
    """One raw POST. Returns the httpx response. `headers` may override Host."""
    sent = {**MCP_HEADERS, **(headers or {})}
    if token is not None:
        sent["Authorization"] = f"Bearer {token}"
    if session is not None:
        sent["Mcp-Session-Id"] = session
        sent["MCP-Protocol-Version"] = "2025-06-18"
    with httpx.Client(base_url=live.url, timeout=20, follow_redirects=False) as client:
        return client.post(path, json=body, headers=sent)


def rpc(response):
    """The JSON-RPC message of a raw MCP response, whether the server answered in JSON or as one server-sent event."""
    text = response.text
    if response.headers.get("content-type", "").startswith("text/event-stream"):
        text = "".join(line[5:].strip() for line in text.splitlines() if line.startswith("data:"))
    return json.loads(text)


def open_session(live, token, headers=None):
    """initialize + initialized as `token`: returns the session id the raw calls then carry."""
    first = raw_post(live, INIT, token, headers)
    assert first.status_code == 200, (first.status_code, first.text[:200])
    session = first.headers["mcp-session-id"]
    raw_post(live, {"jsonrpc": "2.0", "method": "notifications/initialized"}, token, headers, session)
    return session


def raw_call(live, token, name, call_id, session, headers=None):
    return raw_post(
        live,
        {"jsonrpc": "2.0", "id": call_id, "method": "tools/call", "params": {"name": name, "arguments": {}}},
        token,
        headers,
        session,
    )


# ---------------------------------------------------------------- logs
class Captured:
    """Every log record at every level, from every logger the connector's stack might use, as one string."""

    def __init__(self):
        self.records = []
        outer = self

        class Handler(logging.Handler):
            def emit(self, record):
                outer.records.append(record)

        self.handler = Handler(level=logging.DEBUG)
        self.attached = []

    def start(self):
        root = logging.getLogger()
        self.old = root.level
        root.addHandler(self.handler)
        root.setLevel(logging.DEBUG)
        for name in list(logging.root.manager.loggerDict):
            logger = logging.getLogger(name)
            if not logger.propagate and not isinstance(logger, logging.PlaceHolder):
                logger.addHandler(self.handler)
                self.attached.append(logger)

    def stop(self):
        root = logging.getLogger()
        root.removeHandler(self.handler)
        root.setLevel(self.old)
        for logger in self.attached:
            logger.removeHandler(self.handler)

    def text(self):
        return "\n".join(f"{r.getMessage()} {r.args or ''} {r.exc_text or ''}" for r in self.records)
