"""`connect --check`: what Intendora detects on this computer, one line per item. It only reads: no file, no setting, no app is changed."""

import getpass
import re
import shutil
import subprocess
import sys

from intendora import guide, service
from intendora.cli.connect import ALL_APPS
from intendora.share import tunnels
from intendora.share.base import DETECT_TIMEOUT

FOUND, NOT_FOUND, NOT_CHECKED = "found", "not found", "not checked"


def _line(item, verdict, detail=""):
    return f"{item}: {verdict}" + (f" ({detail})" if detail else "")


def _flag(item, value, detail=""):
    """found / not found for a True / False; not checked when the answer is None."""
    if value is None:
        return _line(item, NOT_CHECKED)
    return _line(item, FOUND if value else NOT_FOUND, detail if value else "")


def _names(keys):
    return ", ".join(ALL_APPS.get(k, k) for k in keys)


def _apps_line():
    seen = guide.detect()
    keys = [k for k in ALL_APPS if seen.get(k)]
    return _line("AI apps", FOUND, _names(keys)) if keys else _line("AI apps", NOT_FOUND)


def _tailscale_lines():
    info = tunnels.read_tailscale()
    if not info["exe"]:
        yield _line("Tailscale", NOT_FOUND)
    else:
        yield _line("Tailscale", FOUND, info["name"] if info["ready"] else "installed, not running")
    running = bool(info["exe"] and info["ready"])
    yield _flag("Tailscale Funnel", info["funnel_allowed"] if running else None)
    yield _flag("Tailscale HTTPS", info["https_on"] if running else None)
    yield _flag("Tailscale operator", info["operator"] if running else None)


def _ngrok_lines():
    exe = shutil.which("ngrok")
    if not exe:
        yield _line("ngrok version", NOT_FOUND)
        yield _line("ngrok account", NOT_FOUND)
        return
    try:
        out = subprocess.run([exe, "version"], capture_output=True, text=True, timeout=DETECT_TIMEOUT)
        found = re.search(r"\d+\.\d+\.\d+", out.stdout + out.stderr)
    except (OSError, subprocess.TimeoutExpired):
        found = None
    yield _line("ngrok version", FOUND, found.group(0)) if found else _line("ngrok version", NOT_CHECKED)
    own = tunnels.remembered_setup()
    yield _flag("ngrok account", own or tunnels.ngrok_found(), "saved by Intendora" if own else "")


def _proxy_line():
    name = "Caddy" if shutil.which("caddy") else "nginx" if shutil.which("nginx") else None
    return _line("Reverse proxy", FOUND, name) if name else _line("Reverse proxy", NOT_FOUND)


def _service_lines():
    manager = service.manager_found()
    kind = "launchd" if sys.platform == "darwin" else "systemd (user)"
    yield _flag("Service manager", manager, kind)
    if not sys.platform.startswith("linux") or not manager:
        yield _line("Linger", NOT_CHECKED)
        return
    yield _flag("Linger", service.linger_on(getpass.getuser()), "on")


def _remembered_lines():
    doc = guide.read_connection()
    if doc is None:
        yield _line("Remembered connection", NOT_FOUND)
        yield _line("Apps pending", NOT_FOUND)
        return
    yield _line("Remembered connection", FOUND, f"{doc['route']} route, set up on {doc['set_up_on']}")
    pending = doc["pending"]
    yield _line("Apps pending", FOUND, _names(pending)) if pending else _line("Apps pending", NOT_FOUND)


def check_command():
    """Print the detection table; always exit 0."""
    node = shutil.which("node")
    npx = shutil.which("npx")
    lines = [
        _apps_line(),
        _flag("Node", bool(node), node),
        _flag("npx", bool(npx), npx),
        *_tailscale_lines(),
        *_ngrok_lines(),
        _proxy_line(),
        *_service_lines(),
        *_remembered_lines(),
    ]
    print("\n".join(lines))
    return 0
