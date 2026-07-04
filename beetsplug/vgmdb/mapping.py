"""Pure mapping from vgmdb-client models to beets AlbumInfo/TrackInfo objects."""

from __future__ import annotations

import re
from dataclasses import dataclass

from vgmdb_client import LocalizedText, Role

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


def pick_localized(text: LocalizedText | None, lang_priority) -> str | None:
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
