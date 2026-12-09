"""A sign-in record that cannot be decrypted is logged, not silently lost.

The sign-in storage was opened with `raise_on_decryption_error=False`, so a wrong or changed encryption key made every saved
sign-in read as "not there" with no word anywhere, and the person was sent round the sign-in again without anyone knowing why.
"""

import asyncio
import logging

import pytest
from cryptography.fernet import Fernet

from conftest import mod


def env_for(tmp_path, key):
    return {
        "INTENDORA_PUBLIC_BASE_URL": "https://example.test",
        "INTENDORA_OWNER_GITHUB_ID": "1",
        "INTENDORA_OAUTH_STATE_DIR": str(tmp_path / "oauth"),
        "INTENDORA_GITHUB_CLIENT_ID": "cid",
        "INTENDORA_GITHUB_CLIENT_SECRET": "csecret",
        "INTENDORA_JWT_SIGNING_KEY": "j" * 40,
        "INTENDORA_STORAGE_ENCRYPTION_KEY": key.decode(),
    }


def test_a_record_the_key_cannot_open_is_logged_without_its_content(tmp_path, caplog, monkeypatch):
    auth = mod("mcp.auth")
    monkeypatch.setattr(auth, "_check_saved_records_open", lambda *_: None)  # the start check is its own test below
    first = auth._provider(env_for(tmp_path, Fernet.generate_key()))
    asyncio.run(first._client_storage.put("k", {"secret_value": "TOPSECRET"}, collection="c"))
    second = auth._provider(env_for(tmp_path, Fernet.generate_key()))  # the key changed
    with caplog.at_level(logging.WARNING):
        assert asyncio.run(second._client_storage.get("k", collection="c")) is None  # still not signed in
    text = " ".join(r.getMessage() for r in caplog.records)
    assert "could not be decrypted" in text and "TOPSECRET" not in text


def test_a_record_that_opens_logs_nothing(tmp_path, caplog):
    auth = mod("mcp.auth")
    key = Fernet.generate_key()
    p = auth._provider(env_for(tmp_path, key))
    asyncio.run(p._client_storage.put("k", {"v": 1}, collection="c"))
    with caplog.at_level(logging.WARNING):
        assert asyncio.run(auth._provider(env_for(tmp_path, key))._client_storage.get("k", collection="c")) == {"v": 1}
    assert not caplog.records


def test_start_stops_when_a_stored_record_does_not_open_with_the_key(tmp_path):
    auth = mod("mcp.auth")
    first = auth._provider(env_for(tmp_path, Fernet.generate_key()))
    asyncio.run(first._client_storage.put("k", {"v": 1}, collection="c"))
    with pytest.raises(mod("ops").Invalid) as caught:
        auth._provider(env_for(tmp_path, Fernet.generate_key()))  # the key changed
    assert caught.value.rule == "the_storage_encryption_key_does_not_open_the_saved_sign_ins"
    assert "INTENDORA_STORAGE_ENCRYPTION_KEY" in caught.value.message


def test_start_goes_on_with_the_right_key_or_with_no_records_yet(tmp_path):
    auth = mod("mcp.auth")
    key = Fernet.generate_key()
    auth._provider(env_for(tmp_path, key))  # no records yet
    asyncio.run(auth._provider(env_for(tmp_path, key))._client_storage.put("k", {"v": 1}, collection="c"))
    auth._provider(env_for(tmp_path, key))  # the right key
