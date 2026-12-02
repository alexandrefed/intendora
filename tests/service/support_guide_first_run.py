"""Shared helpers for the checks of the guided first run itself (slice 2): the questions, remembering, the one read of Tailscale.

Built on support_guide.py (slice 1): the same world (home, data, project, a PATH that is only the stubs), the same pseudo-terminal, the same
words-by-name. What this file adds:

`guided(tmp_path, ...)`      the world of support_guide with three changes
                             - SSH_CONNECTION and SSH_TTY are removed from the child's environment (a suite run over ssh must not change the default
                               place); a test that wants them passes them as `world.terminal(..., SSH_CONNECTION="...")`;
                             - the tailscale stub's `status --json` also prints `Self.CapMap` and `CertDomains`, from the scenario keys `capmap`
                               (a list of capability names) and `cert_domains` (a list), see `ts_scenario`; without those keys it says "Funnel
                               allowed, HTTPS on";
                             - `gated=True` swaps in a fake start that prints its sign-in code and then waits for a file (`world.open_gate()`)
                               before it prints the "Connected: ..." line, so a check can stop a run between the address and "Connected".
`choose(t, question, label)`  reads the menu on the screen, finds the line whose text is the constant `label` (with or without FOUND_MARK) and
                             types its number: no test depends on how many apps were found on this machine.
`write_connection`, `read_connection`, `held`, `page_port`, `consent_*`, the trees before and after.

Contracts chosen where the plan is silent (the builder reads them in the docstrings of the test files):
  - `connection.json` is `{"version": 1, "place": "here"|"server"|"network", "apps": [...], "pending": [...], "route": "local"|"public",
    "port": int, "set_up_on": "YYYY-MM-DD"}` (plan section 5), mode 600, no token in it;
  - REMEMBERED's {apps} is the app's name as the menu spells it (one app), {date} is "1 Dec 2026" for 2026-12-01.
"""

import contextlib
import itertools
import json
import os
import pathlib
import re
import socket
import stat
from urllib.parse import urlsplit

from support_guide import guide_world, squash, template_regex, word, words_regex
from support_share import CODE_LINE, START_SRC
from support_share_auto import COMMON, TAILSCALE_BODY

SOON = 25
SSH_VARIABLES = ("SSH_CONNECTION", "SSH_TTY")
SSH_VALUE = "203.0.113.7 51234 198.51.100.2 22"
PAGE = re.compile(r"Page: http://127\.0\.0\.1:(\d+)/")
MENU_LINE = re.compile(r"^\s*(\d+)\.\s+(\S.*?)\s*$")
DEFAULT_PORT = 8771  # cli.DEFAULT_PORT: the port the guide tries first
SET_UP_ON = "2026-12-01"
SET_UP_ON_SAID = "1 Dec 2026"
FUNNEL_PORTS_CAP = "https://tailscale.com/cap/funnel-ports?ports=80,443,8080-8090"

GATE_CODE = (
    'gate = os.environ.get("START_GATE_FILE")\n'
    "if gate:\n"
    "    import threading\n"
    "    while not pathlib.Path(gate).exists():\n"
    "        threading.Event().wait(0.05)\n"
    "        if os.getppid() == 1 or time.time() - STARTED > MAX_LIFE:\n"
    "            sys.exit(0)\n"
)
OLD_STATUS = (
    'if args[:1] == ["status"]:\n'
    '    print(json.dumps({"BackendState": scn["ts_state"], "Self": {"DNSName": scn["ts_name"] + "."}})); sys.exit(0)\n'
)
NEW_STATUS = (
    'if args[:1] == ["status"]:\n'
    '    caps = scn.get("capmap", ["funnel", "https", "' + FUNNEL_PORTS_CAP + '"])\n'
    '    certs = scn.get("cert_domains", [scn["ts_name"]])\n'
    '    me = {"DNSName": scn["ts_name"] + ".", "CapMap": {c: None for c in caps}}\n'
    '    print(json.dumps({"BackendState": scn["ts_state"], "Self": me, "CertDomains": certs})); sys.exit(0)\n'
)


def tailscale_source():
    """The auto stub of support_share_auto with a richer `status --json` (CapMap and CertDomains from the scenario)."""
    assert OLD_STATUS in TAILSCALE_BODY, "support_share_auto's tailscale stub changed: update OLD_STATUS here"
    import sys

    return (
        (COMMON + TAILSCALE_BODY.replace(OLD_STATUS, NEW_STATUS))
        .replace("PY", sys.executable, 1)
        .replace("NAME", "tailscale")
    )


def gated_start_source():
    import sys

    marker = 'print("Connected: "'
    assert marker in START_SRC, "support_share's fake start changed: update the marker here"
    return START_SRC.replace(marker, GATE_CODE + marker, 1).format(py=sys.executable, code=CODE_LINE)


def ts_scenario(w, **keys):
    """Add scenario keys to the stub folder's scenario.json (call it after `w.scenario(...)`, which rewrites the file)."""
    path = w.bin / "scenario.json"
    scn = json.loads(path.read_text())
    scn.update(keys)
    path.write_text(json.dumps(scn))


@contextlib.contextmanager
def guided(tmp_path, gated=False, **kw):
    import shlex
    import sys

    with guide_world(tmp_path, **kw) as w:
        if (w.bin / "tailscale").exists():
            (w.bin / "tailscale").write_text(tailscale_source())
        original = w.env
        gate = tmp_path / "start-gate"
        if gated:
            folder = tmp_path / "startstub-gated"
            folder.mkdir()
            script = folder / "fake_start.py"
            script.write_text(gated_start_source())
            script.chmod(0o755)
            command = shlex.join([sys.executable, str(script)])
            w.start_stub_folder = folder

        def env(**more):
            ssh = {k: more.pop(k) for k in SSH_VARIABLES if k in more}
            own = more.pop("INTENDORA_TAILSCALE_APP_BINARY", None)
            e = original(**more)
            if own:
                e["INTENDORA_TAILSCALE_APP_BINARY"] = own
            for k in SSH_VARIABLES:
                e.pop(k, None)
            e.update(ssh)
            e.setdefault(
                "INTENDORA_TAILSCALE_APP_BINARY", str(tmp_path / "no-tailscale-app")
            )  # this Mac has the real app: the fallback must not reach it
            if gated:
                e["INTENDORA_SHARE_START_COMMAND"] = command
                e["START_GATE_FILE"] = str(gate)
            return e

        w.env = env
        w.open_gate = lambda: gate.write_text("open")
        yield w


# ---------------------------------------------------------------- the menus on the screen


def _after_last(text, marker):
    at = text.rfind(marker)
    assert at >= 0, f"not on the screen: {marker!r}\n--- output ---\n{text}"
    return text[at:]


def wait_for_menu(t, question, timeout=SOON):
    """Wait until `question` (a constant of guide_words) and the prompt after its list are on the screen; returns ([(number, label)], default)."""
    pattern = words_regex(word(question)) + r"[\s\S]*?Return alone picks (\d+)\):"
    assert t.read_until(pattern, timeout), f"no menu for {question}:\n{t.text}"
    tail = _after_last(t.text, word(question).split()[0])
    prompt = re.search(r"Return alone picks (\d+)\):", tail)
    items = [
        (int(m.group(1)), m.group(2)) for line in tail[: prompt.start()].splitlines() if (m := MENU_LINE.match(line))
    ]
    assert items, f"no numbered line after {question}:\n{tail}"
    return items, int(prompt.group(1))


def plain(label):
    """A menu label as the constants spell it: white space squashed, the found mark and the space before it removed."""
    return squash(label).removesuffix(squash(word("FOUND_MARK"))).strip()


def labels_of(items):
    """The menu's labels without the found mark, the way the constants spell them (squashed)."""
    return [plain(label) for _, label in items]


def found_in(items):
    return [label.endswith(word("FOUND_MARK")) for _, label in items]


def choose(t, question, label_constant, **fill):
    """Type the number of the line that is `label_constant`; returns the number. A label that is not on the screen fails with the menu."""
    items, _default = wait_for_menu(t, question)
    wanted = squash(word(label_constant, **fill))
    for number, label in items:
        if plain(label) == wanted:
            t.send(str(number))
            return number
    raise AssertionError(f"{label_constant} is not in the menu {question}: {items}")


def go(t, place, app):
    """The two questions: the constants PLACE_* and APP_* to pick."""
    t.asked(word("G_INTRO"))
    choose(t, "Q_PLACE", place)
    return choose(t, "Q_APP", app)


def again_count(t):
    """How many times the hint for a wrong answer is on the screen."""
    return squash(t.text).count(squash(word("PICK_AGAIN")))


def wait_for_again(t, count, timeout=SOON):
    from support_share import wait_until

    assert wait_until(lambda: again_count(t) >= count, timeout), f"PICK_AGAIN was not printed {count} times:\n{t.text}"


def interrupt_and_finish(t):
    """Control-C where the guide waits; returns its exit code once the screen is quiet."""
    code = t.interrupt()
    t.drain()
    return code


READY = r"Press Control-C to stop|Keep this terminal open|Set up my Intendora"


def stop(run):
    """Control-C once the start has printed a line that only comes when it is serving (read, never slept on); returns the exit code.

    A signal that arrives before the start has installed its handler kills it (exit -2); under load that is what a Control-C sent on
    the Page line alone could do.
    """
    seen = run.wait_for(READY, SOON) if hasattr(run, "wait_for") else run.read_until(READY, SOON)
    assert seen, f"the start never said it was serving:\n{run.text}"
    return run.interrupt()


# ---------------------------------------------------------------- the app's file and the consent line


def consent(t, app, existing):
    """Wait for the question about the app's file; returns (path, backup or None). Claude Desktop's is preceded by W_QUIT_FIRST."""
    if existing:
        name = "W_CONSENT_AFTER_QUIT" if app == "claude-desktop" else "W_CONSENT"
        pattern = template_regex(name, path=1, backup=1)
    else:
        pattern = r"(?:Done\?\s+)?" + template_regex("W_CONSENT_NEW", path=1)
    assert t.read_until(pattern, SOON), f"no consent question for {app}:\n{t.text}"
    found = re.search(pattern, squash(t.text))
    return found.group("path"), (found.group("backup") if existing else None)


def put_config(path, doc, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + "\n")
    path.chmod(mode)
    return path.read_bytes()


def port_of(url):
    return urlsplit(url).port


# ---------------------------------------------------------------- connection.json


def connection_file(w):
    return w.data / "connection.json"


def read_connection(w):
    return json.loads(connection_file(w).read_text())


_PORTS = itertools.count()
WORKER_SPAN = 1500
WORKERS = 14  # 10000 + 14 * 1500 = 31000: below Linux's ephemeral range (32768 up), and below macOS's (49152 up)


def own_port():
    """A free port for a remembered setup, from a range of this xdist worker alone (10000 up, 1500 per worker, 14 workers).

    `free_port()` hands back a port of the operating system's ephemeral range, which the other workers' sockets (every client
    connection of every test) draw from too: between the moment it is released and the moment the child binds it, another worker can
    take it. A range of its own, below every ephemeral range, cannot be taken by another worker (past 14 workers they share, and the bind probe still skips what is taken); the bind below skips a port a leftover
    process still holds.
    """
    worker = int(re.sub(r"\D", "", os.environ.get("PYTEST_XDIST_WORKER", "gw0")) or 0) % WORKERS
    base = 10000 + worker * WORKER_SPAN
    for _ in range(WORKER_SPAN):
        port = base + next(_PORTS) % WORKER_SPAN
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port
    raise AssertionError("no free port in this worker's range")


def write_connection(w, **fields):
    doc = {
        "version": 1,
        "place": "here",
        "apps": ["cursor"],
        "pending": [],
        "route": "local",
        "port": own_port(),
        "set_up_on": SET_UP_ON,
    }
    doc.update(fields)
    path = connection_file(w)
    path.write_text(json.dumps(doc))
    path.chmod(0o600)
    return doc


def wait_for_connection(w, test, timeout=SOON):
    """The parsed connection.json once `test(doc)` holds (the file is written atomically; a half-written one is not read)."""
    from support_share import wait_until

    def seen():
        try:
            doc = read_connection(w)
        except (OSError, ValueError):
            return None
        return doc if test(doc) else None

    doc = wait_until(seen, timeout)
    assert doc, (
        f"connection.json never became what was waited for; it is: {connection_file(w).read_text() if connection_file(w).exists() else 'missing'}"
    )
    return doc


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


# ---------------------------------------------------------------- ports and pages


@contextlib.contextmanager
def held(port):
    """A plain socket listening on 127.0.0.1:`port`, as another program would; yields None when something else already holds the port."""
    sock = socket.socket()
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("127.0.0.1", port))
        sock.listen(128)
    except OSError:
        sock.close()
        yield None
        return
    try:
        yield sock
    finally:
        sock.close()


def page_port(t, timeout=SOON):
    assert t.read_until(PAGE.pattern, timeout), f"no Page line:\n{t.text}"
    return int(PAGE.search(t.text).group(1))


def snapshot(w):
    """What a run that must change nothing is compared against: every file under the home and the data folder, with its bytes."""
    out = {}
    for root in (w.home, w.data):
        for p in sorted(pathlib.Path(root).rglob("*")):
            out[str(p)] = p.read_bytes() if p.is_file() else None
    return out


def same_trees(w, before):
    after = snapshot(w)
    assert after == before, f"something was written: {sorted(set(after) ^ set(before)) or 'a file changed'}"
