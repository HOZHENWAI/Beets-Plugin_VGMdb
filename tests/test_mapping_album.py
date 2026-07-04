from vgmdb_client import Role

from beetsplug.vgmdb.mapping import MappingPrefs, album_to_album_info, extract_artist
from tests.util import load_album


def test_album_core_fields():
    info = album_to_album_info(load_album("album_full.json"), MappingPrefs())
    assert info.album == "Example Soundtrack"
    assert info.album_id == "vgmdb-777"
    assert info.vgmdb_id == "777"
    assert info.albumtype == "Original Soundtrack"
    assert info.catalognum == "EXA-0001"
    assert (info.year, info.month, info.day) == (2003, 4, 22)
    assert info.mediums == 2
    assert info.va is False
    assert info.data_source == "VGMdb"
    assert info.data_url == "https://vgmdb.net/album/777"
    assert info.cover_art_url == "https://medium-media.vgm.io/albums/77/777/777-full.jpg"
    # Pending vgmdb-client >= 1.1
    assert info.label is None
    assert info.genre is None
    assert info.media is None


def test_album_artist_from_priority():
    info = album_to_album_info(load_album("album_full.json"), MappingPrefs())
    assert info.artist == "Taro Yamada"
    assert info.artist_id == "55"
    # v1-style per-role, per-language joined name attributes
    assert info.composers_en == "Taro Yamada"
    assert info.composers_ja == "山田太郎"
    assert info.arrangers_en == "Hanako Suzuki"


def test_artist_priority_fallback():
    album = load_album("album_full.json")
    prefs = MappingPrefs(artist_priority=(Role.VOCALIST, Role.ARRANGER))
    name, artist_id, va = extract_artist(album, prefs)
    assert name == "Hanako Suzuki"
    assert artist_id == "56"
    assert va is False


def test_tracks_mapping():
    info = album_to_album_info(load_album("album_full.json"), MappingPrefs())
    assert len(info.tracks) == 3
    first, second, third = info.tracks
    assert first.title == "Opening"
    assert first.length == 90.0
    assert (first.index, first.medium, first.medium_index, first.medium_total) == (1, 1, 1, 2)
    assert first.disctitle == "Disc 1"
    assert first.vgmdb_track_name_en == "Opening"
    assert first.vgmdb_track_name_ja == "オープニング"
    assert second.title == "Battle Theme"
    assert (third.index, third.medium, third.medium_index, third.medium_total) == (3, 2, 1, 1)
    assert third.length is None
    assert third.disctitle is None


def test_track_language_priority():
    prefs = MappingPrefs(lang_priority=("ja-latn", "en"))
    info = album_to_album_info(load_album("album_full.json"), prefs)
    assert info.tracks[2].title == "Endingu"


def test_minimal_album_degrades():
    info = album_to_album_info(load_album("album_minimal.json"), MappingPrefs())
    assert info.album == "ミニマル"
    assert info.artist == ""
    assert info.artist_id is None
    assert info.va is False
    assert (info.year, info.month, info.day) == (None, None, None)
    assert info.catalognum is None
    assert info.data_url == "https://vgmdb.net/album/9"
    assert info.tracks[0].title == "トラック"
