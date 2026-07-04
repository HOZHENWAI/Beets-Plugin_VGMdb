"""Shared offline test helpers: fixture loading and a stub vgmdb client."""

import json
from pathlib import Path

from vgmdb_client import Album, SearchResults
from vgmdb_client.transport import NotFoundError

FIXTURES = Path(__file__).parent / "fixtures"


def load_album(name: str) -> Album:
    return Album.model_validate(
        json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    )


class StubClient:
    """In-memory stand-in for vgmdb_client.Client, injected via plugin._client."""

    def __init__(self, albums=None, searches=None, error=None):
        self.albums = albums or {}
        self.searches = searches or {}
        self.error = error
        self.requests = []

    def get_album(self, album_id):
        self.requests.append(("album", album_id))
        if self.error is not None:
            raise self.error
        if album_id not in self.albums:
            raise NotFoundError()
        return self.albums[album_id]

    def search(self, query):
        self.requests.append(("search", query))
        if self.error is not None:
            raise self.error
        return self.searches.get(query, SearchResults(query=query, albums=[]))

    def close(self):
        pass
