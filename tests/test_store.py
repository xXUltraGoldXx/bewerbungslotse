import os
import sqlite3
import stat

import pytest
from cryptography.fernet import Fernet

from bewerbungslotse.store import SECRETS, Store


def test_secrets_are_encrypted_on_disk(store):
    for key in SECRETS:
        store.set(key, "s3cret-" + key)
    raw = sqlite3.connect(store.path).execute("SELECT key, value FROM settings").fetchall()
    assert all("s3cret" not in value for _, value in raw)
    assert b"s3cret" not in store.path.read_bytes()
    assert store.get("mail.smtp_password") == "s3cret-mail.smtp_password"


def test_files_are_private(store):
    for path in (store.dir / "secret.key", store.path):
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600


def test_key_from_environment_leaves_no_key_file(tmp_path, monkeypatch):
    monkeypatch.setenv("BL_SECRET_KEY", Fernet.generate_key().decode())
    s = Store(tmp_path / "d")
    s.set("ai.key", "abc")
    assert not (s.dir / "secret.key").exists() and s.get("ai.key") == "abc"
    # another key cannot read the value; the app keeps running and treats it as unset
    monkeypatch.setenv("BL_SECRET_KEY", Fernet.generate_key().decode())
    assert Store(tmp_path / "d").get("ai.key") == ""


def test_invalid_key_is_reported(tmp_path, monkeypatch):
    monkeypatch.setenv("BL_SECRET_KEY", "not-a-key")
    with pytest.raises(SystemExit):
        Store(tmp_path / "d")


def test_defaults_and_helpers(store):
    assert store.get("mail.smtp_port") == "465" and store.num("auto.daily_max") == 3
    assert not store.flag("auto.enabled")
    store.set("search.keywords", " a \n\n b ")
    assert store.lines("search.keywords") == ["a", "b"]
