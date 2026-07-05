"""The vgmdb autotagger source plugin: beets glue around vgmdb-client."""

from __future__ import annotations

import re
from pathlib import Path

from beets import config as beets_config
from beets import ui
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
    PromptChoice,
    add_candidate,
    config_sources_snapshot,
    override_base_default,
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
    """Beets metadata-source plugin that searches and maps vgmdb.net album data."""

    data_source = DATA_SOURCE

    def __init__(self):
        # Snapshot config sources before super().__init__ so we can strip any
        # base-class-seeded source_weight default (beets 2.4) and let our own
        # default below win; see compat.override_base_default.
        config_snapshot = config_sources_snapshot(beets_config)
        super().__init__(name="vgmdb")
        override_base_default(self.config, config_snapshot, "source_weight")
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
        # beets 2.8 no longer ships a "source" distance-weight key by default (it was
        # renamed to "data_source" and is now applied automatically by the metadata
        # plugin framework). Register it as a default so track_distance/album_distance
        # can add a "source" penalty the way v1 beets metadata source plugins did.
        # Guarded so repeated plugin instantiation (e.g. across tests) doesn't keep
        # stacking redundant default config sources.
        distance_weights = beets_config["match"]["distance_weights"]
        if "source" not in distance_weights:
            distance_weights.add({"source": 1.0})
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
        """The configured credentials file path, or the default when unset."""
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

    # ---- search / candidates ----

    def sanitize(self, title: str) -> str:
        """Drop punctuation and CD/disc markers that poison vgmdb search."""
        clean = re.sub(r"(?u)\W+", " ", title)
        clean = re.sub(r"(?i)\b(CD|disc)\s*\d+", "", clean)
        self._log.debug("title sanitized: {} -> {}", title, clean)
        return clean.strip()

    def _format_queries(self, album: str) -> list[str]:
        return [query for query in (self.sanitize(part) for part in album.split(" -")) if query]

    def _search(self, query: str, limit: int):
        if limit <= 0:
            return []
        try:
            hits = self._get_client().search(query).albums
        except VgmdbClientError as exc:
            self._log_client_error(exc, f"search {query!r}")
            return []
        infos = []
        for hit in hits[:limit]:
            info = self.album_for_id(str(hit.id))
            if info is not None:
                infos.append(info)
        return infos

    def candidates(self, items, artist, album, va_likely, extra_tags=None):
        if not self.config["autosearch"].get(bool):
            return []
        limit = self.config["max_candidates"].get(int)
        results = []
        seen = set()
        for query in self._format_queries(album):
            for info in self._search(query, limit - len(results)):
                if info.album_id not in seen:
                    seen.add(info.album_id)
                    results.append(info)
            if len(results) >= limit:
                break
        return results

    # ---- distances ----

    def track_distance(self, item, info) -> Distance:
        """Distance between `item` and a vgmdb `info`, based on title match and source weight."""
        dist = Distance()
        if info.data_source == DATA_SOURCE:
            min_dist = 1.0
            for key, value in info.items():
                if key.startswith("vgmdb_track_name") and value:
                    min_dist = min(min_dist, string_dist(item.title, value))
            dist.add("track_title", min_dist)
            dist.add("source", self.source_weight)
        return dist

    def album_distance(self, items, album_info, mapping) -> Distance:
        """Distance for `album_info`, adding the configured source weight for vgmdb matches."""
        dist = Distance()
        if album_info.data_source == DATA_SOURCE:
            dist.add("source", self.source_weight)
        return dist

    # ---- interactive prompt choices ----

    def before_choose_candidate_event(self, session, task):
        """Extra import prompt choices (manual id / custom query) offered for album tasks."""
        if task.is_album:
            return [
                PromptChoice("v", "type Vgmdb id", self.insert_manual_id),
                PromptChoice("q", "type vgmdb Query", self.custom_query),
            ]
        return None

    def insert_manual_id(self, session, task):
        """Prompt for a vgmdb album id and build a match proposal from it."""
        search_id = ui.input_("Enter VGMdb album id:").strip()
        info = self.album_for_id(search_id)
        if info is None:
            self._log.error("no vgmdb album for id {}", search_id)
            return None
        return self._proposal_for(task, [info])

    def custom_query(self, session, task):
        """Prompt for a free-text vgmdb search query and build a match proposal from it."""
        query = ui.input_("Enter VGMdb search query:").strip()
        infos = self._search(query, self.config["max_candidates"].get(int))
        if not infos:
            self._log.warning("no vgmdb results for {!r}", query)
            return None
        return self._proposal_for(task, infos)

    def _proposal_for(self, task, infos):
        candidates = {}
        for info in infos:
            add_candidate(task.items, candidates, info)
        matches = list(candidates.values())
        return Proposal(matches, recommendation(matches))

    # ---- commands ----

    def commands(self):
        return [auth.auth_command(self)]
