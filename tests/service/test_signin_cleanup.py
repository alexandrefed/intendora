"""Sign-in records that are no longer needed are deleted: expired tokens and grants that ended 30 or more days ago.

Reuse detection needs a rotated refresh token to stay until it expires, and a live grant needs its unexpired tokens.
"""

import pytest
from support_connector_serve import make_store
from support_signin import HOUR, make_rig, pair, refresh, run, tokens, verify

DAY = 24 * HOUR


@pytest.fixture
def rig(tmp_path):
    return make_rig(make_store(tmp_path / "store"), tmp_path)


def count(rig, collection):
    folder = rig.state_dir / collection
    return len(list(folder.glob("*.json"))) if folder.exists() else 0


def sweep(rig):
    run(rig.provider.sweep())


def test_expired_access_and_refresh_records_are_deleted(rig):
    done = pair(rig)
    tokens(rig, done)
    assert (count(rig, "access"), count(rig, "refresh")) == (1, 1)
    rig.clock.advance(30 * DAY + 1)
    sweep(rig)
    assert (count(rig, "access"), count(rig, "refresh")) == (0, 0)


def test_an_expired_access_record_goes_while_the_refresh_token_stays(rig):
    done = pair(rig)
    first = tokens(rig, done)
    rig.clock.advance(2 * HOUR)
    sweep(rig)
    assert (count(rig, "access"), count(rig, "refresh")) == (0, 1)
    assert refresh(rig, done.client, first["refresh_token"]).status_code == 200


def test_a_grant_that_ended_30_days_ago_is_deleted_and_a_younger_one_is_kept(rig):
    done = pair(rig)
    first = tokens(rig, done)
    refresh(rig, done.client, first["refresh_token"])
    assert refresh(rig, done.client, first["refresh_token"]).status_code in {400, 401}  # reuse ends the grant
    assert count(rig, "grants") == 1
    rig.clock.advance(30 * DAY - 10)
    sweep(rig)
    assert count(rig, "grants") == 1
    rig.clock.advance(20)
    sweep(rig)
    assert count(rig, "grants") == 0


def test_a_rotated_refresh_token_that_has_not_expired_is_kept_so_reuse_still_ends_the_grant(rig):
    done = pair(rig)
    first = tokens(rig, done)
    second = refresh(rig, done.client, first["refresh_token"]).json()
    rig.clock.advance(2 * HOUR)
    sweep(rig)
    assert count(rig, "refresh") == 2
    assert refresh(rig, done.client, first["refresh_token"]).status_code in {400, 401}
    assert refresh(rig, done.client, second["refresh_token"]).status_code in {400, 401}, "the whole grant ended"


def test_a_live_grant_and_its_unexpired_tokens_are_untouched(rig):
    done = pair(rig)
    first = tokens(rig, done)
    sweep(rig)
    assert (count(rig, "access"), count(rig, "refresh"), count(rig, "grants")) == (1, 1, 1)
    assert verify(rig.provider, first["access_token"]) is not None
    assert refresh(rig, done.client, first["refresh_token"]).status_code == 200
