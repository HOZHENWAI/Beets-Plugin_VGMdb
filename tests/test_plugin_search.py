from types import SimpleNamespace

from beets.library import Item
from vgmdb_client import AlbumSearchResult, LocalizedText, SearchResults

from beetsplug.vgmdb.mapping import DATA_SOURCE
from tests.test_plugin_core import make_plugin
from tests.util import StubClient, load_album


def _search_results(query, *ids):
    return SearchResults(
        query=query,
        albums=[
            AlbumSearchResult(id=album_id, titles=LocalizedText({"English": f"A{album_id}"}))
            for album_id in ids
        ],
    )


def _stub_with_search():
    album = load_album("album_full.json")
    minimal = load_album("album_minimal.json")
    return StubClient(
        albums={777: album, 9: minimal},
        searches={"Example Soundtrack": _search_results("Example Soundtrack", 777, 9)},
    )


def test_candidates_off_by_default():
    plugin = make_plugin()
    stub = _stub_with_search()
    plugin._client = stub
    assert plugin.candidates([], "Taro Yamada", "Example Soundtrack", False) == []
    assert stub.requests == []


def test_candidates_autosearch_maps_results():
    plugin = make_plugin(autosearch=True)
    plugin._client = _stub_with_search()
    results = plugin.candidates([], "Taro Yamada", "Example Soundtrack", False)
    assert [info.album_id for info in results] == ["vgmdb-777", "vgmdb-9"]
    assert all(info.data_source == DATA_SOURCE for info in results)


def test_candidates_respects_max_candidates():
    plugin = make_plugin(autosearch=True, max_candidates=1)
    plugin._client = _stub_with_search()
    results = plugin.candidates([], "Taro Yamada", "Example Soundtrack", False)
    assert [info.album_id for info in results] == ["vgmdb-777"]


def test_candidates_skips_unfetchable_hits():
    plugin = make_plugin(autosearch=True)
    stub = _stub_with_search()
    del stub.albums[9]  # search still returns id 9, fetch will 404
    plugin._client = stub
    results = plugin.candidates([], "Taro Yamada", "Example Soundtrack", False)
    assert [info.album_id for info in results] == ["vgmdb-777"]


def test_candidates_dedupes_across_split_queries():
    plugin = make_plugin(autosearch=True)
    album = load_album("album_full.json")
    plugin._client = StubClient(
        albums={777: album},
        searches={
            "Example Soundtrack": _search_results("Example Soundtrack", 777),
            "Bonus": _search_results("Bonus", 777),
        },
    )
    results = plugin.candidates([], "Taro Yamada", "Example Soundtrack -Bonus", False)
    assert [info.album_id for info in results] == ["vgmdb-777"]


def test_sanitize_strips_disc_markers():
    plugin = make_plugin()
    assert "disc" not in plugin.sanitize("Great Album Disc 2").lower()


def test_track_distance_uses_best_language_name():
    plugin = make_plugin()
    plugin._client = StubClient(albums={777: load_album("album_full.json")})
    album_info = plugin.album_for_id("777")
    first = album_info.tracks[0]
    exact_en = plugin.track_distance(Item(title="Opening"), first)
    exact_ja = plugin.track_distance(Item(title="オープニング"), first)
    wrong = plugin.track_distance(Item(title="Totally Different"), first)
    assert exact_en.distance == exact_ja.distance == 0.0
    assert wrong.distance > 0.0


def test_album_distance_adds_source_weight():
    plugin = make_plugin(source_weight=0.5)
    plugin._client = StubClient(albums={777: load_album("album_full.json")})
    album_info = plugin.album_for_id("777")
    dist = plugin.album_distance([], album_info, {})
    assert dist.distance > 0.0


def _task_for(album_info):
    items = [
        Item(title=track.title, track=track.index, length=track.length or 100.0)
        for track in album_info.tracks
    ]
    return SimpleNamespace(is_album=True, items=items)


def test_before_choose_candidate_offers_choices():
    plugin = make_plugin()
    task = SimpleNamespace(is_album=True, items=[])
    choices = plugin.before_choose_candidate_event(None, task)
    assert [choice.short for choice in choices] == ["v", "q"]


def test_insert_manual_id_builds_proposal(monkeypatch):
    plugin = make_plugin()
    plugin._client = StubClient(albums={777: load_album("album_full.json")})
    album_info = plugin.album_for_id("777")
    task = _task_for(album_info)
    monkeypatch.setattr("beetsplug.vgmdb.plugin.ui.input_", lambda prompt=None: "777")
    proposal = plugin.insert_manual_id(None, task)
    assert proposal is not None
    assert [match.info.album_id for match in proposal.candidates] == ["vgmdb-777"]


def test_insert_manual_id_bad_id_returns_none(monkeypatch):
    plugin = make_plugin()
    plugin._client = StubClient()
    monkeypatch.setattr("beetsplug.vgmdb.plugin.ui.input_", lambda prompt=None: "nonsense")
    assert plugin.insert_manual_id(None, SimpleNamespace(is_album=True, items=[])) is None


def test_custom_query_builds_proposal(monkeypatch):
    plugin = make_plugin()
    plugin._client = _stub_with_search()
    album_info = plugin.album_for_id("777")
    task = _task_for(album_info)
    monkeypatch.setattr(
        "beetsplug.vgmdb.plugin.ui.input_", lambda prompt=None: "Example Soundtrack"
    )
    proposal = plugin.custom_query(None, task)
    assert proposal is not None
    assert "vgmdb-777" in [match.info.album_id for match in proposal.candidates]
