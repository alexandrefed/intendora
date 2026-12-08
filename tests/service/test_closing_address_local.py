"""N5: every finished setup, on any route, closes with an address the person can open.

`serve` (uvicorn faked, as in test_hosts_and_limits.py) holds the port: with no public address and no `INTENDORA_APP_URL` the app's address is
`http://127.0.0.1:<port>`; the closing words say it opens only on this computer, name `intendora connect` and `run intendora again`. With
`INTENDORA_APP_URL` set that address wins. A store never served has no app address.
"""

import random

from support_g_world import NOW, Person, World, run_to_finished

from conftest import mod

PORT = 8791


class Finishes:
    """Stands in for uvicorn.run: the setup is driven to its end on the very store the app would serve."""

    def __init__(self):
        self.words, self.address = None, "never run"

    def run(self, app, **_kw):
        store = app.state.store
        made = mod("ops.connections").connect_ai(
            store, {"name": "Claude Code", "read_only": False}, actor="person", via="web", now=NOW
        )["result"]["connection"]
        world = World(store, made["id"], made.get("slug") or mod("ops.connections").slug_of("Claude Code"))
        run_to_finished(world, random.Random("n5"), Person(random.Random("n5"), "one_goal"))
        self.address = mod("addresses").of(store)["app"]
        self.words = world.needs("ai")["start"]


def served(monkeypatch, tmp_path, app_url=None):
    monkeypatch.delenv("INTENDORA_APP_URL", raising=False)
    if app_url:
        monkeypatch.setenv("INTENDORA_APP_URL", app_url)
    out = Finishes()
    monkeypatch.setattr(mod("web.app").uvicorn, "run", out.run)
    assert mod("cli").main(["serve", "--store", str(tmp_path / "graph"), "--port", str(PORT)]) == 0
    return out


def test_a_local_serve_gives_the_closing_words_its_own_address_and_what_to_run_if_the_phone_cannot_reach_it(
    monkeypatch, tmp_path
):
    out = served(monkeypatch, tmp_path)
    assert out.address == f"http://127.0.0.1:{PORT}"
    assert f"http://127.0.0.1:{PORT}" in out.words
    for said in ("only on this computer", "intendora connect", "run intendora again"):
        assert said in out.words


def test_an_address_named_by_the_person_wins_over_the_local_one(monkeypatch, tmp_path):
    out = served(monkeypatch, tmp_path, app_url="https://app.example.org")
    assert "https://app.example.org" in out.words and "127.0.0.1" not in out.words
    assert "run intendora again" in out.words


def test_the_public_route_closing_words_carry_the_address_and_run_intendora_again(tmp_path):
    world = World.open(tmp_path / "public")
    world.store.addresses = {"app": "https://phone.example.org", "connector": None, "graph": str(world.store.path)}
    try:
        run_to_finished(world, random.Random("n5-public"), Person(random.Random("n5-public"), "one_goal"))
        words = world.needs("ai")["start"]
        assert "Open https://phone.example.org on your phone" in words and "run intendora again" in words
    finally:
        world.close()


def test_a_store_never_served_has_no_app_address(tmp_path):
    world = World.open(tmp_path / "never")
    try:
        assert mod("addresses").of(world.store)["app"] is None
    finally:
        world.close()
