"""The ngrok setup Intendora saves for the next run (`share.json`, mode 600) and the questions that fill it."""

import getpass
import json
import os
import sys

from intendora import appconfig
from intendora import guide_words as words
from intendora import home as home_mod
from intendora.share.base import (
    BAD_DOMAIN,
    DOMAIN_VARIABLE,
    EXIT_SETUP,
    HOST_NAME,
    NEEDS_SETUP,
    SAY_ALREADY_TAILSCALE,
    SAY_EASIEST,
    SETUP_FILE,
    TOKEN_VARIABLE,
    note_change,
    tell,
)


def setup_path():
    return home_mod.data_home() / SETUP_FILE


def read_saved():
    try:
        data = json.loads(setup_path().read_text("utf-8"))
    except (OSError, ValueError):
        return None
    token, domain = data.get("ngrok_authtoken"), data.get("ngrok_domain")
    return (token, domain) if isinstance(token, str) and isinstance(domain, str) and token and domain else None


def read_saved_domain():
    """The domain alone, kept for an ngrok account that was already on this computer."""
    try:
        domain = json.loads(setup_path().read_text("utf-8")).get("ngrok_domain")
    except (OSError, ValueError, AttributeError):
        return None
    return domain if isinstance(domain, str) and HOST_NAME.match(domain) else None


def save_domain(domain):
    path = setup_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"ngrok_domain": domain}), "utf-8")
    os.chmod(path, 0o600)
    note_change(words.CHANGED_SHARE.format(path=path))


def save(token, domain):
    path = setup_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"ngrok_authtoken": token, "ngrok_domain": domain}, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    note_change(words.CHANGED_SHARE.format(path=path))


def read_hidden(prompt):
    """Read one line without echo. Unlike getpass it does not throw away what was typed ahead on the terminal."""
    try:
        import termios

        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
    except (ImportError, OSError, ValueError):
        return getpass.getpass(prompt)
    new = list(old)
    new[3] &= ~termios.ECHO
    try:
        termios.tcsetattr(fd, termios.TCSADRAIN, new)
        print(prompt, end="", flush=True)
        try:
            line = appconfig.read_line()
        except EOFError:
            line = ""
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        print(flush=True)
    return line


def _ask(easiest=False):
    """The first run on a terminal: where to get the two values, then ask for them (the token is not echoed)."""
    if easiest:
        tell(SAY_EASIEST)
        tell(SAY_ALREADY_TAILSCALE)
    for line in (words.N1, words.N2, words.N3, words.N4, words.N5):
        tell(line)
    token = read_hidden("ngrok authtoken (not shown): ").strip()
    domain = appconfig.read_line("ngrok domain: ").strip()
    return token, domain


def setup(args, easiest=False):
    """(token, domain, to_save, place) or an exit code when the setup cannot be had.

    `place` says where a key that ngrok refuses is replaced: "saved" (Intendora's own share.json) or None (it came from the environment).
    """
    token, domain = os.environ.get(TOKEN_VARIABLE), os.environ.get(DOMAIN_VARIABLE)
    to_save, place = args.save, "saved" if args.save else None
    if not (token and domain):
        saved = read_saved()
        if saved:
            token, domain = saved
            to_save, place = False, "saved"
        elif sys.stdin.isatty():
            token, domain = _ask(easiest)
            to_save, place = True, "saved"
        else:
            tell(NEEDS_SETUP.format(what="setup", token=TOKEN_VARIABLE, domain=DOMAIN_VARIABLE), err=True)
            return EXIT_SETUP
    if not token:
        tell("ngrok_authtoken: the authtoken cannot be empty.", err=True)
        return EXIT_SETUP
    if not HOST_NAME.match(domain):
        tell(BAD_DOMAIN, err=True)
        return EXIT_SETUP
    return token, domain, to_save, place
