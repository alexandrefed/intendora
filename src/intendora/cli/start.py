"""Serving: `serve`, `start` (and the service and the demo it hands over to), the ports and the running service."""

import dataclasses
import sys

from intendora import client, running
from intendora.cli.common import EXIT_REFUSED


def serve(args):
    from intendora.ops import Invalid
    from intendora.ops import backup as backup_mod
    from intendora.web import app

    try:
        app.serve(
            args.store,
            args.host,
            args.port,
            args.label,
            args.allow_origin,
            args.allow_host,
            args.backup_dir,
            person_devices=args.person_device,
            connector_devices=args.connector_device,
            public_hosts=args.public_host,
        )
    except backup_mod.MigrationGivenUp as e:  # stop for good: a success code, so the launcher does not start it again
        print(f"{e.rule}: {e.message}", file=sys.stderr)
        return 0
    except Invalid as e:  # a refusal of the request itself: the host
        print(f"{e.rule}: {e.message}", file=sys.stderr)
        return EXIT_REFUSED
    return 0


# ---------------------------------------------------------------- one command: start, and connect claude-code
DEFAULT_PORT = 8771


SERVICE_PORT_FILE = "service-port"


PORT_TRIES = 50
SIGNIN_CODE_LOG = "signin-codes.log"  # in the data folder: each sign-in code line, for the owner alone


def _first_free_port(port):
    """(the first port at or after `port` that is free on this machine, the ports skipped as busy)."""
    import socket

    skipped = []
    for candidate in range(port, min(port + PORT_TRIES, 65536)):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", candidate))
            except OSError:
                skipped.append(candidate)
                continue
        return candidate, skipped
    return None, skipped


def _hold_port(port):
    """A listening socket on this machine's `port`, held from now on (nobody can take the port), or None when it is busy."""
    import socket

    sock = socket.socket()
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))
        sock.listen(128)  # listening at once: a bound socket that does not listen can be shared on some systems
    except OSError:
        sock.close()
        return None
    return sock


def _hold_free_port(port):
    """(the first port at or after `port` that is free, the socket that holds it, the ports skipped as busy).

    The socket stays open and is handed to the server, so the port reported is the port served.
    """
    skipped = []
    for candidate in range(port, min(port + PORT_TRIES, 65536)):
        sock = _hold_port(candidate)
        if sock is None:
            skipped.append(candidate)
            continue
        return sock.getsockname()[1], sock, skipped
    return None, None, skipped


def _public_base(url):
    """The public address as `scheme://host[:port]`, or an `Invalid`: https and a host, nothing after it (http only on this machine)."""
    from urllib.parse import urlsplit

    from intendora.ops import Invalid

    rule = "a_public_url_is_https_and_a_host"
    words = "The public address is https and a host name, with no path, query or fragment, such as https://name.example.org."
    try:
        parts = urlsplit(url.strip())
        host, _port = parts.hostname, parts.port
    except ValueError:
        raise Invalid(rule, words, "public_url") from None
    local = host in ("127.0.0.1", "localhost")
    if parts.scheme not in ("https", "http") or (parts.scheme == "http" and not local) or not host:
        raise Invalid(rule, words, "public_url")
    if (
        parts.path not in ("", "/")
        or parts.query
        or parts.fragment
        or parts.username
        or parts.password
        or "?" in url
        or "#" in url
    ):
        raise Invalid(rule, words, "public_url")
    return f"{parts.scheme}://{parts.netloc}"


def _refuse_text(rule, message):
    """Print `rule: message` on stderr and return the refusal code."""
    print(f"{rule}: {message}", file=sys.stderr)
    return EXIT_REFUSED


def _public_base_of(args):
    """(the public address the flags name, None) or (None, the exit code of a refusal); (None, None) when there is none."""
    from intendora.ops import Invalid

    public_url = getattr(args, "public_url", None)
    if public_url is None:
        return None, None
    try:
        return _public_base(public_url), None
    except Invalid as e:
        return None, _refuse_text(e.rule, e.message)


def _store_to_serve(args, folder):
    """(the store folder to serve, None), or (None, the exit code of a refusal). The demo is a fresh, date-moved copy of Doug's grid."""
    if not args.demo:
        return folder / "store", None
    from intendora import demo as demo_mod

    try:
        return demo_mod.make_copy("doug", demo_mod.today_for("doug"), folder), None
    except ValueError as e:
        return None, _refuse_text("bad_today", e)
    except FileNotFoundError as e:
        return None, _refuse_text("no_demo_store", e)


def _public_door(args, folder, port, public_base, held):
    """The public side of the service: (the public port, its held socket, the own sign-in), or an exit code when no public port is free."""
    from intendora.signin import OwnSignin

    public_port, public_held = args.public_port, None
    if public_port is None:
        public_port, public_held, _busy = _hold_free_port(port + 1)
    elif public_port != port:
        public_held = _hold_port(public_port)
        if public_held is None:
            public_port = None
    else:
        public_port = None
    if public_port is None:
        held.close()
        return _refuse_text("no_free_port", "the public port is busy. Name another with --public-port.")
    own_signin = OwnSignin(
        base_url=public_base,
        state_dir=folder / ("signin-demo-store" if args.demo else "signin-store"),
        code_log=folder / SIGNIN_CODE_LOG,
    )
    return public_port, public_held, own_signin


def _say_started(args, kind, store_path, url, public_base, public_port, replacement):
    """The lines the person reads once the ports are held and nothing can refuse any more."""
    print(f"Intendora starts with {kind} in {store_path}", flush=True)
    print(f"Page: {url}", flush=True)
    if replacement is None:
        print("To connect an AI, run `intendora connect claude-code` (then paste the line it prints).", flush=True)
    print(f"The connector for AIs listens at {url}mcp", flush=True)
    if public_base is not None:
        print(f"Public address for cloud AIs: {public_base}/mcp", flush=True)
        print(
            f"Point your tunnel at http://127.0.0.1:{public_port} (only the connector and its sign-in answer there).",
            flush=True,
        )
        print("Name the connector Intendora.", flush=True)
        print("When your AI app opens the sign-in page, a one-time code appears here.", flush=True)
        print(f"On your phone, open {public_base}/ and sign in once with the code that appears here.", flush=True)
    if replacement is None:
        print("Press Control-C to stop (the Control key, also on a Mac).", flush=True)
    else:  # the guide has connected an AI: its lines come last and stand in for the two lines above
        for line in replacement:
            print(line, flush=True)
    if not args.no_browser:
        import threading
        import webbrowser

        threading.Timer(1.0, lambda: webbrowser.open(url)).start()


@dataclasses.dataclass
class _Ports:
    """What `start` holds while it serves: the page port and its socket, the public port (if any) and the own sign-in."""

    port: int
    held: object
    public_port: int | None = None
    public_held: object = None
    own_signin: object = None


def _serve_until_stopped(app, args, folder, store_path, ports):
    """Run the app until it stops; the sockets and the port note are put away whichever way it ends."""
    from intendora.ops import Invalid
    from intendora.ops import backup as backup_mod

    port_file = folder / SERVICE_PORT_FILE
    try:
        port_file.write_text(str(ports.port))  # where `connect` finds this service; never a token
        extra = (
            {"own_signin": ports.own_signin, "public_port": ports.public_port, "phones": True}
            if ports.own_signin is not None
            else {}
        )
        demo = {"demo": "doug", "demo_var": folder} if args.demo else {}
        with running.note(folder, "demo" if args.demo else "start", ports.port):  # what `intendora remove` finds it by
            app.serve(
                str(store_path), "127.0.0.1", ports.port, "Intendora", [], [], None, announce=False,
                page_socket=ports.held, public_socket=ports.public_held, **demo, **extra,
            )  # fmt: skip
    except KeyboardInterrupt:
        pass
    except backup_mod.MigrationGivenUp as e:  # stop for good: a success code, so the launcher does not start it again
        print(f"{e.rule}: {e.message}", file=sys.stderr)
        return 0
    except Invalid as e:
        return _refuse_text(e.rule, e.message)
    finally:
        for sock in (
            ports.held,
            ports.public_held,
        ):  # the server closes them when it stops; one that never served is closed here
            if sock is not None:
                sock.close()
        try:
            if port_file.read_text() == str(ports.port):
                port_file.unlink()
        except OSError:
            pass
    return 0


def start_command(args, held_port=None, replacement=None):
    from intendora import home as home_mod
    from intendora.web import (
        app,  # imported before anything is printed: a Control-C after the first line must land in the serve step
    )

    public_base, refused = _public_base_of(args)
    if refused is not None:
        return refused
    folder = home_mod.data_home()
    is_new = not (folder / ("demo-store" if args.demo else "store")).exists()
    home_mod.private_data_folder(folder)
    store_path, refused = _store_to_serve(args, folder)
    if refused is not None:
        return refused
    port, held, skipped = held_port or _hold_free_port(args.port)  # the guide may hand over a socket it already holds
    if port is None:
        return _refuse_text("no_free_port", f"no port from {args.port} up is free. Name another with --port.")
    for busy in skipped:
        print(f"Port {busy} is busy, so Intendora uses port {port}.", flush=True)
    ports = _Ports(port, held)
    if public_base is not None:
        door = _public_door(args, folder, port, public_base, held)
        if isinstance(door, int):
            return door
        ports.public_port, ports.public_held, ports.own_signin = door
    if args.demo:
        kind = "the demo chart (a fresh copy, kept in its own store)"
    else:
        kind = "a new, empty store" if is_new else "your store"
    _say_started(args, kind, store_path, f"http://127.0.0.1:{port}/", public_base, ports.public_port, replacement)
    return _serve_until_stopped(app, args, folder, store_path, ports)


def start_entry(args):
    """`start`: the route saved in connection.json when asked for with --remembered, else Intendora with what the flags say."""
    if args.remembered:
        from intendora import guide, service
        from intendora import home as home_mod
        from intendora.ops import service_log

        if sys.platform == "darwin":  # launchd's log file: kept small, and clean of sign-in codes
            service_log.attach_if_stdout_is(home_mod.data_home() / service.LOG_FILE)
        return guide.start_remembered(args)
    return start_command(args)


def service_command(_args):
    """`service --remove`: stop and delete the service that the guide installed; the data folder is never touched."""
    from intendora import guide, service

    if service.remove(print) == service.REMOVED:
        guide.set_service("none")
    return 0


def demo_command(args):
    from intendora import demo

    return demo.demo_command(args)


def _running_service(folder):
    """The port of the service `start` runs from this folder, or None (a stale note is checked against /api/health)."""
    try:
        port = int((folder / SERVICE_PORT_FILE).read_text().strip())
    except (OSError, ValueError):
        return None
    try:
        status, body = client.request(f"http://127.0.0.1:{port}", "GET", "/api/health")
    except client.NotAnswering:
        return None
    return port if status == 200 and body.get("ok") else None
