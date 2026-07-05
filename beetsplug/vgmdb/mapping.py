"""Pure mapping from vgmdb-client models to beets AlbumInfo/TrackInfo objects."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from beets.autotag.hooks import AlbumInfo, TrackInfo
from vgmdb_client import Album, LocalizedText, Role
from vgmdb_client.enrich import AlbumEnrichment

from beetsplug.vgmdb.compat import ensure_legacy_credit_fields, set_track_credit

DATA_SOURCE = "VGMdb"

# vgmdb language labels <-> the language codes used in the beets config.
LABEL_TO_CODE = {"English": "en", "Romaji": "ja-latn", "Japanese": "ja"}
CODE_TO_LABEL = {code: label for label, code in LABEL_TO_CODE.items()}

# Pending vgmdb-client >= 1.1 (publisher / category / media format): these
# AlbumInfo fields cannot be filled from vgmdb-client 1.0 models yet.
LABEL_PENDING = None
GENRE_PENDING = None
MEDIA_PENDING = None

# Enrichment roles that map onto beets TrackInfo fields.
ROLE_TO_TRACK_FIELD = {
    Role.COMPOSER: "composer",
    Role.ARRANGER: "arranger",
    Role.LYRICIST: "lyricist",
}


@dataclass(frozen=True)
class MappingPrefs:
    """Language and artist preferences for the mapping, decoupled from beets config."""

    lang_priority: tuple[str, ...] = ("en", "ja-latn", "ja")
    artist_priority: tuple[Role, ...] = (Role.COMPOSER, Role.PERFORMER, Role.ARRANGER)


def attr_lang_code(label: str) -> str:
    """A vgmdb language label as a flexible-attribute suffix ('English' -> 'en')."""
    return LABEL_TO_CODE.get(label, re.sub(r"\W+", "_", label.strip().lower()))


def pick_localized(text: LocalizedText | None, lang_priority: Sequence[str]) -> str | None:
    """The text in the first available preferred language, else vgmdb-client's default."""
    if text is None:
        return None
    return text.prefer(*(CODE_TO_LABEL.get(code, code) for code in lang_priority))


def parse_track_length(length: str | None) -> float | None:
    """'M:SS' or 'H:MM:SS' as seconds; None for anything else (e.g. 'Unknown')."""
    if not length:
        return None
    parts = length.strip().split(":")
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        return None
    if len(numbers) == 2:
        return float(numbers[0] * 60 + numbers[1])
    if len(numbers) == 3:
        return float(numbers[0] * 3600 + numbers[1] * 60 + numbers[2])
    return None


def track_to_track_info(
    track,
    *,
    index,
    medium,
    medium_index,
    medium_total,
    disctitle,
    data_url,
    prefs,
) -> TrackInfo:
    """A vgmdb-client track as a beets TrackInfo, positioned within its medium."""
    names = {
        f"vgmdb_track_name_{attr_lang_code(label)}": value
        for label, value in track.titles.all.items()
    }
    info = TrackInfo(
        title=pick_localized(track.titles, prefs.lang_priority),
        length=parse_track_length(track.length),
        index=index,
        medium=medium,
        medium_index=medium_index,
        medium_total=medium_total,
        disctitle=disctitle,
        data_source=DATA_SOURCE,
        data_url=data_url,
        **names,
    )
    ensure_legacy_credit_fields(info)
    return info


def _artists_for_role(album: Album, role: Role) -> list:
    return [artist for credit in album.credits if credit.role == role for artist in credit.artists]


def _role_name_attrs(album: Album) -> dict[str, str]:
    """v1-style '<role>s_<lang>' attributes joining all credited names per language."""
    attrs = {}
    for role in {credit.role for credit in album.credits}:
        artists = _artists_for_role(album, role)
        labels = {label for artist in artists for label in artist.names.all}
        for label in labels:
            names = [a.names.all[label] for a in artists if label in a.names.all]
            attrs[f"{role.value}s_{attr_lang_code(label)}"] = ",".join(names)
    return attrs


def extract_artist(album: Album, prefs: MappingPrefs) -> tuple[str, str | None, bool]:
    """(name, id, various-artists) of the main artist per the configured role priority."""
    va = len(_artists_for_role(album, Role.COMPOSER)) > 1
    for role in prefs.artist_priority:
        artists = _artists_for_role(album, role)
        if artists:
            main = artists[0]
            name = pick_localized(main.names, prefs.lang_priority) or ""
            artist_id = str(main.id) if main.id is not None else None
            return name, artist_id, va
    return "", None, va


def apply_enrichment(tracks, enrichment, prefs) -> None:
    """Fill composer/arranger/lyricist on tracks from per-track enrichment credits."""
    for track in tracks:
        for credit in enrichment.track_credits.get(track.index, []):
            field = ROLE_TO_TRACK_FIELD.get(credit.role)
            if field is None or not credit.artists:
                continue
            names = [
                name
                for name in (pick_localized(a.names, prefs.lang_priority) for a in credit.artists)
                if name
            ]
            set_track_credit(track, field, names)


def album_to_album_info(
    album: Album,
    prefs: MappingPrefs,
    enrichment: AlbumEnrichment | None = None,
) -> AlbumInfo:
    """A vgmdb-client Album (plus optional enrichment) as a beets AlbumInfo with tracks."""
    data_url = album.link or f"https://vgmdb.net/album/{album.id}"
    tracks: list[TrackInfo] = []
    index = 0
    for medium, disc in enumerate(album.discs, start=1):
        for medium_index, track in enumerate(disc.tracks, start=1):
            index += 1
            tracks.append(
                track_to_track_info(
                    track,
                    index=index,
                    medium=medium,
                    medium_index=medium_index,
                    medium_total=len(disc.tracks),
                    disctitle=disc.name,
                    data_url=data_url,
                    prefs=prefs,
                )
            )
    if enrichment is not None:
        apply_enrichment(tracks, enrichment, prefs)
    artist, artist_id, va = extract_artist(album, prefs)
    release_date = album.release_date
    return AlbumInfo(
        tracks=tracks,
        album=pick_localized(album.titles, prefs.lang_priority),
        album_id=f"vgmdb-{album.id}",
        vgmdb_id=str(album.id),
        artist=artist,
        artist_id=artist_id,
        va=va,
        year=release_date.year if release_date else None,
        month=release_date.month if release_date else None,
        day=release_date.day if release_date else None,
        albumtype=album.classification,
        catalognum=album.catalog,
        mediums=len(album.discs),
        label=LABEL_PENDING,
        genre=GENRE_PENDING,
        media=MEDIA_PENDING,
        data_source=DATA_SOURCE,
        data_url=data_url,
        cover_art_url=album.cover_full,
        **_role_name_attrs(album),
    )
