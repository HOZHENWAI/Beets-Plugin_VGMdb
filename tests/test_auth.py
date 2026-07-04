import json
import stat
import sys

import pytest
from beets import ui
from vgmdb_client.auth import Credentials

from beetsplug.vgmdb import auth

CURL = (
    "curl 'https://vgmdb.net/album/4' \\\n"
    "  -H 'user-agent: Mozilla/5.0 (Test)' \\\n"
    "  -H 'cookie: cf_clearance=token123; other=1'"
)


def test_default_path_respects_beetsdir(isolated_beets):
    path = auth.default_credentials_path()
    assert path.name == "vgmdb_credentials.json"
    assert str(path.parent) == str(isolated_beets)


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "creds" / "vgmdb_credentials.json"
    credentials = Credentials(cf_clearance="abc", user_agent="UA")
    auth.save_credentials(path, credentials)
    loaded = auth.load_credentials(path)
    assert loaded == credentials
    if sys.platform != "win32":
        mode = stat.S_IMODE(path.stat().st_mode)
        assert mode == 0o600


def test_load_missing_or_corrupt_returns_none(tmp_path):
    assert auth.load_credentials(tmp_path / "missing.json") is None
    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("not json", encoding="utf-8")
    assert auth.load_credentials(corrupt) is None
    partial = tmp_path / "partial.json"
    partial.write_text(json.dumps({"cf_clearance": "x"}), encoding="utf-8")
    assert auth.load_credentials(partial) is None


def test_store_from_curl_writes_file(tmp_path):
    path = tmp_path / "vgmdb_credentials.json"
    stored = auth.store_credentials_from_curl(CURL, path, validate=lambda c: None)
    assert stored.cf_clearance == "token123"
    assert stored.user_agent == "Mozilla/5.0 (Test)"
    assert auth.load_credentials(path) == stored


def test_store_from_bad_paste_raises_and_writes_nothing(tmp_path):
    path = tmp_path / "vgmdb_credentials.json"
    with pytest.raises(ui.UserError):
        auth.store_credentials_from_curl("curl 'https://vgmdb.net/'", path, validate=lambda c: None)
    assert not path.exists()


def test_store_failed_validation_writes_nothing(tmp_path):
    path = tmp_path / "vgmdb_credentials.json"

    def failing_validate(credentials):
        raise ui.UserError("nope")

    with pytest.raises(ui.UserError):
        auth.store_credentials_from_curl(CURL, path, validate=failing_validate)
    assert not path.exists()


def test_read_curl_paste_stops_at_blank_line():
    lines = iter(["curl 'https://vgmdb.net/album/4' \\", "  -H 'x: y'", "", "ignored"])
    text = auth.read_curl_paste(prompt=lambda: next(lines))
    assert text == "curl 'https://vgmdb.net/album/4' \\\n  -H 'x: y'"


def test_read_curl_paste_stops_at_eof():
    def prompt():
        raise EOFError

    assert auth.read_curl_paste(prompt=prompt) == ""
