import pytest
import beets
from beets import ui
from vgmdb_client import CloudflareChallengeError, Role

from beetsplug.vgmdb.plugin import VGMdbPlugin, parse_album_id, parse_roles
from tests.util import StubClient, load_album


def make_plugin(**config_overrides):
    for key, value in config_overrides.items():
        beets.config["vgmdb"][key] = value
    return VGMdbPlugin()


def test_parse_album_id():
    assert parse_album_id("777") == 777
    assert parse_album_id("vgmdb-777") == 777
    assert parse_album_id("https://vgmdb.net/album/777") == 777
    assert parse_album_id("https://vgmdb.net/album/777?perpage=99") == 777
    assert parse_album_id("5a2d0f88-66d4-4184-8dab-cbc0ec7e9e37") is None
    assert parse_album_id("not an id") is None


def test_parse_roles_accepts_plural_v1_style():
    assert parse_roles("composers, performers, arrangers") == (
        Role.COMPOSER,
        Role.PERFORMER,
        Role.ARRANGER,
    )
    assert parse_roles("vocalist") == (Role.VOCALIST,)


def test_parse_roles_rejects_unknown():
    with pytest.raises(ui.UserError):
        parse_roles("composer, guitarist")


def test_plugin_config_defaults():
    plugin = make_plugin()
    assert plugin.data_source == "VGMdb"
    assert plugin.prefs.lang_priority == ("en", "ja-latn", "ja")
    assert plugin.prefs.artist_priority == (Role.COMPOSER, Role.PERFORMER, Role.ARRANGER)
    assert plugin.source_weight == 0.0
    assert plugin.credentials_path.name == "vgmdb_credentials.json"


def test_credentials_file_config_override(tmp_path):
    target = tmp_path / "custom.json"
    plugin = make_plugin(credentials_file=str(target))
    assert plugin.credentials_path == target


def test_album_for_id_maps_album():
    plugin = make_plugin()
    plugin._client = StubClient(albums={777: load_album("album_full.json")})
    info = plugin.album_for_id("vgmdb-777")
    assert info is not None
    assert info.album_id == "vgmdb-777"
    assert info.album == "Example Soundtrack"


def test_album_for_id_rejects_foreign_ids_without_network():
    plugin = make_plugin()
    stub = StubClient()
    plugin._client = stub
    assert plugin.album_for_id("5a2d0f88-66d4-4184-8dab-cbc0ec7e9e37") is None
    assert stub.requests == []


def test_album_for_id_not_found_returns_none():
    plugin = make_plugin()
    plugin._client = StubClient(albums={})
    assert plugin.album_for_id("123") is None


def test_album_for_id_cloudflare_degrades():
    plugin = make_plugin()
    plugin._client = StubClient(error=CloudflareChallengeError())
    assert plugin.album_for_id("777") is None


def test_track_for_id_and_item_candidates_are_empty():
    plugin = make_plugin()
    assert plugin.track_for_id("anything") is None
    assert list(plugin.item_candidates(None, "a", "t")) == []


def test_commands_include_vgmdb_auth():
    plugin = make_plugin()
    names = [command.name for command in plugin.commands()]
    assert "vgmdb-auth" in names
