"""The fixtures parse into vgmdb-client models and the stub behaves like a client."""

import pytest
from vgmdb_client.transport import NotFoundError

from tests.util import StubClient, load_album


def test_full_fixture_parses():
    album = load_album("album_full.json")
    assert album.id == 777
    assert album.catalog == "EXA-0001"
    assert len(album.discs) == 2
    assert album.discs[0].tracks[0].titles.all["English"] == "Opening"
    assert album.credits[0].role.value == "composer"


def test_minimal_fixture_parses():
    album = load_album("album_minimal.json")
    assert album.id == 9
    assert album.release_date is None
    assert album.credits == []


def test_stub_client_serves_albums_and_404s():
    album = load_album("album_full.json")
    stub = StubClient(albums={777: album})
    assert stub.get_album(777) is album
    with pytest.raises(NotFoundError):
        stub.get_album(1)
    assert stub.requests == [("album", 777), ("album", 1)]


def test_stub_client_search_defaults_empty():
    stub = StubClient()
    assert stub.search("nothing").albums == []
