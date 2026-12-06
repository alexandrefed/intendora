"""What an AI is told when a tool's operation fails unexpectedly, through the connector (the MCP door).

An operation that commits and then raises says "It may or may not have been saved: read it back before trying again", with `nothing_written` false, and its
traceback goes to the `intendora.errors` log. An operation that raises inside its transaction, which rolls back before anything is kept, says "Nothing was
written" with `nothing_written` true. The two are asked side by side so a door that always says one of them cannot pass.
"""

import logging

import pytest
from support_connector_serve import refusal_in, run_client
from test_connector_package import world  # noqa: F401  (the fixture: a store, a private token and a served copy of the connector)

FILES = {
    "errors_probe.py": """
from intendora.mcp import Tool
from intendora.ops import run


def commit_then_raise(store, caller):
    run.service_write(store, actor=caller["actor"], via=caller["via"], connection=caller["connection"], work=lambda tx, ctx: None)
    raise RuntimeError("probe: after the commit")


def raise_in_the_transaction(store, caller):
    def work(tx, ctx):
        raise RuntimeError("probe: before any write")

    run.service_write(store, actor=caller["actor"], via=caller["via"], connection=caller["connection"], work=work)


def read_then_raise(store, caller):
    raise RuntimeError("probe: a read broke")


TOOLS = [
    Tool(name="probe_read_raises", title="Probe a read that raises", writes=False, run=read_then_raise),
    Tool(name="probe_commit_then_raise", title="Probe commit then raise", writes=True, run=commit_then_raise),
    Tool(name="probe_raise_in_transaction", title="Probe raise in transaction", writes=True, run=raise_in_the_transaction),
]
"""
}


def failure(w, name):
    async def go(client):
        try:
            await client.call_tool(name, {})
        except Exception as exc:
            return exc
        return None

    exc = run_client(w.live, w.token, go)
    assert exc is not None, f"{name} did not fail"
    return refusal_in(exc)


def errors_logged(caplog, needle):
    return [r for r in caplog.records if r.name == "intendora.errors" and needle in r.getMessage() and r.exc_info]


def test_an_operation_that_commits_and_then_raises_says_it_may_or_may_not_have_been_saved(world, caplog):  # noqa: F811
    w = world(files=FILES)
    with caplog.at_level(logging.ERROR, logger="intendora.errors"):
        error = failure(w, "probe_commit_then_raise")
    assert "It may or may not have been saved: read it back before trying again" in error["message"]
    assert error["nothing_written"] is False and "Nothing was written" not in error["message"]
    assert error["code"] == "internal"
    assert errors_logged(caplog, "probe: after the commit"), "the traceback did not reach the intendora.errors log"


def test_an_operation_that_raises_before_any_write_says_nothing_was_written(world, caplog):  # noqa: F811
    w = world(files=FILES)
    with caplog.at_level(logging.ERROR, logger="intendora.errors"):
        error = failure(w, "probe_raise_in_transaction")
    assert "Nothing was written" in error["message"] and "may or may not" not in error["message"]
    assert error["nothing_written"] is True and error["code"] == "internal"
    assert errors_logged(caplog, "probe: before any write"), "the traceback did not reach the intendora.errors log"


@pytest.mark.parametrize("name", ["probe_commit_then_raise", "probe_raise_in_transaction"])
def test_the_message_never_shows_the_programs_own_words(world, name):  # noqa: F811
    error = failure(world(files=FILES), name)
    assert "probe:" not in error["message"] and "RuntimeError" not in error["message"] and "Traceback" not in str(error)


def test_a_read_only_tool_that_fails_says_nothing_was_written_because_a_read_cannot_write(world, caplog):  # noqa: F811
    w = world(files=FILES)
    with caplog.at_level(logging.ERROR, logger="intendora.errors"):
        error = failure(w, "probe_read_raises")
    assert "Nothing was written" in error["message"] and "may or may not" not in error["message"]
    assert error["nothing_written"] is True and error["code"] == "internal"
    assert "probe:" not in error["message"]
    assert errors_logged(caplog, "probe: a read broke"), "the traceback did not reach the intendora.errors log"


def test_a_read_route_of_the_page_that_fails_says_nothing_was_written(tmp_path, client, monkeypatch):
    from support_record_and_patch import CLOCK_MON, open_loaded

    from conftest import mod

    store = open_loaded(tmp_path / "s")
    try:
        monkeypatch.setattr(
            mod("web.reads"), "export_all", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("probe"))
        )
        c = client(store, label="t", allowed_origins=["http://testserver"], clock=CLOCK_MON)
        r = c.get("/api/export")
        error = r.json()["error"]
        assert r.status_code == 500 and error["nothing_written"] is True and "Nothing was written" in error["message"]
    finally:
        store.close()
