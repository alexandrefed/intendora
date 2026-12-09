"""A server bound to one address treats that address as its own computer. Written by the tester; the builder never edits tests/.

Contract (derived from the decision on the server's own address):
    `serve(..., host=H, person_devices=(...))` builds the app with the gate on and `local_peers=("127.0.0.1", "::1", H)`: a request whose peer is
    this computer's own address H (a process on this computer reaching its own page on the address it serves on) is admitted like loopback, and
    an `X-Forwarded-For` from that peer is read the way a loopback peer's is (the last entry is the calling device). Any other peer that is not
    a listed device is refused: 403, rule `this_device_cannot_open_this_grid`.
Shaped like the `Run` fake of `uvicorn.run` in test_calling_device_door.py (copied, not imported). The addresses are invented: the only
100.x address the repository may hold is the one the forbidden-words scan allows, so it stands for this computer's own address, and a documentation
address (192.0.2.x) stands for the person's phone and for a stranger.
"""

import pytest
from starlette.testclient import TestClient
from support_cli import loaded_path

from conftest import mod

DEVICE_RULE = "this_device_cannot_open_this_grid"
OWN = "100.64.0.9"  # the address the server is bound to: this computer's own
PHONE = "192.0.2.10"  # the one listed person device
STRANGER = "192.0.2.99"


def rule_of(response):
    try:
        return response.json()["error"]["rule"]
    except (ValueError, KeyError, TypeError):
        return None  # a success


class Run:
    """uvicorn.run faked: the keywords it got, and what the app it was handed answers while the store is still open."""

    PROBES = {
        # name: (peer, X-Forwarded-For)
        "own-address": (OWN, None),
        "loopback": ("127.0.0.1", None),
        "loopback-v6": ("::1", None),
        "other-peer": (STRANGER, None),
        "another-address": ("192.0.2.50", None),
        "own-address-for-the-phone": (OWN, PHONE),
        "own-address-for-a-stranger": (OWN, STRANGER),
        "stranger-claims-the-phone": (STRANGER, PHONE),
        "the-phone-itself": (PHONE, None),
    }

    def __init__(self):
        self.calls, self.answers = [], {}

    def __call__(self, *args, **kw):
        self.calls.append(kw)
        for name, (peer, xff) in self.PROBES.items():
            with TestClient(args[0], base_url=f"http://{kw['host']}", client=(peer, 50000)) as c:
                r = c.get("/api/day", headers={"X-Forwarded-For": xff} if xff else {})
                self.answers[name] = (r.status_code, rule_of(r))


@pytest.fixture
def run(monkeypatch):
    out = Run()
    monkeypatch.setattr(mod("web.app").uvicorn, "run", out)
    return out


def serve(*argv):
    return mod("cli").main(["serve", *map(str, argv)])


def test_the_server_bound_to_an_address_opens_its_own_page_on_that_address(run, tmp_path):
    assert serve("--store", loaded_path(tmp_path), "--host", OWN, "--person-device", PHONE) == 0
    (kw,) = run.calls
    assert kw["host"] == OWN
    assert run.answers["own-address"] == (200, None), (
        "this computer reaching its own page on its own address was refused"
    )
    assert run.answers["other-peer"] == (403, DEVICE_RULE), "a stranger was admitted"
    assert run.answers["another-address"] == (403, DEVICE_RULE), "another address was admitted"
    assert run.answers["loopback"] == (200, None), (
        "loopback no longer counts as this computer"
    )  # the twin that proves loopback still counts
    assert run.answers["loopback-v6"] == (200, None)


def test_a_forwarded_for_from_the_servers_own_address_is_read_like_one_from_loopback(run, tmp_path):
    assert serve("--store", loaded_path(tmp_path), "--host", OWN, "--person-device", PHONE) == 0
    assert run.answers["own-address-for-the-phone"] == (200, None)
    assert run.answers["own-address-for-a-stranger"] == (403, DEVICE_RULE), (
        "the calling device named by the own address was not read"
    )
    # the must-refuse that remains: a peer that is not this computer cannot name a device for itself
    assert run.answers["stranger-claims-the-phone"] == (403, DEVICE_RULE)
    assert run.answers["the-phone-itself"] == (200, None)  # the listed device, calling directly


def test_the_default_server_on_loopback_gains_no_new_local_peer(
    run, tmp_path
):  # guard: the own address of a default start is loopback
    assert serve("--store", loaded_path(tmp_path), "--person-device", PHONE) == 0
    assert run.answers["loopback"] == (200, None)
    assert run.answers["own-address"] == (403, DEVICE_RULE), (
        "an address the server is not bound to counted as this computer"
    )
    assert run.answers["other-peer"] == (403, DEVICE_RULE)
