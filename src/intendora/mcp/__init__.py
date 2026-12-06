"""The connector: FastMCP over the store, one file per tool family, every result through one AI privacy filter (m-split).

A tool module declares `TOOLS = [Tool(...)]` and never calls FastMCP itself. `build_mcp` loads the modules in file-name order,
refuses a tool name declared twice, and registers each tool through ONE wrapper (`_Wrapped`): it works out the caller from the
access token, runs the tool on a worker thread, passes the result through `view.ai_filter` and turns a refusal into the one error
shape. No tool's result reaches the client any other way.
"""

import importlib
import inspect
import json
import logging
import pkgutil
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import anyio.to_thread
from fastmcp import FastMCP
from fastmcp.exceptions import AuthorizationError, ToolError
from fastmcp.server.dependencies import get_access_token
from fastmcp.server.middleware import AuthMiddleware, Middleware
from fastmcp.server.middleware.rate_limiting import RateLimitingMiddleware
from fastmcp.skills.provider import SkillsDirectoryProvider
from fastmcp.tools import Tool as FastTool
from fastmcp.tools import ToolResult
from mcp.types import Icon, TextContent

from intendora import content, view
from intendora import queries as q
from intendora.mcp.auth import REGISTERED_CLIENT_CLAIM, owner_of
from intendora.ops import Refused, connections
from intendora.ops.result import error_body

SKIPPED = frozenset({"__init__", "auth"})
# The order the tool modules are listed in: the order the file names sorted in before they were named by what they do.
# A module not listed here comes after the listed ones, by name.
TOOL_ORDER = (
    "day_tools",
    "node_tools",
    "history_tools",
    "rules_tools",
    "record_tools",
    "question_tools",
    "proposal_tools",
    "guide_tools",
    "setup_tools",
)
SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"
OWNER_REFUSAL = "This connector belongs to one person."


@dataclass(frozen=True)
class Tool:
    """One tool of the connector. `run(store, caller, **arguments) -> dict`; `caller` is `{connection, actor, via}`.

    `parameters` is the JSON schema of the arguments (none when omitted).
    """

    name: str
    run: Callable[..., dict]
    title: str
    writes: bool
    annotations: dict | None = None
    parameters: dict | None = None


def takes_now(run):
    """True when the tool's function names a `now` parameter of its own: it is then given the app's clock, never a client's value."""
    found = inspect.signature(run).parameters.get("now")
    return found is not None and found.kind is not inspect.Parameter.VAR_KEYWORD


def _connection(store, connection_id):
    rows = store.query(q.GET_CONNECTION, {"id": connection_id})
    return rows[0]["props"] if rows else None


def _claims(token):
    return (token.claims or {}) if token is not None else {}


def _is_owner(token, owner):
    """A private token (it names its connection) passes; a signed-in token passes only for the owner's GitHub account."""
    if token is None:
        return False
    claims = _claims(token)
    if claims.get("intendora_connection"):
        return True
    sub = claims.get("sub")
    return owner is not None and sub is not None and str(sub) == owner


def _client_of(token):
    """The client that registered (the proxy's own client id, brought out of its JWT), else the token's own client id."""
    return _claims(token).get(REGISTERED_CLIENT_CLAIM) or token.original_client_id or token.client_id


def _signed_in_connection(store, token):
    """The stored connection of a signed-in token, as it is now; None when this AI has not made a call yet."""
    return connections.oauth_connection_of(store.query, _client_of(token), str(_claims(token).get("sub")))


async def _registered_client(auth, token):
    """What the AI registered when it signed in (its name and redirect addresses); None when the sign-in keeps no such record."""
    get_client = getattr(getattr(auth, "server", None), "get_client", None)
    if token is None or _claims(token).get("intendora_connection") or not callable(get_client):
        return None
    try:
        return await get_client(_client_of(token))
    except Exception:
        return None


def _name_of(client):
    if client is None:
        return None
    name = re.sub(r"[^\w .:@()-]", "", str(getattr(client, "client_name", None) or "")).strip()[:60]
    if name:
        return name
    for address in getattr(client, "redirect_uris", None) or []:
        host = (urlparse(str(address)).hostname or "").lower()
        if host == "chatgpt.com" or host.endswith(".chatgpt.com"):
            return "ChatGPT"
    return None


async def _registered_name(auth, token):
    """The name the AI registered under, for a signed-in token; None when the sign-in keeps no such record."""
    return _name_of(await _registered_client(auth, token))


def _caller_of(store, registered_name=None, registered_app=None):
    """`{connection, actor, via}` from the access token of this call; never the token itself.

    A signed-in token names no connection: the first call of the owner makes one, read-only and waiting for approval.
    """
    token = get_access_token()
    connection_id = _claims(token).get("intendora_connection")
    if connection_id:
        found = _connection(store, connection_id)
    elif token is not None:
        client_id = _client_of(token)
        name = registered_name or urlparse(client_id).hostname or "AI"
        found = connections.ensure_oauth_connection(
            store,
            client_id=client_id,
            subject=str(_claims(token).get("sub")),
            name=name,
            provider=connections.provider_for(client_id, name),
            app=registered_app,
        )
        if found.get("revoked_at"):
            raise Refused("this_connection_was_disconnected", connections.DISCONNECTED_TEXT)
    else:
        found = None
    if found is None:
        raise ToolError(
            json.dumps(error_body(Refused("this_connection_is_unknown", "This AI is not known to Intendora.")))
        )
    return {"connection": found["id"], "actor": f"agent:{found['slug']}", "via": f"ai:{found['id']}"}


def _may_write(found):
    if found is None or found.get("revoked_at") or found.get("read_only"):
        return False
    return not (found.get("kind") == "oauth" and not found.get("approved_at"))


class _Wrapped(FastTool):
    """The one wrapper: caller, worker thread, privacy filter, error shape."""

    store: Any = None
    declared: Any = None
    clock: Any = None
    provider: Any = None  # not `auth`: a tool already has a field of that name
    owner: Any = None

    async def run(self, arguments):
        store, declared = self.store, self.declared
        token = get_access_token()
        if not _is_owner(token, self.owner):
            raise ToolError(OWNER_REFUSAL)
        client = await _registered_client(self.provider, token)
        registered = _name_of(client)
        registered_app = (
            connections.app_of_addresses(getattr(client, "redirect_uris", None)) if client is not None else None
        )

        def work():
            caller = _caller_of(store, registered, registered_app)
            given = dict(arguments)
            given.pop("now", None)  # the clock is the app's, never a client's
            now = self.clock() if callable(self.clock) else self.clock
            # a tool that reads or writes a day is given the app's clock as its own argument
            if takes_now(declared.run):
                given["now"] = now
            result = declared.run(store, caller, **given)
            if not declared.writes:  # B8: a successful read stamps when this connection last read
                connections.mark_read(store, caller["connection"], now)
            settings = store.query(q.GET_SETTINGS)
            stored = settings[0]["props"].get("ai_reads_why") if settings else None
            reads_why = True if stored is None else bool(stored)
            return view.ai_filter(result, reads_why, content.private_questions(content.load_script()))

        commits_before = store.commits
        try:
            filtered = await anyio.to_thread.run_sync(work)
        except ToolError:
            raise
        except Exception as exc:  # a refusal keeps its own words; anything else is the 500 shape
            body = error_body(
                exc, committed=store.commits != commits_before, read_only=not declared.writes
            )  # logs an unexpected error's traceback once
            shown = body["error"]
            logging.getLogger("intendora.mcp").warning(
                "tool %s refused or failed: code=%s rule=%s message=%s (%s)",
                declared.name,
                shown.get("code"),
                shown.get("rule"),
                shown.get("message"),
                type(exc).__name__,
            )  # the reason belongs in the service log, not only the tool's name
            raise ToolError(json.dumps(body)) from None
        return ToolResult(content=[TextContent(type="text", text=json.dumps(filtered))], structured_content=filtered)


def _connection_key(_context):
    """The rate limit's bucket: the caller's connection id (never the token itself, which a refusal message would repeat)."""
    token = get_access_token()
    if token is None:
        return "anonymous"
    claims = token.claims or {}
    return str(claims.get("intendora_connection") or token.client_id or "anonymous")


class _HideWrites(Middleware):
    """A connection that may not write does not see the tools that write (the operation refuses them too)."""

    def __init__(self, store, writing_names, owner=None):
        self.store, self.writing_names, self.owner = store, frozenset(writing_names), owner

    async def on_list_tools(self, context, call_next):
        tools = await call_next(context)
        token = get_access_token()
        connection_id = _claims(token).get("intendora_connection")
        if connection_id:
            found = await anyio.to_thread.run_sync(_connection, self.store, connection_id)
        elif token is not None and _is_owner(token, self.owner):
            found = await anyio.to_thread.run_sync(_signed_in_connection, self.store, token)
        else:
            found = None
        if _may_write(found):
            return tools
        return [t for t in tools if t.name not in self.writing_names]


def load_tools(tools_package):
    """Every `Tool` of the package's modules, in file-name order; a name declared twice refuses the build."""
    package = importlib.import_module(tools_package)
    found, owner = [], {}
    for info in sorted(
        pkgutil.iter_modules(package.__path__),
        key=lambda i: (TOOL_ORDER.index(i.name) if i.name in TOOL_ORDER else len(TOOL_ORDER), i.name),
    ):
        if info.name in SKIPPED or info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{tools_package}.{info.name}")
        for tool in getattr(module, "TOOLS", []):
            if tool.name in owner:
                raise Refused(
                    "a_tool_is_declared_once",
                    f"The tool '{tool.name}' is declared in {owner[tool.name]}.py and in {info.name}.py.",
                )
            owner[tool.name] = info.name
            found.append(tool)
    return found


def _logo(public_base):
    """The app icon as the AI app may show it, PNG first (clients pick a raster for an avatar); none without a public base."""
    if not public_base:
        return None
    icons = (
        ("icon-192.png", "image/png", "192x192"),
        ("icon-512.png", "image/png", "512x512"),
        ("icon-tab.svg", "image/svg+xml", "any"),
    )
    return [Icon(src=f"{public_base}/static/icons/{name}", mimeType=kind, sizes=[size]) for name, kind, size in icons]


def build_mcp(store, *, auth, tools_package="intendora.mcp", now=None, public_base=None):
    tools = load_tools(tools_package)
    owner = owner_of(auth)

    def owner_only(ctx):
        if not _is_owner(ctx.token, owner):
            raise AuthorizationError(OWNER_REFUSAL)
        return True

    server = FastMCP(
        "Intendora",
        auth=auth,
        instructions=content.connector_text(),
        icons=_logo(public_base),
        website_url=public_base,
        middleware=[
            AuthMiddleware(auth=owner_only),
            RateLimitingMiddleware(max_requests_per_second=5, burst_capacity=20, get_client_id=_connection_key),
            _HideWrites(store, [t.name for t in tools if t.writes], owner),
        ],
    )
    server.add_provider(SkillsDirectoryProvider([SKILLS_DIR]))

    @server.prompt(
        name="setup",
        title="Set up my Intendora",
        description="Start the guided setup of Intendora.",
    )
    def setup() -> str:
        return "Set up my Intendora. Start with the read_setup tool of the Intendora connector."

    for tool in tools:
        server.add_tool(
            _Wrapped(
                name=tool.name,
                title=tool.title,
                description=(tool.run.__doc__ or tool.title),
                parameters=tool.parameters or {"type": "object", "properties": {}},
                annotations=tool.annotations,
                store=store,
                declared=tool,
                clock=now,
                provider=auth,
                owner=owner,
            )
        )
    return server
