"""The vgmdb autotagger source plugin: beets glue around vgmdb-client."""

from __future__ import annotations

import re
from pathlib import Path

from beets import ui
from beets.ui.commands import PromptChoice
from vgmdb_client import (
    Client,
    CloudflareChallengeError,
    Role,
    TransportConfig,
    VgmdbClientError,
)
from vgmdb_client.enrich import (
    EnrichmentError,
    OpenAICompatibleBackend,
    RuleBasedBackend,
    enrich_album,
)

from beetsplug.vgmdb import auth
from beetsplug.vgmdb.compat import (
    Distance,
    MetadataSourcePlugin,
    Proposal,
    add_candidate,
    recommendation,
    string_dist,
)
from beetsplug.vgmdb.mapping import DATA_SOURCE, MappingPrefs, album_to_album_info

USER_AGENT = "beets-vgmdb/2.0 (+https://github.com/HOZHENWAI/Beets-Plugin_VGMdb)"
AUTH_HINT = "Cloudflare challenge from vgmdb.net - run `beet vgmdb-auth` to refresh credentials"

_ID_PATTERNS = (
    re.compile(r"^(\d+)$"),
    re.compile(r"^vgmdb-(\d+)$"),
    re.compile(r"vgmdb\.net/album/(\d+)"),
)


def parse_album_id(value) -> int | None:
    """The numeric album id in '123', 'vgmdb-123', or a vgmdb.net album URL."""
    value = str(value).strip()
    for pattern in _ID_PATTERNS:
        match = pattern.search(value)
        if match:
            return int(match.group(1))
    return None


def _split_csv(raw: str) -> list[str]:
    return [token for token in (part.strip() for part in raw.split(",")) if token]


def parse_roles(raw: str) -> tuple[Role, ...]:
    """Config roles as Role members; v1-style plural forms are accepted."""
    roles = []
    values = {role.value for role in Role}
    for token in _split_csv(raw):
        name = token.lower()
        if name not in values and name.endswith("s") and name[:-1] in values:
            name = name[:-1]
        try:
            roles.append(Role(name))
        except ValueError as exc:
            raise ui.UserError(f"vgmdb: unknown artist_priority role: {token!r}") from exc
    return tuple(roles)


class VGMdbPlugin(MetadataSourcePlugin):
    data_source = DATA_SOURCE

    def __init__(self):
        super().__init__(name="vgmdb")
        self.config.add(
            {
                "source_weight": 0.0,
                "lang_priority": "en, ja-latn, ja",
                "artist_priority": "composer, performer, arranger",
                "autosearch": False,
                "max_candidates": 5,
                "credentials_file": None,
                "transport": {"timeout": 10.0, "min_interval": 1.0, "proxy": None},
                "enrich": {
                    "backend": "none",
                    "llm": {"base_url": None, "api_key": None, "model": None},
                },
            }
        )
        self.config["enrich"]["llm"]["api_key"].redact = True
        self.source_weight = self.config["source_weight"].as_number()
        self.prefs = MappingPrefs(
            lang_priority=tuple(_split_csv(self.config["lang_priority"].get())),
            artist_priority=parse_roles(self.config["artist_priority"].get()),
        )
        self._client = None
        self.register_listener("before_choose_candidate", self.before_choose_candidate_event)

    # ---- client / credentials ----

    @property
    def credentials_path(self) -> Path:
        configured = self.config["credentials_file"].get()
        if configured:
            return Path(str(configured)).expanduser()
        return auth.default_credentials_path()

    def _transport_overrides(self) -> dict:
        overrides = {
            "timeout": self.config["transport"]["timeout"].as_number(),
            "min_interval": self.config["transport"]["min_interval"].as_number(),
        }
        proxy = self.config["transport"]["proxy"].get()
        if proxy:
            overrides["proxy"] = str(proxy)
        return overrides

    def _get_client(self):
        """The vgmdb client, created lazily. Tests inject by assigning _client."""
        if self._client is None:
            credentials = auth.load_credentials(self.credentials_path)
            overrides = self._transport_overrides()
            if credentials is not None:
                self._client = Client.from_credentials(credentials, **overrides)
            else:
                self._log.debug(
                    "no vgmdb credentials at {}; trying anonymous access",
                    self.credentials_path,
                )
                self._client = Client(config=TransportConfig(user_agent=USER_AGENT, **overrides))
        return self._client

    def _log_client_error(self, exc: VgmdbClientError, what: str) -> None:
        if isinstance(exc, CloudflareChallengeError):
            self._log.error("{} ({})", AUTH_HINT, what)
        else:
            self._log.warning("vgmdb request failed for {}: {}", what, exc)

    # ---- enrichment ----

    def _enrich_backend(self):
        backend = self.config["enrich"]["backend"].as_choice(["none", "rules", "llm"])
        if backend == "rules":
            return RuleBasedBackend()
        if backend == "llm":
            base_url = self.config["enrich"]["llm"]["base_url"].get()
            if not base_url:
                raise ui.UserError(
                    "vgmdb: enrich.backend is 'llm' but enrich.llm.base_url is not set"
                )
            kwargs = {"url": str(base_url)}
            model = self.config["enrich"]["llm"]["model"].get()
            if model:
                kwargs["model"] = str(model)
            api_key = self.config["enrich"]["llm"]["api_key"].get()
            if api_key:
                kwargs["api_key"] = str(api_key)
            return OpenAICompatibleBackend(**kwargs)
        return None

    def _enrichment_for(self, album):
        backend = self._enrich_backend()
        if backend is None:
            return None
        try:
            return enrich_album(album, backend)
        except EnrichmentError as exc:
            self._log.warning("vgmdb enrichment failed for album {}: {}", album.id, exc)
            return None

    # ---- metadata source interface ----

    def album_for_id(self, album_id):
        parsed = parse_album_id(album_id)
        if parsed is None:
            self._log.debug("not a vgmdb album id: {}", album_id)
            return None
        try:
            album = self._get_client().get_album(parsed)
        except VgmdbClientError as exc:
            self._log_client_error(exc, f"album {parsed}")
            return None
        return album_to_album_info(album, self.prefs, self._enrichment_for(album))

    def track_for_id(self, track_id):
        return None  # vgmdb has no track-level pages

    def item_candidates(self, item, artist, title):
        return []

    def candidates(self, items, artist, album, va_likely):
        return []  # replaced in Task 8

    # ---- commands / events (candidates and distances arrive in Task 8) ----

    def commands(self):
        return [auth.auth_command(self)]

    def before_choose_candidate_event(self, session, task):
        return None  # replaced in Task 8
