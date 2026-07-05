"""Imports whose location moved across the supported beets 2.x releases."""

try:  # newer beets 2.x
    from beets.autotag.distance import Distance, string_dist
except ImportError:  # older beets 2.x
    from beets.autotag.hooks import Distance, string_dist

try:  # newer beets 2.x (beets.plugins.MetadataSourcePlugin was removed in 2.8)
    from beets.metadata_plugins import MetadataSourcePlugin
except ImportError:  # older beets 2.x
    from beets.plugins import MetadataSourcePlugin

try:  # newer beets 2.x
    from beets.util import PromptChoice
except ImportError:  # older beets 2.x
    from beets.ui.commands import PromptChoice

# Private but shape-stable across 2.x; the CI matrix guards against drift.
from beets.autotag.match import Proposal
from beets.autotag.match import _add_candidate as add_candidate
from beets.autotag.match import _recommendation as recommendation


def set_track_credit(track, field, value):
    """Set a legacy singular ``TrackInfo`` credit field (composer/arranger/lyricist).

    Beets 2.0-2.8 store ``composer``/``arranger``/``lyricist`` as plain singular
    fields, so ``track.<field> = value`` and a later ``track.<field>`` read both
    work as expected. Later beets releases redirect that assignment into the
    corresponding plural list field (``track.<field>s``) via
    ``Info.__setitem__``'s legacy-to-list mapping and never store the singular
    key, so a subsequent ``track.<field>`` read raises ``AttributeError``.

    Storing the singular key directly (bypassing that redirect, since
    ``TrackInfo`` is a plain ``dict`` subclass under the hood) keeps reads
    working across the whole 2.x range, and mirroring the value into the
    plural list field -- when the instance defines one -- keeps beets' own
    consumers (importer, tag writers) working under the new field name too.
    """
    dict.__setitem__(track, field, value)
    list_field = f"{field}s"
    if list_field in track:
        dict.__setitem__(track, list_field, [value] if value else [])


LEGACY_CREDIT_FIELDS = ("composer", "arranger", "lyricist")


def ensure_legacy_credit_fields(track):
    """Guarantee a ``TrackInfo`` exposes composer/arranger/lyricist (maybe ``None``).

    Beets 2.0-2.8's ``TrackInfo.__init__`` accepts these as singular
    constructor keywords (default ``None``), so every track has them from
    creation. Later beets releases dropped the singular keywords in favor of
    plural list fields (``composers``, ...), so a freshly built ``TrackInfo``
    never gets a singular key at all until :func:`set_track_credit` sets one
    -- and reading an unset field raises ``AttributeError`` instead of
    returning ``None``. Seed the missing keys directly so reads behave the
    same (``None`` when nothing was enriched) across the whole 2.x range.
    """
    for field in LEGACY_CREDIT_FIELDS:
        if field not in track:
            dict.__setitem__(track, field, None)


__all__ = [
    "Distance",
    "MetadataSourcePlugin",
    "Proposal",
    "PromptChoice",
    "add_candidate",
    "ensure_legacy_credit_fields",
    "recommendation",
    "set_track_credit",
    "string_dist",
]
