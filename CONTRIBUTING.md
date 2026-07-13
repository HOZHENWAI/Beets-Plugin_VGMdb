# Contributing to beets-vgmdb

Thanks for helping out. This guide covers setting up a development environment,
running the tests, debugging the plugin (and the beets call stack around it),
and getting a change merged. If anything here is out of date or unclear, a PR
fixing it is a welcome first contribution.

## What this package is

Two plugins live under `beetsplug/`:

- **`vgmdb`** (`beetsplug/vgmdb/`) — the autotagger metadata source. It is thin
  glue: it drives [`vgmdb-client`](https://pypi.org/project/vgmdb-client/) for
  the actual network/HTML work and maps the results into beets' data model.
- **`VGMCollection`** (`beetsplug/VGMCollection.py`) — the collection sync
  command, largely unchanged since v1.

Most development happens in `beetsplug/vgmdb/`. Its internal layout:

| File | Responsibility |
|------|----------------|
| `plugin.py` | The `VGMdbPlugin` class: beets hooks (`candidates`, `album_for_id`, `track_distance`, prompt choices, …), config schema, lazy client construction. |
| `mapping.py` | Pure functions turning a `vgmdb_client.Album` into beets `AlbumInfo`/`TrackInfo`. No beets plugin state, no network — the easiest layer to test. |
| `auth.py` | Credential storage and the `beet vgmdb-auth` subcommand (Cloudflare `cf_clearance` + User-Agent). |
| `compat.py` | The shim that absorbs API differences across beets 2.0 → latest. **Read this before touching imports or credit fields.** |

The guiding principle: **keep beets-specific glue in `plugin.py`/`compat.py`,
keep mapping logic pure in `mapping.py`, and keep everything that talks to the
network in `vgmdb-client`, not here.** That separation is what makes the suite
runnable fully offline.

## Prerequisites

- **[uv](https://docs.astral.sh/uv/)** — the project standardises on it for
  environment and dependency management. Install it first; everything below
  assumes it is on your `PATH`.
- **Python 3.10–3.13.** uv can fetch interpreters for you (`uv python install
  3.10 3.13`), which you will want for the full test matrix.
- **git**, and a GitHub account if you plan to open a PR.

## Getting set up

```sh
git clone https://github.com/HOZHENWAI/Beets-Plugin_VGMdb
cd Beets-Plugin_VGMdb
uv sync
```

`uv sync` creates `.venv/` and installs the runtime deps plus the `dev`
dependency group (pytest, pytest-cov, black, pylint, tox, tox-uv). You do not
need to activate the venv — prefix commands with `uv run` (e.g. `uv run
pytest`) and uv uses the project environment. If you prefer an activated shell,
`source .venv/bin/activate` (POSIX) / `.venv\Scripts\Activate.ps1`
(PowerShell) also works.

Verify the setup:

```sh
uv run pytest        # the offline suite; should pass end to end
```

## Running the tests

The suite is **fully offline** — no network, no real vgmdb.net, no touching your
real beets config. Two mechanisms make that true, and you should preserve both
when adding tests:

- **`tests/conftest.py`** has an autouse fixture (`isolated_beets`) that points
  `BEETSDIR`/`HOME`/`USERPROFILE`/`APPDATA` at a per-test temp dir and resets
  `beets.config`. Every test starts from a clean, throwaway beets config.
- **`tests/util.py`** provides `StubClient`, an in-memory stand-in for
  `vgmdb_client.Client`, and `load_album(name)` to hydrate the JSON fixtures in
  `tests/fixtures/`. Inject a stub by assigning `plugin._client = StubClient(...)`
  — the plugin builds its client lazily and never overwrites an already-set one.

Common invocations:

```sh
uv run pytest                                  # everything, with coverage
uv run pytest tests/test_mapping_album.py      # one file
uv run pytest -k enrichment                     # by keyword
uv run pytest -x -vv                            # stop on first failure, verbose
uv run pytest --no-cov                          # skip coverage for a faster loop
```

Coverage is configured in `pyproject.toml` (`--cov=beetsplug.vgmdb
--cov-report=term-missing`) and is informational — `fail_under = 0`, so
coverage never fails the build, but keep new code covered.

### The beets compatibility matrix

The plugin supports beets 2.0, 2.4, and latest across Python 3.10–3.13. That
matrix is the whole reason `compat.py` exists, and CI runs it on every push/PR.
Reproduce it locally with tox (driven by `tox-uv`, so it reuses uv):

```sh
uv run tox                        # the full matrix — every Python × beets combo
uv run tox -e py312-beetslatest   # a single cell
uv run tox -e py310-beets20       # oldest supported combo
```

Environment names follow `py{310,311,312,313}-beets{20,24,latest}`
(`tox.ini`). When you change anything in `compat.py` or touch a beets API,
run at least `py310-beets20` and `py313-beetslatest` — the two ends of the
range are where version drift bites.

## Code style and linting

CI's `lint` job must pass. Both tools use a **100-column** line length:

```sh
uv run black beetsplug/vgmdb tests        # format (drop --check to write)
uv run black --check beetsplug/vgmdb tests
uv run pylint beetsplug/vgmdb
```

pylint config lives in `pyproject.toml`. A few plugin-API realities are already
disabled there (`unused-argument`, `too-many-arguments`, …) because beets hook
signatures are fixed by the framework — don't fight those. `max-module-lines`
is 500; if a module is growing past that, that's usually a signal to split it.

## Debugging

There are three distinct things you might want to debug, each with a different
approach.

### 1. Debugging the plugin logic in isolation (fastest loop)

Because mapping is pure and the client is stubbable, most plugin logic is
debuggable straight from a test with no beets machinery in the way:

```sh
uv run pytest tests/test_mapping_album.py -k some_case --pdb        # drop into pdb on failure
uv run pytest tests/test_plugin_search.py -s                         # let prints/logs through
```

- `--pdb` opens a post-mortem debugger at the point of failure.
- Add `breakpoint()` anywhere in the source and run with `-s` to stop there.
- Write a throwaway test that builds a `VGMdbPlugin`, assigns a `StubClient`
  loaded with a fixture, and calls the hook you care about — that reproduces
  almost any bug deterministically and offline. See `tests/test_integration.py`
  for the pattern of loading the plugin through beets' own machinery.

### 2. Debugging against a real (sandboxed) beets

To exercise the plugin the way a user would — real `beet import`, real prompts,
real network to vgmdb.net — without polluting your actual beets library, point
`BEETSDIR` at a scratch folder inside the repo. Everything beets writes
(config, SQLite library, state) then stays under that folder.

POSIX:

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

PowerShell (Windows):

```powershell
New-Item -ItemType Directory -Force sandbox\music | Out-Null
@'
directory: sandbox/music
library: sandbox/library.db
plugins: vgmdb
vgmdb:
  autosearch: yes
'@ | Set-Content sandbox\config.yaml

$env:BEETSDIR = "$PWD\sandbox"
uv run beet import C:\some\test\album
uv run beet vgmdb-auth
```

Keep the sandbox out of git (it's already gitignored). Delete the folder to
start clean.

**Turn on beets' logging** — this is the single most useful debugging switch,
because the plugin logs its decisions (`self._log.debug(...)`) at each step:

```sh
BEETSDIR=./sandbox uv run beet -vv import ~/some/test/album
```

`-v` is info, `-vv` is debug. You'll see title sanitisation, search queries,
credential loading, and Cloudflare/auth errors as they happen.

### 3. Stepping into the beets call stack

Sometimes the bug is in *how beets calls the plugin* (candidate proposal,
distance weighting, metadata application), not in the plugin itself. Two ways
to get there:

- **From a test (recommended).** `beets.autotag.tag_album(...)` runs the real
  matching pipeline against stubbed data. Set a breakpoint inside the plugin
  hook (e.g. `candidates` or `track_distance`), run the test under `--pdb`/`-s`,
  and walk *up* the stack with pdb's `u` to see the beets frames that led there.
  `tests/test_integration.py::test_import_by_vgmdb_id_lands_in_library` is a
  ready-made entry point.
- **From a live import.** Add `breakpoint()` in the hook and run `beet import`
  with `BEETSDIR` set (import is interactive, so a plain pdb prompt works). Step
  through `beets/autotag/match.py` and `beets/importer.py` to see where hooks
  are dispatched.

Where beets enters the plugin, worth knowing when reading the stack:

| beets does… | …by calling |
|-------------|-------------|
| gather match candidates during import | `candidates()` (only when `autosearch`) |
| fetch a specific album (id / URL / `[V]` prompt) | `album_for_id()` |
| score a candidate track / album | `track_distance()` / `album_distance()` |
| offer extra import menu choices | `before_choose_candidate_event()` → `[V]`/`[Q]` |
| run `beet vgmdb-auth` | `commands()` → `auth.auth_command` |

Note the compat shim imports some **private** beets symbols
(`match._add_candidate`, `match._recommendation`, `match.Proposal`). They're
shape-stable across 2.x but can move; the CI matrix is what guards against that
drift, which is another reason to run tox after touching `compat.py`.

### Debugging in PyCharm

The repo already carries `.idea/` for JetBrains users. To debug with
breakpoints in the IDE:

1. Set the project interpreter to `.venv` (Settings → Project → Python
   Interpreter → Add → Existing → `.venv/`).
2. **Debug a test:** just click the gutter run/debug icon next to any test
   function, or make a *pytest* run config targeting `tests/`. Breakpoints in
   `beetsplug/vgmdb/` and in beets itself will be hit.
3. **Debug a live import:** create a *Python* run config with module `beets`
   (Run → Edit Configurations → module name `beets`), script parameters like
   `-vv import /path/to/album`, and an environment variable
   `BEETSDIR=<repo>/sandbox`. Run it in debug mode. Because import is
   interactive, use the Debug console for the prompt.

## Working with fixtures

Offline tests are driven by JSON in `tests/fixtures/` (`album_full.json`,
`album_minimal.json`, `vgm_collection.json`). These are serialised
`vgmdb_client` models. To add coverage for a new album shape:

1. Capture or hand-write JSON that validates against the relevant
   `vgmdb_client` model (`Album.model_validate(...)` is what `load_album` uses).
2. Save it under `tests/fixtures/`.
3. Load it in a test via `load_album("your_fixture.json")` and feed it through
   `StubClient(albums={...})` or the mapping functions directly.

Prefer minimal fixtures that isolate the case you're testing; reserve
`album_full.json` for end-to-end/integration coverage.

## Authentication in development

vgmdb.net is behind Cloudflare. For *offline* work you never need credentials —
the stubbed client sidesteps it entirely. You only need real credentials when
debugging against live vgmdb.net (approach #2 above):

1. Open <https://vgmdb.net>, pass any Cloudflare challenge.
2. Devtools → Network → right-click a vgmdb.net request → **Copy as cURL (bash)**.
3. `BEETSDIR=./sandbox uv run beet vgmdb-auth`, paste, finish with an empty line.

The pair is validated against a live album page and written to
`vgmdb_credentials.json` in the (sandbox) config dir with `0600` permissions.
**Never commit a credentials file or paste a real `cf_clearance` into an issue
or PR** — it's tied to your IP/session and is effectively a live cookie.

## Submitting changes

1. **Branch** off the current development branch (`v2` at time of writing), not
   `main`.
2. **Add or update tests.** New behaviour needs a test; a bug fix needs a test
   that fails before the fix. Keep tests offline (stub the client, use
   fixtures).
3. **Run the checks that CI runs** before pushing:
   ```sh
   uv run pytest
   uv run black --check beetsplug/vgmdb tests
   uv run pylint beetsplug/vgmdb
   uv run tox -e py310-beets20 -e py313-beetslatest   # if you touched compat / a beets API
   ```
4. **Update docs** where user-facing: the `README.md` config/compat sections
   and `CHANGELOG.MD`.
5. **Open a PR** against the development branch. Describe what changed and,
   for compatibility-sensitive changes, which beets versions you exercised.

CI (`.github/workflows/ci.yml`) will re-run the full Python × beets matrix plus
lint. Green CI is expected before merge.

## Questions

Open an issue on the [tracker](https://github.com/HOZHENWAI/Beets-Plugin_VGMdb)
if you're unsure how something is meant to work, or if this guide led you
astray.
