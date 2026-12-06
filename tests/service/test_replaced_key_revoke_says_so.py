"""Replacing an AI's key says so when the old key could not be ended.

`_revoke_connections` swallowed every failure, so a replaced key could go on working while the person was told "done".
"""

import pytest

from conftest import mod


def cli():
    return mod("cli.connect")


def test_a_revoke_that_worked_leaves_nothing_behind(monkeypatch):
    c = cli()
    monkeypatch.setattr(c, "_running_service", lambda _folder: 9999)
    monkeypatch.setattr(c.client, "request", lambda *_a, **_k: (200, {"ok": True}))
    assert c._revoke_connections(["c-1", "c-2"]) == []


def test_a_revoke_the_service_refuses_is_reported(monkeypatch):
    c = cli()
    monkeypatch.setattr(c, "_running_service", lambda _folder: 9999)
    answers = {"c-1": (200, {"ok": True}), "c-2": (409, {"ok": False, "error": {"rule": "no"}})}
    monkeypatch.setattr(
        c.client, "request", lambda _url, _method, _path, body=None, **_k: answers[body["connection_id"]]
    )
    assert c._revoke_connections(["c-1", "c-2"]) == ["c-2"]


def test_a_service_that_does_not_answer_leaves_every_key_reported(monkeypatch):
    c = cli()
    monkeypatch.setattr(c, "_running_service", lambda _folder: 9999)

    def down(*_a, **_k):
        raise c.client.NotAnswering("down")

    monkeypatch.setattr(c.client, "request", down)
    assert c._revoke_connections(["c-1"]) == ["c-1"]


def test_the_person_is_told_the_old_key_still_works(monkeypatch, capsys):
    c = cli()
    monkeypatch.setattr(c, "_revoke_connections", lambda ids: list(ids))
    c._tell_unrevoked(["c-1"], "Cursor")
    captured = capsys.readouterr()
    out = captured.err + captured.out
    assert "still works" in out and "Connected AIs" in out


@pytest.mark.parametrize("left", [[]])
def test_nothing_is_said_when_every_old_key_ended(capsys, left):
    cli()._tell_unrevoked(left, "Cursor")
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""
