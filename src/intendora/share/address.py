"""Asking the own domain whether it answers yet, and the run on a domain the person owns."""

import os
import select
import sys
import threading
import time
import urllib.error
import urllib.request

from intendora import guide_words as words
from intendora import seams
from intendora.share.base import ACTIVE, CHANGES, CHECK_PATH, DETECT_TIMEOUT, SLOW_AFTER, WAIT_STEP, say_changes, tell
from intendora.share.process import Run, start_child, watch


def address_answers(address):
    """True when `address` (an https base; or the test seam's base) answers 200 on the connector's well-known path, in DETECT_TIMEOUT seconds."""
    base = seams.address_check_base(address)
    try:
        with urllib.request.urlopen(base + CHECK_PATH, timeout=DETECT_TIMEOUT) as answer:
            return answer.status == 200
    except (OSError, ValueError, urllib.error.URLError):
        return False


def _return_pressed(stop, seconds):
    """True when a line is typed within `seconds` (read without blocking, so the wait can end by itself); False after a stop or the time."""
    end = time.monotonic() + seconds
    can_read = os.name == "posix" and sys.stdin.isatty()
    while time.monotonic() < end and not stop.is_set():
        if can_read and select.select([sys.stdin.fileno()], [], [], 0.2)[0]:
            os.read(sys.stdin.fileno(), 4096)
            return True
        if not can_read:
            stop.wait(0.2)
    return False


def _wait_for_domain(run, domain, stop):
    """Ask the own domain every WAIT_STEP seconds until it answers or Return is pressed; explain once after the slow threshold; then release the run."""
    slow_after = seams.proxy_slow_after(SLOW_AFTER)
    began, explained = time.monotonic(), False
    while not stop.is_set():
        if address_answers(f"https://{domain}"):
            tell(words.PROXY_OK)
            break
        if not explained and time.monotonic() - began >= slow_after:
            explained = True
            tell(words.PROXY_SLOW)
        if _return_pressed(stop, WAIT_STEP):
            tell(words.PROXY_SKIPPED)
            break
    if not stop.is_set():
        run.release()


def run_own_domain(domain, public_port, app, hooks, wait):
    """Intendora with no tunnel: the person's own reverse proxy sends `https://<domain>` to `public_port`.

    With `wait` the domain is asked until it answers (or Return skips the check) before the app's steps are said; a remembered start does not wait.
    """
    CHANGES.clear()
    ACTIVE.hooks = hooks
    stop = threading.Event()
    try:
        run = Run(domain, app, held=wait)
        start = start_child(run, public_port)
        if wait:
            threading.Thread(target=_wait_for_domain, args=(run, domain, stop), daemon=True).start()
        code = watch((start,), "")
        if not hooks.changes_said:
            say_changes()
        return code
    finally:
        stop.set()
        ACTIVE.hooks = None
