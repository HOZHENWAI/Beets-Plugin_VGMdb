from vgmdb_client import LocalizedText, Role

from beetsplug.vgmdb.mapping import (
    MappingPrefs,
    attr_lang_code,
    parse_track_length,
    pick_localized,
)


def test_prefs_defaults():
    prefs = MappingPrefs()
    assert prefs.lang_priority == ("en", "ja-latn", "ja")
    assert prefs.artist_priority == (Role.COMPOSER, Role.PERFORMER, Role.ARRANGER)


def test_attr_lang_code_known_labels():
    assert attr_lang_code("English") == "en"
    assert attr_lang_code("Romaji") == "ja-latn"
    assert attr_lang_code("Japanese") == "ja"


def test_attr_lang_code_unknown_label_slugified():
    assert attr_lang_code("Simplified Chinese") == "simplified_chinese"


def test_pick_localized_follows_priority():
    text = LocalizedText({"English": "Opening", "Japanese": "オープニング"})
    assert pick_localized(text, ("ja", "en")) == "オープニング"
    assert pick_localized(text, ("en", "ja")) == "Opening"


def test_pick_localized_falls_back_to_default():
    text = LocalizedText({"Japanese": "オープニング"})
    assert pick_localized(text, ("en",)) == "オープニング"


def test_pick_localized_none():
    assert pick_localized(None, ("en",)) is None


def test_parse_track_length():
    assert parse_track_length("3:45") == 225.0
    assert parse_track_length("1:02:03") == 3723.0
    assert parse_track_length("0:07") == 7.0
    assert parse_track_length("Unknown") is None
    assert parse_track_length(None) is None
    assert parse_track_length("") is None
    assert parse_track_length("12") is None
