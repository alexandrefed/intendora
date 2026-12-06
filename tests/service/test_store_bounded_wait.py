"""A stuck database call no longer freezes every caller for ever.

`Store._call` waited on the owner thread with no limit, so one call that never returned held the whole app. The connection now
carries a statement timeout, and a caller waits a bounded time and gets a clear error saying whether its work was kept.
"""

import threading
import time

import pytest

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    yield s
    s.close()


def test_the_connection_has_a_statement_timeout(store):
    seconds = store.flushed(lambda tx: tx._db.statement_timeout)
    assert seconds == mod("store").STATEMENT_TIMEOUT and seconds > 0


def test_a_caller_behind_a_stuck_call_gets_a_clear_error_in_bounded_time(store, monkeypatch):
    st = mod("store")
    monkeypatch.setattr(st, "CALL_WAIT", 0.5)
    release, started = threading.Event(), threading.Event()
    blocker = threading.Thread(target=lambda: store.flushed(lambda _tx: (started.set(), release.wait(20))))
    blocker.start()
    assert started.wait(5)
    try:
        t = time.perf_counter()
        with pytest.raises(st.StoreBusyError) as caught:
            store.query("MATCH (n) RETURN count(n) AS n")
        assert time.perf_counter() - t < 3
        assert "nothing was written" in str(caught.value)
    finally:
        release.set()
        blocker.join(10)
    assert store.query("RETURN 1 AS one") == [
        {"one": 1}
    ]  # the store answers again, and the abandoned query did not run late


def test_a_write_that_gave_up_waiting_does_not_run_later(store, monkeypatch):
    st = mod("store")
    monkeypatch.setattr(st, "CALL_WAIT", 0.5)
    release, started, ran = threading.Event(), threading.Event(), []
    blocker = threading.Thread(target=lambda: store.flushed(lambda _tx: (started.set(), release.wait(20))))
    blocker.start()
    assert started.wait(5)
    try:
        with pytest.raises(st.StoreBusyError):
            store.transaction(lambda _tx: ran.append(1))
    finally:
        release.set()
        blocker.join(10)
    store.query("RETURN 1 AS one")  # by now the owner thread has passed the abandoned job
    assert ran == []
