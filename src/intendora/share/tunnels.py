"""The two tunnels: Tailscale (reading what the machine has, saying why Funnel cannot be used, running through it) and ngrok (the saved or own-account setup, the key file, the dead-key replacement, running through it)."""

import datetime
import functools
import getpass
import json
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile

from intendora import appconfig, seams
from intendora import guide_words as words
from intendora.share.base import (
    ACTIVE,
    AUTHTOKEN_LINE,
    BAD_DOMAIN,
    DETECT_TIMEOUT,
    DOMAIN_VARIABLE,
    EXIT_KEY_DEAD,
    EXIT_SETUP,
    HOST_NAME,
    NEEDS_SETUP,
    NGROK_FLOOR,
    PRIVATE_NGROK_CONFIG,
    SAY_FUNNEL_OFF,
    SAY_NGROK_OWN,
    SAY_NGROK_SAVED,
    SAY_PORT_BUSY,
    SAY_TAILNET,
    SAY_TAILSCALE,
    SAY_TAILSCALE_NOT_READY,
    TOKEN_VARIABLE,
    ngrok_install_words,
    note_change,
    tell,
)
from intendora.share.process import clean_env, free_port, run_both
from intendora.share.saved import read_hidden, read_saved, read_saved_domain, save, save_domain, setup

TAILSCALE_APP_BINARY = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"  # the Mac app's own command


def _funnel_state(exe, env=None, kind="funnel"):
    """'free', 'busy' (443 already served), 'off' (Funnel not switched on, with its link), 'denied' (this user may not) or 'unknown'.

    `kind` is "funnel" or "serve": the two read the same way.
    """
    try:
        out = subprocess.run([exe, kind, "status"], capture_output=True, text=True, timeout=DETECT_TIMEOUT, env=env)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown", None
    text = out.stdout + out.stderr
    if out.returncode != 0 and re.search(r"access denied|--operator", text, re.IGNORECASE):
        return "denied", None
    if out.returncode != 0:
        if re.search(r"not enabled|to enable", text, re.IGNORECASE):
            link = re.search(r"https://\S+", text)
            return "off", link.group(0) if link else "https://login.tailscale.com/admin/machines"
        return "unknown", None
    for found in re.finditer(r"https://[^\s/:]+(?::(\d+))?", text):
        if (found.group(1) or "443") == "443":
            return "busy", None
    return "free", None


def _tailscale_program():
    """(the program, the environment to run it in): `tailscale` on the PATH, else on a Mac the app's own command (it runs as a command line when asked)."""
    exe = shutil.which("tailscale")
    if exe:
        return exe, None
    app = seams.tailscale_app_binary(TAILSCALE_APP_BINARY)
    if sys.platform == "darwin" and os.path.exists(app):
        return app, {**os.environ, "TAILSCALE_BE_CLI": "1"}
    return None, None


def _funnel_allowed(me):
    """True or False when the status names this computer's capabilities, None when it does not say."""
    caps = me.get("CapMap") if isinstance(me, dict) else None
    if not isinstance(caps, dict):
        return None
    return any(key == "funnel" or key.endswith("/cap/funnel") for key in caps)


def _operator(exe, env):
    """On Linux, False when this user may not change Tailscale's serve settings (needs `sudo tailscale set --operator=<user>` once), else True.

    `status --json` carries no operator field (read on a real Linux server, 1 Dec), so this asks `serve status` and takes its refusal.
    """
    return _funnel_state(exe, env, "serve")[0] != "denied"


def read_tailscale(check_operator=True):
    """The one `tailscale status --json` of a run, as a dict: exe, env, name, ready, funnel_allowed, https_on, operator (None when unknown or not asked)."""
    exe, env = _tailscale_program()
    info = {
        "exe": exe,
        "env": env,
        "name": None,
        "ready": False,
        "funnel_allowed": None,
        "https_on": None,
        "operator": None,
    }
    if not exe:
        return info
    try:
        out = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=DETECT_TIMEOUT, env=env)
        data = json.loads(out.stdout)
        info["name"] = data["Self"]["DNSName"].rstrip(".")
        info["ready"] = data.get("BackendState") == "Running"
        info["funnel_allowed"] = _funnel_allowed(data["Self"])
        if "CertDomains" in data:
            info["https_on"] = bool(data["CertDomains"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired):
        info["name"], info["ready"] = None, False
    if info["ready"] and check_operator and sys.platform.startswith("linux"):
        info["operator"] = _operator(exe, env)
    return info


def _operator_line():
    try:
        user = getpass.getuser()
    except (KeyError, OSError):
        user = "<user>"
    return words.TS_NEEDS_OPERATOR.format(user=user)


def _tailscale_missing(info, forced, kind="funnel", quiet=False, closing=True):
    """True (and the plain lines said) when Tailscale cannot carry the address: Funnel not allowed (funnel only), HTTPS off, no operator.

    `closing` adds what happens next (a forced run: run it again; an automatic one: ngrok is used this time); the guide, which decides that itself, leaves it out.
    """
    say = (lambda *_a, **_k: None) if quiet else tell
    if kind == "funnel" and info["funnel_allowed"] is False:
        say(words.TS_FUNNEL_NOT_ALLOWED, err=forced)
        say(f"  {words.TS_FUNNEL_LINK}", err=forced)
    elif info["https_on"] is False:
        say(words.TS_HTTPS_OFF, err=forced)
    elif info["operator"] is False:
        say(_operator_line(), err=forced)
        return True
    else:
        return False
    if closing:
        say(words.TS_RUN_AGAIN if forced else words.TS_NGROK_THIS_TIME, err=forced)
    return True


def tailscale_blocker(info, forced, kind="funnel", quiet=False, closing=True):
    """What stands between this computer's Tailscale and the address, the plain line for it said: 'free', 'unknown' (443 not readable),
    'missing' (not allowed, HTTPS off, no operator), 'denied', 'off' (Funnel not switched on) or 'busy' (443 taken)."""
    say = (lambda *_a, **_k: None) if quiet else tell
    if _tailscale_missing(info, forced, kind, quiet, closing):
        return "missing"
    state, link = _funnel_state(info["exe"], info["env"], kind)
    if state == "denied":
        say(_operator_line(), err=forced)
    elif state == "off":
        say(f"{SAY_FUNNEL_OFF}\n  {link}", err=True)
    elif state == "busy":
        say(SAY_PORT_BUSY if kind == "funnel" else words.TS_SERVE_BUSY, err=forced)
    return state


def run_tailscale(forced, app, kind="funnel"):
    """An exit code when Tailscale decided the run, or None to go on to ngrok (only when not forced). `kind` "serve" is the private tailnet route."""
    info = read_tailscale()
    exe = info["exe"]
    if not exe:
        if forced:
            tell(
                "tailscale is not installed: install Tailscale (tailscale.com/download), sign in, then run again.",
                err=True,
            )
            return EXIT_SETUP
        return None
    if not info["ready"]:
        if forced:
            tell(SAY_TAILSCALE_NOT_READY, err=True)
            return EXIT_SETUP
        return None
    state = tailscale_blocker(info, forced, kind)
    if state == "off":
        return EXIT_SETUP
    if state in ("missing", "denied", "busy") or (state == "unknown" and not forced):
        return EXIT_SETUP if forced else None
    tell(SAY_TAILSCALE if kind == "funnel" else SAY_TAILNET)
    port = free_port()
    tunnel_env = {**clean_env(), "TAILSCALE_BE_CLI": "1"} if info["env"] else clean_env()
    name = "Tailscale Funnel" if kind == "funnel" else "Tailscale serve"
    return run_both(info["name"], [exe, kind, str(port)], tunnel_env, name, port, app, tunnel_first=True)


def funnel_ready(info, quiet=False):
    """True when Funnel can carry the address now; otherwise the one plain line for what is missing is said (none for a Tailscale not there)."""
    return bool(info["ready"]) and tailscale_blocker(info, False, "funnel", quiet, closing=False) == "free"


def _ngrok_config(exe):
    """The path of ngrok's own settings when they are valid and hold an authtoken (the token itself is never read out), else None."""
    try:
        out = subprocess.run([exe, "config", "check"], capture_output=True, text=True, timeout=DETECT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = re.search(r"at (.+?)\s*$", out.stdout.strip(), re.MULTILINE)
    if out.returncode != 0 or not found:
        return None
    path = pathlib.Path(found.group(1))
    try:
        text = path.read_text("utf-8")
    except OSError:
        return None
    return path if re.search(r"^\s*authtoken\s*:\s*\S+", text, re.MULTILINE) else None


def remembered_setup():
    """Intendora's own ngrok setup: both values in the environment or in share.json."""
    return bool(os.environ.get(TOKEN_VARIABLE) and os.environ.get(DOMAIN_VARIABLE)) or read_saved() is not None


def _ngrok_too_old(exe):
    """The version text of an ngrok older than the floor, else None (a version that cannot be read is let through)."""
    try:
        out = subprocess.run([exe, "version"], capture_output=True, text=True, timeout=DETECT_TIMEOUT)
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = re.search(r"(\d+)\.(\d+)\.(\d+)", out.stdout + out.stderr)
    if not found or tuple(int(n) for n in found.groups()) >= NGROK_FLOOR:
        return None
    return found.group(0)


def _ngrok_config_writer(path, token):
    """The step to run once ngrok has accepted `token`: ask once (K6) whether to put it on ngrok's own `authtoken:` line, and write it after a yes."""
    real = appconfig.resolve(path)

    def offer():
        now = datetime.datetime.now(datetime.UTC)
        backup = appconfig.backup_path(real, now)
        if not appconfig.ask_yes(words.K6.format(path=real, backup=backup)):
            tell(words.K7)
            return
        try:
            changed, count = AUTHTOKEN_LINE.subn(lambda m: m.group(1) + token, real.read_text("utf-8"), count=1)
            if not count:
                tell(words.K7)
                return
            made = appconfig.make_backup(real, now)
            appconfig.write_atomic(real, changed.encode("utf-8"), stat.S_IMODE(real.stat().st_mode) or 0o600)
        except OSError:
            tell(words.K7)
            return
        note_change(words.CHANGED_NGROK.format(path=real, backup=made))

    return offer


def _new_key_keeper(token, domain, place):
    """What keeps the new key where the dead one was, to run once ngrok has accepted it: share.json, or ngrok's own file (after a yes)."""
    if place == "saved":
        return lambda: save(token, domain)
    return None if place is None else _ngrok_config_writer(place, token)


def _then(*steps):
    """One hook that runs each of `steps` that is not None, or None when there is none."""
    steps = [step for step in steps if step is not None]
    return (lambda: [step() for step in steps][-1]) if steps else None


def _start_ngrok(exe, domain, token, app, on_started=None):
    """One run of Intendora and ngrok. The key reaches ngrok through its environment only: never an argument, never a file.

    ngrok 3 prefers the authtoken of its own config file over NGROK_AUTHTOKEN, so a key Intendora supplies would lose to a dead key saved there.
    With a key, ngrok is therefore given `--config=` a private file (this run's alone, mode 0600, `version: "3"` and nothing else) that is removed when the run ends.
    """
    port = free_port()
    env = clean_env(TOKEN_VARIABLE, DOMAIN_VARIABLE)
    argv = [exe, "http", f"--url={domain}", "--log=stdout", "--log-format=json", f"127.0.0.1:{port}"]
    if not token:
        return run_both(domain, argv, env, "ngrok", port, app, secret=token, on_started=on_started)
    env["NGROK_AUTHTOKEN"] = token
    with tempfile.TemporaryDirectory(prefix="intendora-ngrok-") as private:  # made 0700
        config = pathlib.Path(private) / "ngrok.yml"
        config.touch(mode=0o600)
        config.write_text(PRIVATE_NGROK_CONFIG, "utf-8")
        argv.insert(2, f"--config={config}")
        return run_both(domain, argv, env, "ngrok", port, app, secret=token, on_started=on_started)


def _replace_dead_key(exe, domain, place, app, typed=False, keep=None):
    """ngrok refused the key (ERR_NGROK_107): ask for the current one on a terminal, try the tunnel once more, keep the key once it works."""
    tell(words.K1_TYPED if typed else words.K1, err=True)
    if not sys.stdin.isatty():
        tell(words.K5, err=True)
        return EXIT_SETUP
    tell(words.K2)
    token = read_hidden(words.K3 + " ").strip()
    if not token:
        tell("ngrok_authtoken: the authtoken cannot be empty.", err=True)
        return EXIT_SETUP
    keeper = _new_key_keeper(token, domain, place)
    code = _start_ngrok(exe, domain, token, app, on_started=_then(None if place == "saved" else keep, keeper))
    if code == EXIT_KEY_DEAD:
        tell(words.K1_TYPED, err=True)
        tell(words.K4, err=True)
        return EXIT_SETUP
    return code


def _ngrok_run(exe, domain, token, place, app, typed=False, keep=None):
    """`keep` saves what was typed this run; it runs only once ngrok says `started tunnel`, so a stop before leaves nothing written."""
    code = _start_ngrok(exe, domain, token, app, on_started=keep)
    return _replace_dead_key(exe, domain, place, app, typed, keep) if code == EXIT_KEY_DEAD else code


def _ngrok_own_account(exe, config, app):
    """The ngrok account already on this computer: ask for the static domain once, remember it."""
    tell(SAY_NGROK_OWN)
    domain = read_saved_domain()
    keep = None
    if not domain:
        if not sys.stdin.isatty():
            tell(NEEDS_SETUP.format(what="domain", token=TOKEN_VARIABLE, domain=DOMAIN_VARIABLE), err=True)
            return EXIT_SETUP
        tell(words.STATIC_DOMAIN)
        domain = appconfig.read_line("ngrok domain: ").strip()
        if not HOST_NAME.match(domain):
            tell(BAD_DOMAIN, err=True)
            return EXIT_SETUP
        keep = functools.partial(save_domain, domain)
    return _ngrok_run(exe, domain, None, config, app, keep=keep)


def run_ngrok(args, auto=False):
    exe = shutil.which("ngrok")
    if not exe:
        tell(f"ngrok is not installed. Install it, then run it again:\n{ngrok_install_words()}", err=True)
        if ACTIVE.hooks is not None and ACTIVE.hooks.on_ngrok_missing:
            ACTIVE.hooks.on_ngrok_missing()
        return EXIT_SETUP
    old = _ngrok_too_old(exe)
    if old:
        tell(words.NGROK_TOO_OLD.format(version=old), err=True)
        tell(ngrok_install_words(), err=True)
        return EXIT_SETUP
    config = None if remembered_setup() else _ngrok_config(exe)
    if config:
        return _ngrok_own_account(exe, config, args.app)
    remembered = remembered_setup()
    if remembered:
        tell(SAY_NGROK_SAVED)
    got = setup(args, easiest=auto and not remembered)
    if isinstance(got, int):
        return got
    token, domain, to_save, place = got
    keep = functools.partial(save, token, domain) if to_save else None
    return _ngrok_run(exe, domain, token, place, args.app, typed=to_save, keep=keep)


def remembered_domain_on_account():
    exe = shutil.which("ngrok")
    return bool(exe and read_saved_domain() and _ngrok_config(exe))


def ngrok_found():
    """True when an ngrok that can run Intendora's tunnel has an account on this computer (or Intendora has its own saved setup)."""
    exe = shutil.which("ngrok")
    return bool(exe and not _ngrok_too_old(exe) and (remembered_setup() or _ngrok_config(exe)))


def ngrok_settled():
    """True when a remembered ngrok route can run with no question: both saved values, or the saved domain on the account here."""
    return remembered_setup() or remembered_domain_on_account()
