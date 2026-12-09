"""Own sign-in: the AI app pairs with Intendora using a code shown on the terminal of the running program, with no outside account.

`OwnSignin` holds the settings of that mode, built once and never changed. The rule: whatever has to be shown to the person goes through `show` alone, never through logging.
"""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_REDIRECT_HOSTS = (
    "claude.ai",
    "claude.com",
    "chatgpt.com",
    "oauth-redirect.googleusercontent.com",
    "vertexaisearch.cloud.google.com",
    "grok.com",
    "console.x.ai",
    "perplexity.ai",
    "www.perplexity.ai",
    "enterprise.perplexity.ai",
    "callback.mistral.ai",
)
PAIRING_APPROVES_WRITES = True
SCOPE = "intendora"


def print_line(line: str) -> None:
    print(line, flush=True)


@dataclass(frozen=True)
class OwnSignin:
    base_url: str
    state_dir: Path
    show: Callable[[str], None] = print_line
    redirect_hosts: tuple[str, ...] = DEFAULT_REDIRECT_HOSTS
    clock: Callable[[], float] = field(default=time.time)
    code_log: Path | None = (
        None  # the owner-only file that also gets each sign-in code line; when None, no file is written
    )
