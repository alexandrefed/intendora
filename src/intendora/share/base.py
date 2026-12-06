"""What is said and what is shared in a connect run: the words and fixed values (exit codes, what is said to the person, the ngrok and Tailscale settings), the hooks the guide hands in, the run in progress, and the files it wrote (said at the end)."""

import re
import shutil
import sys
import types

from intendora import guide_words as words

EXIT_SETUP = 2


EXIT_STOPPED = 1


# not an exit code: `watch` says ngrok refused the key (ERR_NGROK_107); the caller asks for a new one
EXIT_KEY_DEAD = -107


PRIVATE_NGROK_CONFIG = 'version: "3"\n'  # all the settings ngrok reads when Intendora supplies the key


NGROK_FLOOR = (3, 16, 0)  # `--url` does not exist below this ngrok


DETECT_TIMEOUT = 5  # seconds a detection command may take


SLOW_AFTER = 60


WAIT_STEP = 2  # seconds between two asks of the own domain


CHECK_PATH = "/.well-known/oauth-protected-resource/mcp"


SETUP_FILE = "share.json"


TOKEN_VARIABLE = "INTENDORA_NGROK_AUTHTOKEN"


DOMAIN_VARIABLE = "INTENDORA_NGROK_DOMAIN"


HOST_NAME = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$", re.IGNORECASE)


# Lines of Intendora's own start that share replaces with its own words.
SAID_BY_SHARE = (
    "Point your tunnel at",
    "Public address for cloud AIs",
    "Name the connector",
    "When your AI app opens",
    "Press Control-C",
    "To connect an AI",
    "The connector for AIs",
    "On your phone",
)


PHONE_LINE = (
    "On your phone, open {url}/ and sign in with the code this terminal shows; then add it to your home screen."
)


SAY_NGROK_SAVED = "Using ngrok (the setup Intendora saved)"


SAY_TAILSCALE = "Using your Tailscale (Funnel): the address stays the same every time"


SAY_NGROK_OWN = "Using your ngrok account; Intendora gets its own address on it"


SAY_EASIEST = (
    "No Tailscale or ngrok is set up yet. ngrok is the easiest stable option: "
    "a free account gives you one address that never changes."
)


SAY_ALREADY_TAILSCALE = "Already use Tailscale? Start it and run it again."


SAY_FUNNEL_OFF = (
    "Tailscale Funnel is not switched on for your tailnet yet. Open this link once, switch it on, then run it again:"
)


SAY_TAILNET = "Using your Tailscale privately: only your own devices can open the address"


SAY_PORT_BUSY = (
    "Tailscale already serves something on port 443 of this computer, so Funnel is not used: it would replace it."
)


SAY_TAILSCALE_NOT_READY = "Tailscale is not running or not signed in. Start it and sign in, then run it again."


SAY_NGROK_BUSY = (
    "Your ngrok account is already in use by another program (the free plan allows one at a time). "
    "Stop it, or use Tailscale: intendora connect --tailscale"
)


SAY_DOMAIN_BUSY = "That ngrok address is already in use by another tunnel. Stop it, or use Tailscale."


# ngrok's own error codes that mean "another tunnel", not "your setup is wrong".
NGROK_BUSY = {"ERR_NGROK_108": SAY_NGROK_BUSY, "ERR_NGROK_334": SAY_DOMAIN_BUSY}


NGROK_BREW = "  macOS or Linux (Homebrew): brew install ngrok\n  Windows: winget install ngrok.ngrok\n  Anywhere else: ngrok.com/download"


NGROK_NO_BREW = (
    "  Download ngrok from ngrok.com/download, unzip it, and move the file named ngrok into /usr/local/bin "
    "(in a terminal: sudo mv ngrok /usr/local/bin/), or into ~/.local/bin.\n"
    "  Homebrew users: brew install ngrok (if `brew` is not found, Homebrew is missing: use the download above).\n"
    "  Windows: winget install ngrok.ngrok"
)


def ngrok_install_words():
    """How to install ngrok here: the one-line Homebrew way only where `brew` exists, else the download and where its file goes."""
    return NGROK_BREW if sys.platform not in ("darwin", "linux") or shutil.which("brew") else NGROK_NO_BREW


NEEDS_SETUP = "share_needs_setup: no ngrok {what} is saved. Set {token} and {domain}, or run `intendora connect` in a terminal to be asked."


BAD_DOMAIN = (
    "ngrok_domain: the domain is a bare host name such as quiet-otter-17.ngrok-free.dev "
    "(no https://, no slash, no spaces)."
)


AUTHTOKEN_LINE = re.compile(r"^(\s*authtoken\s*:\s*)(\S+)", re.MULTILINE)


PAGE_PORT = re.compile(r"Page: http://127\.0\.0\.1:(\d+)/")


CHANGES = []  # (text) of each file this run wrote, said at the end


class WebHooks:
    """What the guide asks of a web run: whether to print the app's steps and closing line, and two callbacks.

    `on_address(port)` is called when the address has been printed (the port is the one the start child serves), `on_connected()` when
    the start child says "Connected". With hooks given, the "What Intendora changed" block is printed at "Connected", before the closing line.
    `remote` (an app on the person's own computer) has `steps(url)` and `after(url)`, the lines to say in place of a web AI's; `remembered`
    says the run was started from `connection.json` (a busy ngrok may then be one of our own earlier runs).
    """

    def __init__(
        self,
        steps=True,
        after=True,
        on_address=None,
        on_connected=None,
        remote=None,
        remembered=False,
        on_ngrok_missing=None,
        awake=False,
    ):
        self.on_ngrok_missing, self.awake = on_ngrok_missing, awake
        self.steps, self.after = steps, after
        self.on_address, self.on_connected = on_address, on_connected
        self.remote, self.remembered = remote, remembered
        self.changes_said = False


ACTIVE = types.SimpleNamespace(hooks=None)  # the WebHooks of the run in progress, or None (`connect <web app>` as such)


def tell(text, err=False):
    print(text, file=sys.stderr if err else sys.stdout, flush=True)


def note_change(text):
    """Remember a file this run wrote, to say how to undo it at the end; the guide adds its lines here too."""
    if text not in CHANGES:
        CHANGES.append(text)


def say_changes():
    """What this run wrote, and how to undo each (nothing is printed when it wrote nothing)."""
    if CHANGES:
        tell(words.CHANGED_HEAD)
        for line in CHANGES:
            tell(f"  {line}")
