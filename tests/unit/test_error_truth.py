"""An unexpected error never says "Nothing was written" when a write may have landed, and always logs its traceback.
An error raised inside a transaction that rolled back, with no commit during the call, keeps "Nothing was written"; one raised after a
commit (or with no transaction to vouch for it) says it may or may not have been saved and tells the AI to read it back first.
"""

import logging

import pytest
from starlette.testclient import TestClient

from conftest import mod

MAYBE = "may or may not have been saved"


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "store"))
    yield s
    s.close()


def body_of(exc, **kw):
    return mod("ops.result").error_body(exc, **kw)["error"]


def test_an_error_nobody_vouches_for_may_have_been_saved(caplog):
    with caplog.at_level(logging.ERROR, logger="intendora.errors"):
        err = body_of(RuntimeError("the disk melted"))
    assert err["code"] == "internal" and MAYBE in err["message"] and "Nothing was written" not in err["message"]
    assert err["nothing_written"] is False and "read" in err["fix"].lower()
    assert any(r.exc_info and "the disk melted" in str(r.exc_info[1]) for r in caplog.records)


def test_an_error_inside_a_rolled_back_transaction_keeps_nothing_was_written(store):
    def work(_tx):
        raise RuntimeError("before any write")

    with pytest.raises(RuntimeError) as seen:
        store.transaction(work)
    err = body_of(seen.value, committed=store.commits != 0)
    assert "Nothing was written" in err["message"] and err["nothing_written"] is True


def test_the_same_error_after_a_commit_in_the_call_says_it_may_have_been_saved(store):
    before = store.commits
    store.transaction(lambda tx: tx.query("MATCH (n) RETURN count(n) AS c"))  # one commit
    with pytest.raises(RuntimeError) as seen:
        store.transaction(lambda _tx: (_ for _ in ()).throw(RuntimeError("second step failed")))
    err = body_of(seen.value, committed=store.commits != before)
    assert MAYBE in err["message"] and err["nothing_written"] is False


def test_the_web_door_tells_the_truth_both_ways(store, monkeypatch, caplog):
    webapp = mod("web.app")

    def after_commit(st, _body, **_kw):
        st.transaction(lambda tx: tx.query("MATCH (n) RETURN count(n) AS c"))
        raise RuntimeError("failed after the commit")

    def before_write(st, _body, **_kw):
        def work(_tx):
            raise RuntimeError("failed before any write")

        st.transaction(work)

    monkeypatch.setitem(webapp.OPERATIONS, "boom_after_commit", after_commit)
    monkeypatch.setitem(webapp.OPERATIONS, "boom_before_write", before_write)
    client = TestClient(webapp.create_app(store, allowed_hosts=["testserver"]), raise_server_exceptions=False)
    headers = {"Intendora-Client": "cli"}
    with caplog.at_level(logging.ERROR, logger="intendora.errors"):
        late = client.post("/api/ops/boom_after_commit", json={}, headers=headers)
        early = client.post("/api/ops/boom_before_write", json={}, headers=headers)
    assert late.status_code == 500 and MAYBE in late.json()["error"]["message"]
    assert late.json()["error"]["nothing_written"] is False
    assert early.status_code == 500 and "Nothing was written" in early.json()["error"]["message"]
    logged = [str(r.exc_info[1]) for r in caplog.records if r.exc_info]
    assert "failed after the commit" in logged and "failed before any write" in logged


def _grid_client(store):
    webapp = mod("web.app")
    return webapp, TestClient(webapp.create_app(store, allowed_hosts=["testserver"]), raise_server_exceptions=False)


def test_a_bug_in_the_grid_read_is_a_logged_500_and_not_reported_as_no_node(store, monkeypatch, caplog):
    webapp, client = _grid_client(store)

    def buggy(*_a, **_k):
        raise KeyError("a bug inside the read")

    monkeypatch.setattr(mod("web.reads"), "page_grid", buggy)
    with caplog.at_level(logging.ERROR, logger="intendora.errors"):
        res = client.get("/api/grid")
    err = res.json()["error"]
    assert res.status_code == 500 and err["code"] == "internal" and "no node" not in err["message"].lower()
    assert any(r.exc_info and "a bug inside the read" in str(r.exc_info[1]) for r in caplog.records)


def test_an_unknown_node_is_still_answered_as_no_such_node(store):
    _webapp, client = _grid_client(store)
    res = client.get("/api/grid/nope")
    assert res.status_code == 404 and res.json()["error"]["rule"] == "no_such_node"
