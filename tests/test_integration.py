"""The plugin as beets actually drives it: plugin loading + the tag_album pipeline."""

import beets
import beets.plugins
from beets.autotag import tag_album
from beets.library import Item, Library

from tests.util import StubClient, load_album


def _load_vgmdb_plugin():
    """Load the plugin through beets' own machinery; return its instance."""
    beets.config["plugins"] = ["vgmdb"]
    try:
        beets.plugins.load_plugins(("vgmdb",))  # beets < 2.8
    except TypeError:
        beets.plugins.load_plugins()  # beets >= 2.8 reads config
    plugin = next((p for p in beets.plugins.find_plugins() if p.name == "vgmdb"), None)
    assert plugin is not None, "beets did not load the vgmdb plugin"
    return plugin


def _items():
    return [
        Item(
            title="Opening", artist="Taro Yamada", album="Example Soundtrack", track=1, length=90.0
        ),
        Item(
            title="Battle Theme",
            artist="Taro Yamada",
            album="Example Soundtrack",
            track=2,
            length=225.0,
        ),
        Item(
            title="Ending", artist="Taro Yamada", album="Example Soundtrack", track=3, length=200.0
        ),
    ]


def test_import_by_vgmdb_id_lands_in_library():
    plugin = _load_vgmdb_plugin()
    plugin._client = StubClient(albums={777: load_album("album_full.json")})
    items = _items()

    _, _, proposal = tag_album(items, search_ids=["vgmdb-777"])
    matches = [m for m in proposal.candidates if m.info.data_source == "VGMdb"]
    assert matches, "vgmdb candidate missing from proposal"
    match = matches[0]
    assert match.info.album_id == "vgmdb-777"
    assert match.info.vgmdb_id == "777"

    try:
        match.apply_metadata()  # newer beets 2.x
    except AttributeError:
        from beets import autotag

        autotag.apply_metadata(match.info, match.mapping)  # older beets 2.x

    lib = Library(":memory:")
    album_obj = lib.add_album(items)
    assert album_obj.catalognum == "EXA-0001"
    stored_titles = [item.title for item in album_obj.items()]
    assert "Opening" in stored_titles
