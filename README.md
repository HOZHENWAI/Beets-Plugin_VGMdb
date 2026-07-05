# beets-vgmdb

A [beets](https://beets.io) autotagger source plugin for [VGMdb](https://vgmdb.net),
the community database of video-game and anime music, plus a collection manager.

Metadata is fetched directly from vgmdb.net via
[vgmdb-client](https://pypi.org/project/vgmdb-client/) — no third-party API
(vgmdb.info) and no self-hosted mirror needed.

Two plugins ship in this package:

- **vgmdb** — autotagger metadata source: search VGMdb during import, match by
  best track-name distance across languages, fetch albums by VGMdb id or URL.
- **VGMCollection** — sync imported albums into your VGMdb account collection
  (unchanged since v1; see its section below).

## Install

```sh
pip install beets-vgmdb
```

```yaml
# beets config.yaml
plugins: vgmdb
```

## Authentication (Cloudflare)

vgmdb.net sits behind Cloudflare. Requests need a `cf_clearance` cookie paired
with the exact User-Agent it was issued for. The plugin works anonymously until
Cloudflare challenges it; when that happens (or right away, to be safe):

1. Open https://vgmdb.net in your browser and pass the challenge if shown.
2. Open devtools → Network, reload, right-click any vgmdb.net request →
   **Copy as cURL (bash)**.
3. Run `beet vgmdb-auth` and paste the copied command, then press Enter on an
   empty line.

The credentials are validated against a live album page and stored in
`vgmdb_credentials.json` next to your beets config. When the token expires
(typically after some weeks, or when your IP changes), just repeat the steps.

## Configuration

```yaml
vgmdb:
  source_weight: 0.0                # distance penalty for VGMdb candidates
  lang_priority: en, ja-latn, ja    # preferred languages for titles/names
  artist_priority: composer, performer, arranger  # who counts as album artist
  autosearch: no                    # query VGMdb during every import
  max_candidates: 5                 # cap on search-derived candidates
  credentials_file:                 # override the credential store location
  transport:
    timeout: 10                     # request timeout, seconds
    min_interval: 1.0               # politeness delay between requests, seconds
    proxy:                          # optional proxy URL
  enrich:
    backend: none                   # none | rules | llm — per-track credits from album notes
    llm:                            # only used when backend: llm
      base_url:                     # OpenAI-compatible /chat/completions endpoint
      api_key:
      model:
```

`artist_priority` accepts any vgmdb-client role: composer, arranger, performer,
vocalist, lyricist, producer, engineer, mixing, mastering, director, conductor,
artwork. v1-style plurals (`composers`) still work.

> **Cost note:** with `autosearch: yes`, enrichment runs once per fetched
> search candidate (up to `max_candidates` per album), not just for the album
> you end up choosing. `enrich.backend: llm` can therefore issue several LLM
> calls per imported album; `enrich.backend: rules` is cheap (no network
> calls) and unaffected.

During import two extra prompt choices appear for albums:
`[V] type Vgmdb id` and `[Q] type vgmdb Query`.

## Migrating from v1

- The plugin was renamed: `plugins: VGMplug` → `plugins: vgmdb`, and the config
  section `VGMplug:` → `vgmdb:`.
- vgmdb.info is no longer used; the `baseurl`, `searchalbumsurl`, `search_url`
  and `albumurl` options are gone. There is nothing to self-host anymore.
- `lang-priority` / `artist-priority` are now `lang_priority` / `artist_priority`.
- Album ids (`vgmdb-<id>`) and the `vgmdb_id` field are unchanged; existing
  libraries keep matching.
- `label`, `genre` and `media` are temporarily not populated (pending
  vgmdb-client publisher/category/media support).

## Beets compatibility

| beets | status |
|-------|--------|
| latest (2.12 at release) | tested in CI |
| 2.8 | development version |
| 2.4 | tested in CI |
| 2.0 | tested in CI |
| 1.6 | not supported |

Python 3.10–3.13.

## VGMCollection

Syncs your beets library into a VGMdb account collection (login required).

```yaml
plugins: vgmdb VGMCollection

VGMCollection:
  username: ExampleLogin
  password: ExamplePassword
  on_import: yes      # add albums to your collection on import
  on_remove: no       # remove them from the collection on album removal
  folder_name: root   # collection folder to use
```

`beet vgmdbupdate` pushes the current library state (option `-r` removes
albums missing from the library).

## Development

```sh
git clone https://github.com/HOZHENWAI/Beets-Plugin_VGMdb
cd Beets-Plugin_VGMdb
uv sync
```

Run the test suite (fully offline):

```sh
uv run pytest
```

Run the beets compatibility matrix:

```sh
uv run tox            # everything
uv run tox -e py312-beetslatest
```

### Trying the plugin against a sandboxed beets

A normally-invoked beets creates its config, SQLite library and state files in
your home directory. Keep experiments inside the repo instead by pointing
`BEETSDIR` at a scratch folder:

```sh
mkdir -p sandbox/music
cat > sandbox/config.yaml <<'EOF'
directory: sandbox/music
library: sandbox/library.db
plugins: vgmdb
vgmdb:
  autosearch: yes
EOF

BEETSDIR=./sandbox uv run beet import ~/some/test/album
BEETSDIR=./sandbox uv run beet vgmdb-auth
```

Everything beets writes stays under `sandbox/` (gitignored). Delete the folder
to start fresh.
