import pytest
from vgmdb_client import Credit, Role
from vgmdb_client.enrich import AlbumEnrichment
from vgmdb_client.models import ArtistRef

from beetsplug.vgmdb.compat import plural_credit_fields_present
from beetsplug.vgmdb.mapping import MappingPrefs, album_to_album_info
from tests.util import load_album


def _credit(role, *names):
    return Credit(
        role=role,
        role_raw=role.value,
        artists=[ArtistRef(names={"English": name}) for name in names],
    )


def test_enrichment_fills_track_credit_fields():
    album = load_album("album_full.json")
    enrichment = AlbumEnrichment(
        album_id=777,
        track_credits={
            1: [_credit(Role.COMPOSER, "Taro Yamada"), _credit(Role.LYRICIST, "Jiro Sato")],
            3: [_credit(Role.ARRANGER, "Hanako Suzuki", "Ken Tanaka")],
        },
    )
    info = album_to_album_info(album, MappingPrefs(), enrichment)
    assert info.tracks[0].composer == "Taro Yamada"
    assert info.tracks[0].lyricist == "Jiro Sato"
    assert info.tracks[2].arranger == "Hanako Suzuki,Ken Tanaka"
    # untouched track keeps beets defaults
    assert info.tracks[1].composer is None


@pytest.mark.skipif(
    not plural_credit_fields_present(),
    reason="running beets has no plural composer/arranger/lyricist fields",
)
def test_enrichment_mirrors_plural_credit_field():
    album = load_album("album_full.json")
    enrichment = AlbumEnrichment(
        album_id=777,
        track_credits={3: [_credit(Role.ARRANGER, "Hanako Suzuki", "Ken Tanaka")]},
    )
    info = album_to_album_info(album, MappingPrefs(), enrichment)
    assert info.tracks[2].arranger == "Hanako Suzuki,Ken Tanaka"
    assert info.tracks[2].arrangers == ["Hanako Suzuki", "Ken Tanaka"]


def test_enrichment_ignores_unmapped_roles():
    album = load_album("album_full.json")
    enrichment = AlbumEnrichment(
        album_id=777,
        track_credits={1: [_credit(Role.MASTERING, "Someone")]},
    )
    info = album_to_album_info(album, MappingPrefs(), enrichment)
    assert info.tracks[0].composer is None


def test_no_enrichment_is_noop():
    album = load_album("album_full.json")
    info = album_to_album_info(album, MappingPrefs(), None)
    assert info.tracks[0].composer is None
