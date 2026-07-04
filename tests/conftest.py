"""Test isolation: every test gets a fresh, temporary beets configuration.

Keeps the suite from reading or writing the real user configuration, library
database, or anything else in the home directory.
"""

import pytest


@pytest.fixture(autouse=True)
def isolated_beets(tmp_path, monkeypatch):
    beets_dir = tmp_path / "beets"
    home_dir = tmp_path / "home"
    beets_dir.mkdir()
    home_dir.mkdir()
    monkeypatch.setenv("BEETSDIR", str(beets_dir))
    monkeypatch.setenv("HOME", str(home_dir))
    monkeypatch.setenv("USERPROFILE", str(home_dir))
    monkeypatch.setenv("APPDATA", str(home_dir / "AppData"))

    import beets

    beets.config.clear()
    beets.config.sources = []
    beets.config.read(user=False, defaults=True)
    return beets_dir
