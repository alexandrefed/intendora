"""Slice 2 (plan section 1b, "One read of Tailscale"): the engine reads Tailscale once and says what is missing in one plain line.

Every check runs the real `intendora share` (the engine itself, which exists today; slice 1's `connect chatgpt` runs the same one and keeps `share` as an alias) in a child process
on a pseudo-terminal,
with the tailscale stub of support_guide_first_run.py whose `status --json` carries `Self.CapMap` and `CertDomains` from the scenario keys
`capmap` and `cert_domains`. Where a piece is missing the engine goes on to the ngrok account on the computer (the stub has one), so the
person is asked only for the domain. The in-process check of the Mac app's binary is tests/unit/test_guide_tailscale_fallback.py.

Contracts chosen where the plan is silent:
  - TS_FUNNEL_NOT_ALLOWED is followed by the link https://login.tailscale.com/admin/acls, on the screen;
  - when Funnel is allowed and HTTPS is on, neither TS_* line is printed and Funnel carries the address;
  - `tailscale status` is run exactly once in a run, whichever way it goes on (the count is read from the stub's calls file).
"""

import pytest
from support_guide import squash, word
from support_guide_first_run import SOON, guided, ts_scenario
from support_share import DOMAIN, TS_NAME

BASE = f"https://{TS_NAME}"
SAY_TAILSCALE = "Using your Tailscale (Funnel): the address stays the same every time"
ACLS_LINK = "https://login.tailscale.com/admin/acls"
FUNNEL_PORTS = "https://tailscale.com/cap/funnel-ports?ports=80,443,8080-8090"


def status_calls(w):
    return [c for c in w.calls("tailscale") if c["argv"][:1] == ["status"]]


def funnel_started(w):
    return [c for c in w.calls("tailscale") if c["argv"][:1] == ["funnel"] and "status" not in c["argv"]]


def ngrok_started(w):
    return [c for c in w.calls("ngrok") if c["argv"][:1] == ["http"]]


@pytest.fixture
def world(tmp_path):
    with guided(tmp_path) as w:
        w.scenario(ngrok_config="token")
        yield w


def test_funnel_allowed_and_https_on_uses_funnel_prints_no_tailscale_complaint_and_reads_status_once(world):
    ts_scenario(world, capmap=["funnel", "https", FUNNEL_PORTS], cert_domains=[TS_NAME])
    t = world.terminal("share")
    t.asked(f"with this address: {BASE}/mcp")
    flat = squash(t.text)
    assert SAY_TAILSCALE in flat
    assert squash(word("TS_FUNNEL_NOT_ALLOWED")) not in flat and squash(word("TS_HTTPS_OFF")) not in flat
    assert funnel_started(world) and ngrok_started(world) == []
    assert len(status_calls(world)) == 1, "the engine read Tailscale more than once"
    assert t.sent == []  # nothing was asked
    t.interrupt()


def test_funnel_missing_from_the_capabilities_says_so_with_the_link_and_goes_on_to_the_ngrok_account(world):
    ts_scenario(world, capmap=["https"], cert_domains=[TS_NAME])
    t = world.terminal("share")
    t.asked(word("TS_FUNNEL_NOT_ALLOWED"))
    t.asked(ACLS_LINK)
    assert t.read_until(r"ngrok domain", SOON), t.text
    t.send(DOMAIN)
    t.asked(f"with this address: https://{DOMAIN}/mcp")
    flat = squash(t.text)
    assert SAY_TAILSCALE not in flat and squash(word("TS_HTTPS_OFF")) not in flat
    assert funnel_started(world) == [] and len(ngrok_started(world)) == 1
    assert len(status_calls(world)) == 1
    t.interrupt()


def test_no_certificate_domain_says_https_is_off_and_goes_on_to_the_ngrok_account(world):
    ts_scenario(world, capmap=["funnel", "https", FUNNEL_PORTS], cert_domains=[])
    t = world.terminal("share")
    t.asked(word("TS_HTTPS_OFF"))
    assert t.read_until(r"ngrok domain", SOON), t.text
    t.send(DOMAIN)
    t.asked(f"with this address: https://{DOMAIN}/mcp")
    flat = squash(t.text)
    assert SAY_TAILSCALE not in flat and squash(word("TS_FUNNEL_NOT_ALLOWED")) not in flat
    assert funnel_started(world) == [] and len(ngrok_started(world)) == 1
    assert len(status_calls(world)) == 1
    t.interrupt()
