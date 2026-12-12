"""The service: Starlette over one open store, served by uvicorn with one worker.

`create_app(store, ...)` builds the ASGI app; `serve(...)` opens the store, brings it up to date, and listens.
Every store call runs on a worker thread (`anyio.to_thread`), because the store's own thread does the database work and
a request must not stall the event loop. Every refusal is the one error shape.
"""

import ipaddress
import pathlib
import socket
import sys
from importlib import import_module
from urllib.parse import urlsplit

import uvicorn
from fastmcp.server.auth import MultiAuth
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.routing import Route

from intendora import addresses, model, queries, schema
from intendora.mcp import build_mcp
from intendora.mcp.auth import build_auth, public_base_url
from intendora.ops import Invalid, guide_graph
from intendora.ops import backup as backups
from intendora.ops.backup import DEFAULT_KEEP, backup
from intendora.signin import phone_page
from intendora.signin.phone import PhoneSessions
from intendora.store import open_store
from intendora.web.answers import _no_such_route, _unexpected
from intendora.web.callers import Callers
from intendora.web.handlers import Handlers
from intendora.web.middleware import add_middleware, served_hosts
from intendora.web.writes import OPERATIONS

DEFAULT_PORT = 8771
ROUTES_PACKAGE = "intendora.web.routes"


def _own_addresses(phones, own_signin, allowed_origins, public_hosts):
    """Check that phones have the own sign-in, then add its public address: an origin the app serves and a public host."""
    if phones and own_signin is None:
        raise Invalid(
            "phones_need_the_own_sign_in",
            "A phone signs in with the code of the own sign-in; turn that on first.",
            "phones",
        )
    if phones:  # the page's own public address is an origin this app serves
        allowed_origins = (*allowed_origins, own_signin.base_url.rstrip("/"))
    if own_signin is not None:  # the pair host is a public host: only the eight connector paths answer on it
        public_hosts = (*public_hosts, urlsplit(own_signin.base_url).hostname)
    return allowed_origins, public_hosts


def _public_address(own_signin, auth):
    base = own_signin.base_url.rstrip("/") if own_signin is not None else None
    if base is None and isinstance(auth, MultiAuth):
        base = public_base_url()  # read once, with the sign-in's other settings
    return f"{base}/mcp" if base else None


def create_app(
    store,
    *,
    label="Intendora",
    allowed_origins=(),
    allowed_hosts=(),
    clock=None,
    backup_dir=None,
    keep=DEFAULT_KEEP,
    person_devices=None,
    local_peers=("127.0.0.1", "::1"),
    routes_package=ROUTES_PACKAGE,
    app_features_dir=None,
    connector_devices=(),
    public_hosts=(),
    public_auth=None,
    owner_github_id=None,
    own_signin=None,
    public_port=None,
    demo=False,
    demo_var=None,
    phones=False,
):
    """The ASGI app over an open `store`. It answers only the Hosts it serves: loopback, `allowed_hosts`, the allowed origins' hosts.

    `person_devices=None` has no device gate; a tuple turns it on: only this machine (a peer in `local_peers`) and the listed
    devices are answered, every other device gets 403 `this_device_cannot_open_this_grid` on every path.
    `routes_package` names the package whose modules add routes, operations and start checks (r-split).
    `app_features_dir` is the folder the /app shell's features are read from (`GET /app-features.js`, `GET /app-features.css`; default: `web/static/features`).
    `connector_devices` (the VPS, through Serve) reach the eight connector paths only; `public_hosts` are served host names on which
    only those eight paths answer. `public_auth` and `owner_github_id` stand in for the public sign-in's settings (see `mcp/auth.py`).
    """
    allowed_origins, public_hosts = _own_addresses(phones, own_signin, allowed_origins, public_hosts)
    callers = Callers(
        local_peers,
        person_devices,
        connector_devices,
        public_hosts,
        open_connector=own_signin is not None,
        public_port=public_port,
        open_page=bool(phones),
    )
    handlers = Handlers(store, callers, app_features_dir)
    own_routes = handlers.routes()
    # The connector at /mcp; its own host protection is off because ServedHosts answers only the hosts this app serves.
    auth = build_auth(store, public_auth=public_auth, owner_github_id=owner_github_id, own_signin=own_signin)
    public = _public_address(own_signin, auth)
    store.addresses = addresses.build(  # read_setup and /api/setup/state give these three
        store, phones_base=own_signin.base_url.rstrip("/") if phones else None, connector=public
    )
    connector = build_mcp(
        store, auth=auth, now=handlers.now, public_base=public.removesuffix("/mcp") if public else None
    ).http_app(path="/mcp", host_origin_protection=False)
    handlers.connector = connector
    taken = {(m, r.path): "app" for r in own_routes if isinstance(r, Route) for m in r.methods if m != "HEAD"}
    sessions = PhoneSessions(own_signin) if phones else None
    phone_routes = phone_page.routes(sessions) if phones else []
    more_routes, more_operations, start_checks = import_module(routes_package).gather(
        taken, {name: "app" for name in OPERATIONS}, **({"demo": True} if demo else {})
    )
    handlers.operations = {**OPERATIONS, **more_operations}
    app = Starlette(
        routes=[*own_routes, *phone_routes, *more_routes, *connector.routes],
        middleware=connector.user_middleware,  # the connector's own auth middleware: without it every valid token is refused
        lifespan=handlers.lifespan,
        exception_handlers={HTTPException: _no_such_route, Exception: _unexpected},
    )
    handlers.app = app
    hosts = served_hosts(allowed_hosts, allowed_origins, public_hosts)
    add_middleware(
        app, hosts=hosts, callers=callers, phones=phones, sessions=sessions, own_signin=own_signin,
        routes_package=routes_package,
    )  # fmt: skip

    app.state.allowed_origins = tuple(allowed_origins)
    app.state.clock = clock
    app.state.backup_dir = str(backup_dir) if backup_dir is not None else None
    app.state.keep = keep
    app.state.store = store
    app.state.label = label
    app.state.demo = bool(demo)
    app.state.demo_var = demo_var  # the folder a running demo makes its copies in; None in every other service (the /demo routes answer 404)
    # which demo grid is served; the `Demo data` mark says so
    app.state.demo_grid = demo if isinstance(demo, str) else None
    app.state.own_signin = own_signin is not None
    app.state.phones = sessions
    app.state.signin_codes = (
        getattr(getattr(auth, "server", None), "codes", None) if own_signin is not None else None
    )  # GR30
    app.state.public_address = public
    app.state.start_checks = tuple(start_checks)
    return app


def listens_on_every_interface(host):
    """True for any spelling of 'all interfaces': 0.0.0.0, ::, 0:0:0:0:0:0:0:0, '0', '', ::ffff:0.0.0.0."""
    if host in ("", "*"):
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_unspecified or bool(getattr(ip, "ipv4_mapped", None) and ip.ipv4_mapped.is_unspecified)
    except ValueError:
        pass
    try:
        return socket.inet_aton(host) == b"\x00\x00\x00\x00"  # the short spellings, such as '0'
    except OSError:
        return False


def _loopback_socket(host, port):
    sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((host, port))
    except OSError:
        sock.close()
        raise
    return sock


def _run_on_two_sockets(app, host, port, public_port, page_socket=None, public_socket=None):
    """Serve `app` on this machine's own port and on the public port (the tunnel's), one process, both bound before listening.

    A socket the caller already holds (it chose the port by binding it) is used as it is.
    """
    sockets = []
    try:
        for number, held in ((port, page_socket), (public_port, public_socket)):
            sockets.append(held if held is not None else _loopback_socket(host, number))
        config = uvicorn.Config(app, host=host, port=port, workers=1, log_level="warning", proxy_headers=False)
        uvicorn.Server(config).run(sockets=sockets)
    finally:
        for sock in sockets:
            sock.close()


def _migrate(store, backup_dir, old, new):
    """Bring the store up to date: one copy per update taken first, and an update that keeps failing is not tried for ever."""
    migrating = old is not None and old < new
    pair = f"{old}-to-{new}"
    if migrating:  # a migration never runs without a copy taken just before, and a failing one is not tried for ever
        if backups.migration_failures(backup_dir, pair) >= backups.MAX_MIGRATION_ATTEMPTS:
            raise backups.MigrationGivenUp(
                "the_update_of_the_store_keeps_failing",
                f"Intendora stopped: updating the store from version {old} to {new} failed {backups.MAX_MIGRATION_ATTEMPTS} times. "
                f"Your data was not changed and a copy from before the update is in {backup_dir}. "
                f"Update Intendora, or delete {pathlib.Path(backup_dir) / backups.ATTEMPTS_FILE} to try again.",
                "backup_dir",
            )
        failed_before = backups.migration_failures(backup_dir, pair) > 0
        # one copy per failing series is enough; an older copy of the same pair never stands in for today's data
        if not (failed_before and backups.has_good(backup_dir, f"before-migration-{pair}")):
            try:
                backup(store, backup_dir, label=f"before-migration-{pair}")
            except Exception as e:
                why = getattr(e, "message", None) or str(e)
                raise Invalid(
                    "the_backup_before_a_migration_failed",
                    f"The store needs an update and the backup before it failed: {why}. Nothing was changed.",
                    "backup_dir",
                ) from e
    try:
        schema.ensure(store)  # migrations run before anything listens
    except Exception as e:
        if migrating:
            backups.note_migration_failed(backup_dir, pair)
            raise Invalid(
                "the_update_of_the_store_failed",
                f"Updating the store from version {old} to {new} failed ({getattr(e, 'message', None) or e}). Nothing was changed; a copy from before is in {backup_dir}.",
                "store",
            ) from e
        raise
    if migrating:
        backups.clear_migration_failures(backup_dir)


def serve(
    store_path,
    host="127.0.0.1",
    port=DEFAULT_PORT,
    label="Intendora",
    allowed_origins=(),
    allowed_hosts=(),
    backup_dir=None,
    person_devices=(),
    connector_devices=(),
    public_hosts=(),
    announce=True,
    own_signin=None,
    public_port=None,
    demo=False,
    demo_var=None,
    page_socket=None,
    public_socket=None,
    phones=False,
):
    """Open the store (a held one raises StoreLocked), bring it up to date, then listen with one worker until stopped."""
    if listens_on_every_interface(host):
        raise Invalid(
            "the_service_never_listens_on_every_interface",
            "Use the address of one interface, such as 127.0.0.1.",
            "host",
        )
    devices = []
    for value in person_devices:
        try:
            devices.append(str(ipaddress.ip_address(value)))
        except ValueError:
            raise Invalid(
                "a_person_device_is_an_ip_address",
                f"'{value}' is not an IP address. Name each of his devices by its address.",
                "person_devices",
            ) from None
    connectors = []
    for value in connector_devices:
        try:
            connectors.append(str(ipaddress.ip_address(value)))
        except ValueError:
            raise Invalid(
                "a_connector_device_is_an_ip_address",
                f"'{value}' is not an IP address. Name each connector device by its address.",
                "connector_devices",
            ) from None
    names = [str(h).strip().lower() for h in public_hosts]
    if not all(names):
        raise Invalid("a_public_host_is_a_name", "A public host is a host name, not an empty value.", "public_hosts")
    store = open_store(store_path)
    try:
        if backup_dir is None:  # the default: a `backups` folder beside the store
            backup_dir = pathlib.Path(store_path).absolute().parent / "backups"
        stored = store.query(queries.GET_META)
        old, new = (stored[0]["version"] if stored else None), model.SCHEMA_VERSION
        _migrate(store, backup_dir, old, new)
        guide_graph.bind(store)  # the app runs on the store's guide
        origins = [f"http://127.0.0.1:{port}", f"http://localhost:{port}", *allowed_origins]
        served = [*allowed_hosts, host, *([f"[{host}]"] if ":" in host else [])]
        app = create_app(
            store,
            label=label,
            allowed_origins=origins,
            allowed_hosts=served,
            backup_dir=backup_dir,
            person_devices=tuple(devices),
            connector_devices=tuple(connectors),
            public_hosts=tuple(names),
            local_peers=("127.0.0.1", "::1", host),  # this computer reaching its own page on the address it serves on
            **({"demo": demo, "demo_var": demo_var} if demo else {}),
            **(
                {"own_signin": own_signin, "public_port": public_port, "phones": bool(phones)}
                if own_signin is not None
                else {}
            ),
        )
        if store.addresses["app"] is None and host in ("127.0.0.1", "localhost", "::1"):
            store.addresses["app"] = (
                f"http://127.0.0.1:{port}"  # known, not guessed: the port `serve` holds; the setup's closing words name it
            )
        store.addresses["here"] = f"http://{'127.0.0.1' if host in ('127.0.0.1', 'localhost', '::1') else host}:{port}"
        problems = [line for check in app.state.start_checks for line in check()]
        if problems:
            raise Invalid("a_start_check_failed", "; ".join(problems), "START_CHECKS")
        if announce:  # `start` prints its own lines for a newcomer
            print(f"Intendora serves the store {pathlib.Path(store_path).absolute()}", file=sys.stderr, flush=True)
        # the door reads X-Forwarded-For itself, and only from a local peer
        if own_signin is None or public_port is None:
            if page_socket is None:
                uvicorn.run(app, host=host, port=port, workers=1, log_level="warning", proxy_headers=False)
            else:  # the caller holds the port it chose: serve on that very socket
                config = uvicorn.Config(app, host=host, port=port, workers=1, log_level="warning", proxy_headers=False)
                try:
                    uvicorn.Server(config).run(sockets=[page_socket])
                finally:
                    page_socket.close()
        else:
            _run_on_two_sockets(app, host, port, public_port, page_socket, public_socket)
    finally:
        store.close()
