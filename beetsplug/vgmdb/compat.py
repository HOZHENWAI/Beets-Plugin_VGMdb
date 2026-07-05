"""Imports whose location moved across the supported beets 2.x releases."""

try:  # newer beets 2.x
    from beets.autotag.distance import Distance, string_dist
except ImportError:  # older beets 2.x
    from beets.autotag.hooks import Distance, string_dist

try:  # beets 2.4+ ships the redesigned metadata-source base class here
    from beets.metadata_plugins import MetadataSourcePlugin
except ImportError:  # beets 2.0: no beets.metadata_plugins module at all
    # beets 2.0's own ``beets.plugins.MetadataSourcePlugin`` is the old
    # spotify-style ABC (abstract ``id_regex``/``search_url``/``album_url``/
    # ``track_url``/``_search_api``) which this plugin deliberately does not
    # implement -- it drives vgmdb-client directly instead of beets' generic
    # REST search helper. Pre-metadata_plugins beets dispatches the
    # source-plugin hooks this plugin *does* define (``candidates``,
    # ``album_for_id``, ``track_for_id``, ``item_candidates``,
    # ``track_distance``, ``album_distance``) by duck-typing every loaded
    # plugin, so a plain ``BeetsPlugin`` base satisfies dispatch without the
    # ABC contract (this is how the v1 plugin worked).
    from beets.plugins import BeetsPlugin as MetadataSourcePlugin

try:  # newer beets 2.x
    from beets.util import PromptChoice
except ImportError:  # older beets 2.x
    from beets.ui.commands import PromptChoice

# Private but shape-stable across 2.x; the CI matrix guards against drift.
from beets.autotag.hooks import TrackInfo
from beets.autotag.match import Proposal
from beets.autotag.match import _add_candidate as add_candidate
from beets.autotag.match import _recommendation as recommendation


def set_track_credit(track, field, names):
    """Set a legacy singular ``TrackInfo`` credit field (composer/arranger/lyricist).

    *names* is the list of credited artist names for *field* (already
    resolved to strings, in credit order). Beets 2.0-2.8 store
    ``composer``/``arranger``/``lyricist`` as plain singular fields holding a
    single comma-joined string, so ``track.<field> = ",".join(names)`` and a
    later ``track.<field>`` read both work as expected. Later beets releases
    redirect that assignment into the corresponding plural list field
    (``track.<field>s``) via ``Info.__setitem__``'s legacy-to-list mapping and
    never store the singular key, so a subsequent ``track.<field>`` read
    raises ``AttributeError``.

    Storing the joined string under the singular key directly (bypassing that
    redirect, since ``TrackInfo`` is a plain ``dict`` subclass under the hood)
    keeps reads working across the whole 2.x range, and mirroring the
    *un-joined* ``names`` list into the plural list field -- when the instance
    defines one -- keeps beets' own consumers (importer, tag writers) from
    collapsing multiple credited artists into a single joined-string credit
    under the new field name.
    """
    names = list(names)
    value = ",".join(names)
    dict.__setitem__(track, field, value)
    list_field = f"{field}s"
    if list_field in track:
        dict.__setitem__(track, list_field, names if value else [])


LEGACY_CREDIT_FIELDS = ("composer", "arranger", "lyricist")


def plural_credit_fields_present() -> bool:
    """Whether the running beets' ``TrackInfo`` exposes plural credit list fields.

    Beets releases that redirect ``composer``/``arranger``/``lyricist``
    assignments into ``composers``/``arrangers``/``lyricists`` (see
    :func:`set_track_credit`) always seed those plural keys on a freshly
    built ``TrackInfo``, even when unset (``None``). Probing a fresh instance
    is a cheap, version-agnostic way to feature-detect this without
    hardcoding a beets version number.
    """
    return f"{LEGACY_CREDIT_FIELDS[0]}s" in TrackInfo()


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


def config_sources_snapshot(root_config):
    """Identity snapshot of a beets root config's current sources.

    Pair with :func:`override_base_default`: capture this *before* a plugin's
    ``super().__init__()`` so the override can tell which config sources the
    base class added (source-weight defaults, etc.) from those that pre-existed
    (genuine user config and CLI/test overrides).
    """
    ids = set(map(id, root_config.sources))
    ids.update(map(id, getattr(root_config, "_lazy_suffix", ())))
    return ids


def override_base_default(plugin_config, snapshot, field):
    """Drop a base-class-seeded default for *field* so the plugin's own wins.

    beets 2.4's ``MetadataSourcePlugin.__init__`` pre-seeds ``source_weight:
    0.5`` before the plugin can register its own default. confuse resolves that
    earlier-added default ahead of one the plugin adds afterward, so a plain
    ``config.add`` cannot override it. Remove *field* from exactly the config
    sources the base added since *snapshot* -- leaving genuine user
    configuration (which pre-dates the snapshot) untouched -- so the plugin's
    subsequent ``config.add`` default governs while a real user override still
    wins.

    A no-op on beets 2.8+ (its base class no longer seeds ``source_weight``)
    and on beets 2.0 (a plain ``BeetsPlugin`` base seeds nothing).
    """
    key = plugin_config.key
    root = plugin_config.root()
    for bucket in (root.sources, getattr(root, "_lazy_suffix", [])):
        for source in bucket:
            if id(source) in snapshot:
                continue
            section = source.get(key) if hasattr(source, "get") else None
            if isinstance(section, dict) and field in section:
                del section[field]


__all__ = [
    "Distance",
    "MetadataSourcePlugin",
    "Proposal",
    "PromptChoice",
    "add_candidate",
    "config_sources_snapshot",
    "ensure_legacy_credit_fields",
    "override_base_default",
    "plural_credit_fields_present",
    "recommendation",
    "set_track_credit",
    "string_dist",
]
