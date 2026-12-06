"""The one place a browser test polls from Python (the only fixed `time.sleep` left in the polling helpers).

Not a test file (pytest does not collect it). Every wait here is a CONDITION with a deadline, never a guess at how long something takes:

    poll_until(fn, seconds=3.0, step=0.05, page=None) -> True when `fn()` turned true within `seconds`, else False (one last look at the deadline); with `page` each step gives Playwright a turn, so request events arrive
    poll_value(fn, seconds=3.0, step=0.1)           -> the first true value `fn()` returned, else the last value it returned
    poll_settled(read, hold, seconds, step, same)   -> the value `read()` held unchanged (by `same`, equal by default) for `hold` seconds (the last value when time runs out, or an AssertionError naming `what` when given)
    poll_quiet(state, quiet, seconds, step, busy, each) -> True once `state()` has not changed (and `busy()` is false) for `quiet` seconds
    watch_for(page, bad, seconds, step)             -> True when `bad()` turned true inside the window (a 'nothing may happen' proof; the test then asserts)
    let_the_dom_settle(page, quiet, seconds)        -> True once the DOM changed nowhere for `quiet` seconds (a patch has been painted)
    let_the_page_idle(page)                         -> two animation frames, then the network idle: the proof step before 'nothing was sent'
"""

import contextlib
import time


def poll_until(fn, seconds=3.0, step=0.05, page=None):
    """With `page`, each poll step is a Playwright call (`wait_for_timeout`), so the page's request events are delivered while the test waits; without it, a plain sleep."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if fn():
            return True
        if page is not None:
            page.wait_for_timeout(step * 1000)
        else:
            time.sleep(step)  # the poll step of this helper, not a fixed wait in a test
    return bool(fn())


def poll_value(fn, seconds=3.0, step=0.1):
    end = time.monotonic() + seconds
    value = fn()
    while not value and time.monotonic() < end:
        time.sleep(step)  # the poll step of this helper
        value = fn()
    return value


def poll_settled(read, hold=0.2, seconds=3.0, step=0.04, same=lambda a, b: a == b, what=None):
    end = time.monotonic() + seconds
    last, since = read(), time.monotonic()
    while time.monotonic() < end:
        time.sleep(step)  # the poll step of this helper
        value = read()
        if not same(value, last):
            last, since = value, time.monotonic()
        elif time.monotonic() - since >= hold:
            return value
    if what:
        raise AssertionError(f"{what} (last {last})")
    return last


def poll_quiet(state, quiet=0.3, seconds=10.0, step=0.05, busy=lambda: False, each=lambda: None):
    """True once `state()` stayed the same, and `busy()` stayed false, for `quiet` seconds; False when that never happened within `seconds`.

    `each()` runs every round before the look (a Playwright call, so the page's request events are delivered)."""
    end = time.monotonic() + seconds
    each()
    last, since = state(), time.monotonic()
    while time.monotonic() < end:
        time.sleep(step)  # the poll step of this helper
        each()
        value = state()
        if value != last or busy():
            last, since = value, time.monotonic()
        elif time.monotonic() - since >= quiet:
            return True
    return False


def watch_for(page, bad, seconds, step=0.05):
    """A 'nothing may happen' window that is the test's subject: look every `step` (with a Playwright call, so request events arrive) until `bad()` turns true or `seconds` pass.

    Returns whether it happened; the test asserts its own message right after."""
    return poll_until(bad, seconds, step, page=page)


def let_the_page_idle(page):
    """For a 'nothing is sent' proof: two animation frames, then the network quiet, so a late request would already be in the page's log."""
    page.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    from playwright.sync_api import TimeoutError as PlaywrightTimeout

    with contextlib.suppress(
        PlaywrightTimeout
    ):  # a request the test itself holds back keeps the network busy: not a failure
        page.wait_for_load_state("networkidle", timeout=1500)


DOM_COUNTER = """() => {
  if (!window.__domChanges) {
    window.__domChanges = 0;
    new MutationObserver((list) => { window.__domChanges += list.length; }).observe(document.body, {subtree: true, childList: true, attributes: true, characterData: true});
  }
  return window.__domChanges;
}"""


def let_the_dom_settle(page, quiet=0.15, seconds=3.0):
    """The page has finished painting what it was told to: the DOM changed nowhere for `quiet` seconds (the condition is the DOM, not a guess at the answer's time)."""
    return poll_quiet(lambda: page.evaluate(DOM_COUNTER), quiet=quiet, seconds=seconds, step=0.03)
