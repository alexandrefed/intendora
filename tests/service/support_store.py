"""The plain stores and doors the service tests stand on: the day grid with Settings, an empty store, a connection as the `Who` the operations are called with, a refusal checked by its rule.
Holds no assertion of its own. A kept setup is built through `save` (see `support_setup.py`), never by writing rows here."""

import copy
import sys
from dataclasses import dataclass
from unittest.mock import patch

import pytest
from support_record_and_patch import NOW_MON, open_loaded

from conftest import mod
from intendora.ops import OpError

MARK = {"not_yet_known": True}
PAGE = {"actor": "person", "via": "web"}


def set_setting(store, name, value):
    rows = store.query(f"MATCH (s:Settings {{key:'settings'}}) SET s.{name} = $v RETURN count(s) AS n", {"v": value})
    assert rows[0]["n"] == 1, "the store has no Settings record"


def loaded_store(path, reads_why=None):
    """The day grid, with Settings (Europe/Paris), and the constraints of every slice; `ai_reads_why` unset unless given."""
    store = open_loaded(path)
    mod("schema").ensure(store)
    if reads_why is not None:
        set_setting(store, "ai_reads_why", reads_why)
    return store


def blank_store(path):
    """Nothing in it: no Settings, no Goal."""
    store = mod("store").open_store(str(path))
    mod("schema").ensure(store)
    return store


def settings_of(store):
    rows = store.query("MATCH (s:Settings {key:'settings'}) RETURN properties(s) AS p")
    return rows[0]["p"] if rows else None


def settings_events(store, op):
    """The events of one op written ON the Settings record, oldest first."""
    return store.query(
        "MATCH (e:Event)-[:ON]->(:Settings) WHERE e.op = $op RETURN e.id AS id, e.actor AS actor, e.via AS via, e.kind AS kind ORDER BY e.seq",
        {"op": op},
    )


@dataclass
class Who:
    id: str
    slug: str

    @property
    def kw(self):
        return {"actor": f"agent:{self.slug}", "via": f"ai:{self.id}", "connection": self.id}


def connect_who(store, name="ChatGPT", read_only=False):
    """A private-token connection the person made on the page: approved at once. Returns its `Who`."""
    made = mod("ops.connections").connect_ai(
        store, {"name": name, "read_only": read_only}, actor="person", via="web", now=NOW_MON
    )["result"]["connection"]
    return Who(made["id"], made.get("slug") or mod("ops.connections").slug_of(name))


def oauth_who(store, approved, name="ChatGPT", subject="subject-5c"):
    """A signed-in AI: waiting for the person's approval, or approved as a writer."""
    ops = mod("ops.connections")
    with patch.object(mod("signin"), "PAIRING_APPROVES_WRITES", False):  # GR30: an old record, read-only and waiting
        made = ops.ensure_oauth_connection(
            store,
            client_id="https://chatgpt.com/oauth/client.json",
            subject=subject,
            name=name,
            provider="OpenAI",
            now=NOW_MON,
        )
    if approved:
        ops.approve_connection(
            store, {"connection_id": made["id"], "read_only": False}, actor="person", via="web", now=NOW_MON
        )
    return Who(made["id"], made.get("slug") or ops.slug_of(name))


def refuse(call, rule):
    """The refusal `call` raises, with this rule id. Returns it."""
    with pytest.raises(OpError) as caught:
        call()
    assert caught.value.rule == rule, (caught.value.rule, caught.value.message)
    return caught.value


class ScriptSwap:
    """Replace `content.load_script` for the length of a test, in `intendora.content` and in every module that imported it by name.

    A module imported while the swap is on is put right again by `restore`, so nothing leaks into the next test.
    """

    def __init__(self):
        self.real = mod("content").load_script
        self.fakes = []

    def _modules(self):
        return [m for n, m in list(sys.modules.items()) if n.startswith("intendora") and m is not None]

    def use(self, script):
        def fake():
            return copy.deepcopy(script)

        self.fakes.append(fake)
        known = (self.real, *self.fakes)
        for module in self._modules():
            if getattr(module, "load_script", None) in known:
                module.load_script = fake

    def restore(self):
        for module in self._modules():
            if getattr(module, "load_script", None) in self.fakes:
                module.load_script = self.real
