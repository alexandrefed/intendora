"""A thin wrapper over a Relate store (relate-db): Cypher with parameters, rows as dicts, and transactions.

Relate connections are thread-affine (opened and used on one thread only), so the wrapper opens the connection
on one dedicated thread, the owner thread, and runs every call there. Any thread may call query(), transaction()
and close(); there is one connection per store folder.

transaction(work) is architecture AD-3: `work(tx)` runs on the owner thread with autocommit off; every
`tx.query(...)` it makes commits together when `work` returns, or rolls back together if anything raises.
"""

import queue
import threading

import relate


class StoreLocked(Exception):  # noqa: N818
    """Another process holds the store folder."""


class Tx:
    """The handle `work` receives inside a transaction. Only valid while `work` runs, on the owner thread."""

    def __init__(self, db):
        self._db = db

    def query(self, cypher, params=None):
        return [dict(row) for row in self._db.execute(cypher, params or {})]


class Store:
    def __init__(self, path, read_only=False):
        self.path = path
        self._jobs = queue.Queue()
        self._db = None
        ready = queue.Queue()
        self._thread = threading.Thread(
            target=self._run, args=(str(path), ready, read_only), name="relate-owner", daemon=True
        )
        self._thread.start()
        err = ready.get()
        if err is not None:
            if isinstance(err, relate.OperationalError) and "locked" in str(err).lower():
                raise StoreLocked(str(err)) from err
            raise err

    def _run(self, path, ready, read_only):
        try:
            self._db = relate.connect(path, read_only=read_only)
        except BaseException as e:  # reported to the opener
            ready.put(e)
            return
        ready.put(None)
        while True:
            job = self._jobs.get()
            if job is None:
                break
            fn, out = job
            try:
                out.put((True, fn()))
            except BaseException as e:
                out.put((False, e))

    def _call(self, fn):
        out = queue.Queue()
        self._jobs.put((fn, out))
        ok, value = out.get()
        if ok:
            return value
        raise value

    def query(self, cypher, params=None):
        """Run Cypher with $parameters on its own; returns a list of dicts keyed by the RETURN aliases."""
        return self._call(lambda: [dict(row) for row in self._db.execute(cypher, params or {})])

    def transaction(self, work):
        """Run `work(tx)` as one transaction. Returns what `work` returns; on any error, nothing is kept."""

        def run():
            db = self._db
            db.autocommit = False
            try:
                result = work(Tx(db))
                db.commit()
                return result
            except BaseException:
                db.rollback()
                raise
            finally:
                db.autocommit = True

        return self._call(run)

    def flushed(self, work):
        """Run `work(tx)` on the owner thread right after a flush, with autocommit on and no other job running.

        Nothing else touches the store while `work` runs, so a copy of the store folder made inside it is whole.
        Returns what `work` returns; an error in it reaches the caller and the store keeps answering.
        """

        def run():
            self._db.flush()
            return work(Tx(self._db))

        return self._call(run)

    def close(self):
        if not self._thread.is_alive():
            return
        try:
            self._call(self._db.close)
        finally:
            self._jobs.put(None)
            self._thread.join(5)


def open_store(path, read_only=False):
    """Open (or create) the Relate store folder at `path`. Raises StoreLocked when another process holds it.

    With `read_only=True` the store loads once, refuses every write and changes no file; a folder that is not a store
    raises relate.Error and nothing is created.
    """
    return Store(path, read_only=read_only)
