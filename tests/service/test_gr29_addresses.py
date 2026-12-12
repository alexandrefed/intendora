"""GR29: read_setup and /api/setup/state carry the three addresses the person is given: the app, the connector and your graph.

The app address is the public address when phones sign in there, else the optional `INTENDORA_APP_URL`; an unknown address is null, never a guess.
"""

import pytest
from starlette.testclient import TestClient
from support_store import blank_store

from conftest import mod
from intendora import addresses
from intendora.ops import Invalid, setup_needs
from intendora.signin import OwnSignin

PERSON = {"actor": "person", "via": "web"}


@pytest.fixture
def store(tmp_path):
    s = blank_store(tmp_path / "store")
    try:
        yield s
    finally:
        s.close()


def state_of(store, **kw):
    app = mod("web.app").create_app(store, allowed_origins=["http://testserver"], **kw)
    return TestClient(app).get("/api/setup/state").json()["addresses"]


def test_a_store_no_app_has_served_has_only_its_folder(store):
    assert setup_needs.read(store, PERSON)["addresses"] == {
        "app": None,
        "connector": None,
        "graph": str(store.path),
        "here": None,
    }


def test_with_no_address_known_the_app_and_connector_are_null(store, monkeypatch):
    monkeypatch.delenv("INTENDORA_APP_URL", raising=False)
    monkeypatch.delenv("INTENDORA_PUBLIC_BASE_URL", raising=False)
    assert state_of(store) == {"app": None, "connector": None, "graph": str(store.path), "here": None}


def test_the_app_setting_names_the_app_and_a_trailing_slash_goes(store, monkeypatch):
    monkeypatch.setenv("INTENDORA_APP_URL", "https://phone.example.org:8772/")
    got = state_of(store)
    assert got["app"] == "https://phone.example.org:8772"
    assert got["connector"] is None


def test_the_public_address_is_the_app_when_phones_sign_in_there_and_the_connector_ends_in_mcp(
    store, tmp_path, monkeypatch
):
    monkeypatch.delenv("INTENDORA_APP_URL", raising=False)
    own = OwnSignin(base_url="https://intendora.example.org", state_dir=tmp_path / "signin")
    got = state_of(store, own_signin=own, phones=True, public_port=8772)
    assert got["app"] == "https://intendora.example.org"
    assert got["connector"] == "https://intendora.example.org/mcp"


def test_the_setting_wins_over_the_public_address_and_read_setup_gives_the_same(store, tmp_path, monkeypatch):
    monkeypatch.setenv("INTENDORA_APP_URL", "https://page.example.org")
    own = OwnSignin(base_url="https://intendora.example.org", state_dir=tmp_path / "signin")
    got = state_of(store, own_signin=own, phones=True, public_port=8772)
    assert got["app"] == "https://page.example.org"
    assert got["connector"] == "https://intendora.example.org/mcp"
    assert setup_needs.read(store, PERSON)["addresses"] == got


@pytest.mark.parametrize("bad", ["page.example.org", "ftp://x.example.org", "https://", "https://x.org/?a=1"])
def test_a_badly_formed_app_setting_is_refused(bad):
    with pytest.raises(Invalid):
        addresses.app_url({"INTENDORA_APP_URL": bad})
