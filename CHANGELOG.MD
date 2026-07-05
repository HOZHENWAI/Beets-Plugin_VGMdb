
# 2.0.0

Breaking:
- Plugin renamed `VGMplug` -> `vgmdb` (`plugins: vgmdb`, config section `vgmdb:`).
- vgmdb.info support removed; metadata now comes straight from vgmdb.net via
  the `vgmdb-client` library. Config keys `baseurl`, `searchalbumsurl`,
  `search_url`, `albumurl` removed.
- Config keys renamed: `lang-priority` -> `lang_priority`,
  `artist-priority` -> `artist_priority` (plural role names still accepted).
- Python >= 3.10 required.

New:
- `beet vgmdb-auth`: store Cloudflare credentials from a browser cURL paste.
- `max_candidates`, `transport.*` (timeout / min_interval / proxy) and
  `enrich.*` (rule-based or LLM per-track credit extraction) options.
- Fetch albums by VGMdb URL as well as numeric id / `vgmdb-<id>`.
- Offline test suite and a beets 2.0/2.4/latest x Python 3.10-3.13 CI matrix.

Known gaps:
- `label`, `genre`, `media` temporarily unpopulated (pending vgmdb-client
  publisher/category/media-format support).
- The import prompt choices (`V`/`Q`) from v1 now actually work (v1 crashed on
  missing imports).
- On beets >= 2.5, core matching no longer calls per-plugin distance hooks, so
  multi-language track-title distance is only effective on older beets; track
  titles are still selected by `lang_priority`, and `source_weight` works on
  all versions.
- With `autosearch: yes`, enrichment runs for every fetched search candidate
  (up to `max_candidates`), so `enrich.backend: llm` can incur several LLM
  calls per imported album; `enrich.backend: rules` is unaffected.

# Change Log
All notable changes to this project will be documented in this file.
 
The format is based on [Keep a Changelog](http://keepachangelog.com/)
and this project adheres to [Semantic Versioning](http://semver.org/).
 
[comment]: <> (## [Unreleased] - yyyy-mm-dd)
 
[comment]: <> (Here we write upgrading notes for brands. It's a team effort to make them as)

[comment]: <> (straightforward as possible.)
 
[comment]: <> (### Added)

[comment]: <> (- [PROJECTNAME-XXXX]&#40;http://tickets.projectname.com/browse/PROJECTNAME-XXXX&#41;)

[comment]: <> (  MINOR Ticket title goes here.)

[comment]: <> (- [PROJECTNAME-YYYY]&#40;http://tickets.projectname.com/browse/PROJECTNAME-YYYY&#41;)

[comment]: <> (  PATCH Ticket title goes here.)
 
[comment]: <> (### Changed)
 
[comment]: <> (### Fixed)
## [1.3.3] - 14-04-2025
### Fixed 
- fixed an issue when an artist type was missing from the returned albuminfo


## [1.3.2] - 03-04-2025
### Fixed 
- added user-agent to the request
### Added
- added an example docker-compose to self-host vmgdb.info

## [1.3.1] - 07-01-2024
### Fixed 
- missing published issue
### Added
- cover art url
## [1.3.0] - 04-01-2024
### Changed
Make auto import optional.

## [1.2.8] - 04-12-2023 
### Added
Added albumtype info.

## [1.2.4] - 05-03-2022 
### Fixed
Solved some blocking issues with the plugins.

## [1.2.3] - 31-08-2022 
### Fixed
Language not being properly used to select title

## [1.2.2] - 31-08-2022 
### Fixed
Language not being taken into account and additional name for tracks not being properly passed.

## [1.2.0] - 22-07-2022
  
Here we would have the update steps for 1.2.0 for people to follow.

```
pip install --ignore-installed https://github.com/HOZHENWAI/Beets-Plugin_VGMdb
```
### Added

- Nothing

### Changed
  
- [Beets-Plugin_VGMdb]
  Artist priority is now definable in the config with the key artist-priority, it expect a comma seperated string 
 
### Fixed
 
- [Beets-Plugin_VGMdb]
  Bug when no artist information could be found using vgmdb.info api.
  

## [1.1.2] - 31-05-2022
  
Here we would have the update steps for 1.1.2 for people to follow.

```
pip install --ignore-installed https://github.com/HOZHENWAI/Beets-Plugin_VGMdb
```
### Added

- Nothing

### Changed
  
- [Beets-Plugin_VGMdb]
  Artist priority now goes Composer->Performer->Arranger
 
### Fixed
 
- [Beets-Plugin_VGMdb]
  Bug when no artist information could be found using vgmdb.info api.
  