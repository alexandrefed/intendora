"""Shared helpers for the checks of slice 4a: a server or another computer, the routes (plan section 1b, 5 and 8).

Built on support_guide.py (slice 1) and support_guide_first_run.py (slice 2): the same world (home, data, project, a PATH that is only the
stubs), the same pseudo-terminal, the same words-by-name. What this file adds:

`remote(tmp_path, caddy=False, nginx=False, **kw)`
    the world of `guided` with
    - a tailscale stub that also answers `serve status` and `serve <port>` like `funnel` does (scenario key `serve`: "free" or "busy"),
      can refuse as a Linux user who is not the operator (key `operator` false: `serve` and `funnel`, status or not, print
      "Access denied" and the `sudo tailscale set --operator=$USER` hint on stderr and exit 1; `status --json` is unchanged, it carries no
      operator field) and can hang (key `hang` true: `status` never answers, the engine's own timeout must end it);
    - `caddy` and `nginx` stubs on request (they only have to exist: the guide looks for the name on PATH);
    - the three seams below set in the child's environment.
`scene(w, ...)`  write the scenario: the keys of support_share_auto.set_scenario plus the tailscale keys above.
`standing()`     a local HTTP stand-in for "https://<address>": answers the well-known path with 200 once `.answers` is true, 404 before.
`address_menu`, `pick`, `marks_of`, `default_of`  read question 3 on the screen by its constants, never by number.

The three seams the builder must read (environment variables of the child; the plan names none, so each is a test-only variable):
    INTENDORA_ADDRESS_CHECK_BASE      a base URL (http://127.0.0.1:<port>). When set, the two probes of slice 4a (the own-domain wait and the
                                      `--to` pre-check) ask `<base>/.well-known/oauth-protected-resource/mcp` instead of
                                      `https://<host>/.well-known/oauth-protected-resource/mcp`; the path is unchanged, the 5 s timeout stays.
    INTENDORA_PROXY_SLOW_AFTER        seconds (a float) before PROXY_SLOW is printed; the default is 60.
    INTENDORA_TAILSCALE_APP_BINARY    the program the one read of Tailscale tries on macOS when `tailscale` is not on PATH, in place of the module
                                      constant `share.TAILSCALE_APP_BINARY`. Every world points it at a path that does not exist, so a Mac
                                      that has the real Tailscale app can never be reached from a test.
"""

import contextlib
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from support_guide import squash, template_regex, word
from support_guide_first_run import guided, tailscale_source, ts_scenario, wait_for_menu

SOON = 25
CHECK_PATH = "/.well-known/oauth-protected-resource/mcp"
ADDRESS_SEAM = "INTENDORA_ADDRESS_CHECK_BASE"
SLOW_SEAM = "INTENDORA_PROXY_SLOW_AFTER"
APP_SEAM = "INTENDORA_TAILSCALE_APP_BINARY"
NO_APP = "/nonexistent/Tailscale.app/Contents/MacOS/Tailscale"
PROXY_STUB = "#!{py}\nimport json, pathlib, sys\nopen(pathlib.Path(__file__).resolve().parent / '{name}.calls', 'a').write(json.dumps({{'argv': sys.argv[1:]}}) + '\\n')\n"

STATUS_MARKER = 'if args[:1] == ["status"]:\n'
FUNNEL_MARKER = 'if args[:1] == ["funnel"]:\n'
HANG = (
    'if args[:1] == ["status"] and scn.get("hang"):\n'
    "    while True:\n"
    "        threading.Event().wait(0.1)\n"
    "        if os.getppid() == 1 or time.time() - STARTED > MAX_LIFE:\n"
    "            sys.exit(0)\n"
)
SERVE = (
    'if scn.get("operator") is False and args[:1] in (["serve"], ["funnel"]):\n'
    "    print(\"Access denied: serve config denied\\nUse 'sudo tailscale set --operator=$USER' to change the operator.\", file=sys.stderr, flush=True)\n"
    "    sys.exit(1)\n"
    'if args[:1] == ["serve"]:\n'
    '    if "status" in args:\n'
    '        if scn.get("serve", "free") == "busy":\n'
    '            print("https://" + scn["ts_name"] + " (tailnet only)\\n|-- / proxy http://127.0.0.1:3000"); sys.exit(0)\n'
    '        print("No serve config"); sys.exit(0)\n'
    '    run_until_stopped("Available within your tailnet")\n'
)


def tailscale_with_serve():
    """Slice 2's tailscale stub plus `serve`, the operator refusal and the hang (see the module docstring)."""
    source = tailscale_source()
    assert source.count(STATUS_MARKER) == 1 and source.count(FUNNEL_MARKER) == 1, "the base tailscale stub changed"
    return source.replace(STATUS_MARKER, HANG + STATUS_MARKER, 1).replace(FUNNEL_MARKER, SERVE + FUNNEL_MARKER, 1)


def scene(w, ts_state="Running", funnel="free", ngrok_config="none", ngrok_mode="run", **tailscale_keys):
    """Write the scenario. `tailscale_keys`: serve, operator, hang, capmap, cert_domains."""
    w.scenario(ts_state=ts_state, funnel=funnel, ngrok_config=ngrok_config, ngrok_mode=ngrok_mode)
    if tailscale_keys:
        ts_scenario(w, **tailscale_keys)


@contextlib.contextmanager
def remote(tmp_path, caddy=False, nginx=False, **kw):
    with guided(tmp_path, **kw) as w:
        if (w.bin / "tailscale").exists():
            (w.bin / "tailscale").write_text(tailscale_with_serve())
        for name, wanted in (("caddy", caddy), ("nginx", nginx)):
            if wanted:
                (w.bin / name).write_text(PROXY_STUB.format(py=sys.executable, name=name))
                (w.bin / name).chmod(0o755)
        original = w.env

        def env(**more):
            merged = {APP_SEAM: NO_APP, "no_proxy": "127.0.0.1,localhost", "NO_PROXY": "127.0.0.1,localhost"}
            merged.update(more)
            return original(**merged)

        w.env = env
        yield w


class Stand:
    """A local server that stands for https://<the address>: 200 on the well-known path once `answers` is true, 404 otherwise."""

    def __init__(self):
        self.answers = False
        self.hits = []
        stand = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                stand.hits.append(self.path)
                ok = stand.answers and self.path == CHECK_PATH
                body = b'{"resource": "stand-in"}' if ok else b"not here"
                self.send_response(200 if ok else 404)
                self.send_header("Content-Type", "application/json" if ok else "text/plain")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_):
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@contextlib.contextmanager
def standing(answers=False):
    stand = Stand()
    stand.answers = answers
    try:
        yield stand
    finally:
        stand.close()


# ---------------------------------------------------------------- question 3 on the screen


def address_menu(t, timeout=SOON):
    """([(number, label)], default) of question 3, once it is on the screen."""
    return wait_for_menu(t, "Q_ADDRESS", timeout)


def number_of(items, constant):
    """The number of the line that starts with the constant's text (a found mark may follow it)."""
    wanted = squash(word(constant))
    for number, label in items:
        if squash(label).startswith(wanted):
            return number
    raise AssertionError(f"{constant} is not in question 3: {items}")


def marks_of(items, constant):
    """What follows the constant's text on its line (the found mark, or an empty string)."""
    wanted = squash(word(constant))
    for _number, label in items:
        if squash(label).startswith(wanted):
            return squash(label)[len(wanted) :].strip()
    raise AssertionError(f"{constant} is not in question 3: {items}")


def pick(t, constant):
    """Type the number of the line of question 3 that is `constant`; returns it."""
    items, _default = address_menu(t)
    number = number_of(items, constant)
    t.send(str(number))
    return number


def default_of(t):
    return address_menu(t)[1]


def filled(constant, **fill):
    """A constant of guide_words with its placeholders filled (`word`'s first parameter is called `name`, so a `name` placeholder cannot go through it)."""
    import importlib

    return getattr(importlib.import_module("intendora.guide_words"), constant).format(**fill)


def consent_for(t, existing):
    """Wait for the write question (W_CONSENT with an existing file, W_CONSENT_NEW without); returns (path, backup or None)."""
    import re

    pattern = template_regex("W_CONSENT", path=1, backup=1) if existing else template_regex("W_CONSENT_NEW", path=1)
    assert t.read_until(pattern, SOON), f"no consent question:\n{t.text}"
    found = re.search(pattern, squash(t.text))
    return found.group("path"), (found.group("backup") if existing else None)


def run_line(app, key, url):
    return word("RUN_ON_YOUR_COMPUTER", app=app, key=key, url=url)


def start_calls(w):
    from support_share import calls

    return calls(w.start_folder, "start")


def tunnel_runs(w, name, first):
    """The calls that run a tunnel, not a status read: `funnel <port>`, `serve <port>`, `ngrok http ...`."""
    return [c for c in w.calls(name) if c["argv"][:1] == [first] and "status" not in c["argv"]]


def serve_runs(w):
    return tunnel_runs(w, "tailscale", "serve")


def funnel_runs(w):
    return tunnel_runs(w, "tailscale", "funnel")


def ngrok_runs(w):
    return tunnel_runs(w, "ngrok", "http")


def save_ngrok_setup(w, token, domain):
    """The file `intendora share` saves (share.json, mode 600): what a remembered ngrok route reads."""
    path = w.data / "share.json"
    path.write_text(json.dumps({"ngrok_authtoken": token, "ngrok_domain": domain}))
    path.chmod(0o600)
    return path


__all__ = [n for n in dir() if not n.startswith("_")]
