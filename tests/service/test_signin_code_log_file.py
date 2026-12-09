"""The sign-in code is also appended to a log file named by the settings, for the owner alone (mode 0600)."""

import stat

import pytest
from starlette.applications import Starlette
from starlette.testclient import TestClient
from support_connector_serve import make_store
from support_signin import (
    BASE,
    SHOWN,
    Clock,
    Rig,
    authorize,
    build_provider,
    make_settings,
    registered,
    run_issue,
    shown_code,
    txn_of,
)


@pytest.fixture
def rig(tmp_path):
    clock, lines = Clock(), []
    log = tmp_path / "signin-codes.log"
    settings = make_settings(tmp_path, lines, clock, code_log=log)
    provider = build_provider(make_store(tmp_path / "store"), settings)
    client = TestClient(Starlette(routes=provider.get_routes("/mcp")), base_url=BASE, follow_redirects=False)
    rig = Rig(provider, client, lines, clock, settings.state_dir, provider.store, settings)
    rig.log = log
    return rig


def start_sign_in(rig):
    client = registered(rig)
    run_issue(rig, txn_of(authorize(rig, client)))
    return shown_code(rig)


def test_a_shown_code_is_also_appended_to_the_log_file(rig):
    code = start_sign_in(rig)
    lines = rig.log.read_text().splitlines()
    assert len(lines) == 1
    assert SHOWN.match(lines[0]).group(1) == code


def test_the_log_file_is_readable_and_writable_by_its_owner_only(rig):
    start_sign_in(rig)
    assert stat.S_IMODE(rig.log.stat().st_mode) == 0o600
