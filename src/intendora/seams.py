"""The environment variables that exist only so a test can run the real command against a stand-in.

Each one replaces something the shipped code cannot be given any other way: the checks start `intendora share`,
`intendora start` or `intendora service` as a child process and watch what it prints, so a function argument cannot
reach the code under test, and a command-line flag would be a test-only switch in the public interface. An environment
variable crosses the process boundary. They are read here and nowhere else, one function each, at each call (never
cached), and each returns `default` when the variable is unset or empty. None is a setting for a person to use.
"""

import os

START_COMMAND = "INTENDORA_SHARE_START_COMMAND"
ADDRESS_CHECK_BASE = "INTENDORA_ADDRESS_CHECK_BASE"
PROXY_SLOW_AFTER = "INTENDORA_PROXY_SLOW_AFTER"
TAILSCALE_APP_BINARY = "INTENDORA_TAILSCALE_APP_BINARY"
SERVICE_HEALTH_WAIT = "INTENDORA_SERVICE_HEALTH_WAIT"


def share_start_command(default=None):
    """The command line (shell-quoted words) `intendora share` starts in place of `intendora start`; a stand-in that prints a known banner."""
    return os.environ.get(START_COMMAND) or default


def address_check_base(default):
    """The base URL the own-address check asks in place of `https://<host>`; a local stand-in server, since a test cannot own a public domain."""
    return os.environ.get(ADDRESS_CHECK_BASE) or default


def proxy_slow_after(default):
    """Seconds before `share` says the proxy is slow; a test sets 1 instead of waiting the real minute."""
    return float(os.environ.get(PROXY_SLOW_AFTER) or default)


def tailscale_app_binary(default):
    """The Tailscale command to run when none is on the PATH; a test points it at nothing so the real Mac app is never reached."""
    return os.environ.get(TAILSCALE_APP_BINARY) or default


def service_health_wait(default):
    """Seconds `intendora service` waits for the started service to answer; a test shortens it. A malformed value gives `default`."""
    try:
        return float(os.environ.get(SERVICE_HEALTH_WAIT) or default)
    except ValueError:
        return default
