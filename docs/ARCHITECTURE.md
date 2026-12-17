# Architecture

One page about how CS2-AimAudit is put together: the module map, the
one-way dependency rule, the data-driven table schema, and the recipes for
the most common changes. `tests/test_static.py` enforces most of what is
written here, so the doc and the guardrails stay honest.

The app is a local web app: a FastAPI server on 127.0.0.1 computes
everything in Python (`core/`) and serves a React client (`web/`). The
browser never parses demos and the server never renders HTML.

## Module map

| Module | Responsibility |
| --- | --- |
| `server/app.py` | FastAPI factory: the `/api/*` routers behind a per-process token (`/api/session`, header `X-AimAudit-Token`, loopback Host only) and the built web client (`web/dist`) with an SPA fallback. |
| `server/__main__.py` | `python -m server [--port N] [--open]`: the local server `start.bat` runs. |
| `server/api/` | Thin routers: library, imports, jobs, filters, matches (bundle + replay), dashboard (bundle + one tab), settings, system. |
| `server/services/` | The parsed-demo LRU (`cache.py`), the background job manager (`jobs.py`: analyze / download / aggregate), the library glue and job events. |
| `server/viewmodels/` | JSON read models built from `core`: `match.py` (the match bundle per tab), `tables.py` (the overview / weapons / duels / utility grids through `ui/schema.py`), `dashboard.py` (cross-match bundle + `dashboard_tab`), `replay.py` (round payloads), `localization.py`. |
| `desktop/launcher.py` | The Windows desktop shell: the same FastAPI app on a free port inside a WebView2 window (pywebview); packaged by `tools/build_desktop.ps1`. |
| `web/src/main.tsx` | React entry: API bootstrap, the router (every page is a lazy chunk), React Query. |
| `web/src/pages/` | Dashboard, Dashboard modules (Aim / Duels / Utility / Impact / Maps / Progress), Matches, Match (overview / shooting / duels / utility / map / replay tabs), Settings. |
| `web/src/components/DataTable.tsx` + `styles/table.css` | The universal grid: draws the server table payloads (num / text / badge / icon cells, grades, bars, sticky columns, sort, the Basic / All-columns switch); `simplePayload` builds the same payload client-side for plain rows (`RowsTable.tsx`). |
| `web/src/components/charts.tsx` | Recharts wrappers on the theme tokens (`TrendChart`, `BarList`); `Sparkline.tsx` is plain SVG so the dashboard home does not load the chart library. |
| `web/src/replay/` | The 2D replay renderer (`roundrep.js` + `.css`, vanilla canvas, mounted by `components/ReplayCanvas.tsx`) and its DOM helpers. |
| `web/src/lib/` | API client, i18n (`/api/i18n/<lang>`), cell formatting (`cells.ts`, `fmt.ts`), URL filter state (`params.ts`), generated tokens (`tokens.ts`). |
| `ui/table.py` | `Col` and `table_payload`: rows + columns -> the compact JSON payload (`cols`, `rows` of `[raw, display, bar fraction, tone, grade]` cells). |
| `ui/roundrep.py` | `round_payload`: the pure JSON model of one round for the 2D replay (icons, economy runs, grenades, `thr`). |
| `ui/radar.py` | The toned radar image as a data URI (Pillow, cached), shared by the map tab and the replay. |
| `theme/` | Design tokens (`tokens.toml`) and the loader; `tools/sync_theme.py` generates `web/src/styles/tokens.css` and `web/src/lib/tokens.ts` from them. |
| `core/matchlist.py` | The unified match list: provider records + library entries + summaries merged into `MatchRow`s (no parsing). |
| `core/aggregate.py` | The Dashboard's pure aggregates over the cached per-match summaries (frames, the filter view + previous window, summary, trend, breakdowns, distribution, insights, best/worst) - pandas only, unit-tested. |
| `core/matchstats.py` | The per-match summary cache behind the Matches table and the Dashboard (compute from a parsed demo, read/write/drop the JSON cache, resolve "me"). Schema v2 adds the raw counts, per-side / per-weapon blocks and compact duel rows; v3 the round facts of `core/roundstats.py` and the counter-strafe counts. |
| `core/nades.py` | The utility frames `load_demo` builds into `Demo.nades / blinds / util_hurts / held`: grenade throws by kind, `player_blind` rows, grenade / fire damage, the grenades carried at each death (inventory a tick before; `None` when the parser cannot read it). |
| `core/utility.py` | `utility_table`: per-player grenade numbers (throws, enemies / teammates flashed, blind time, flash assists, HE / fire damage, unused utility) under the round / side filter. |
| `core/roundstats.py` | Rating 1.0 (`rating1`) and the per-round facts of a match for one player or every player (`players_facts`, optional round / side filter), overall and per side: KAST rounds, rounds died / won, assists and flash assists, 0-5 kill rounds, 1v1-1v5 clutches (the counts behind Rating 1.0, KAST, clutches and multi-kills). |
| `core/model.py` | Constants, the `Demo` container, pure helpers (weapons, angles, `wilson_ci`). |
| `core/filters.py` | `Filters`, round halves/pistol rounds, `apply_filters`. |
| `core/ids.py` | SteamID resolution (`build_id_lookup` / `fix_ids`) and frame normalization (punch, alive, fire-tick speed). |
| `core/unpack.py` | Compressed demos: `.bz2` / `.gz` / `.zip` / `.zst` stream-decompression into `cache/unpacked`, `.part` safety, ValueError contract. |
| `core/phases.py` | The parse phases `load_demo` walks through (players, events, warmup / knife / restart exclusion, grenade throws / damage split off the gun events, `player_blind`, tick table, mouse, totals, round windows). |
| `core/loader.py` | `load_demo` orchestration + `PARSE_VERSION` (hash of the core package), `state.json`, per-round sides, the parsed-demo cache. |
| `core/shots.py` | `shots_table` (one row per gun shot: speed, dist, state, hit), `hurts_table` (the hits with their round, side and the dist of their shot, for the filters) + `add_stop_quality` / `add_risk`. |
| `core/duels.py` | `build_duels`, `duels_for`: the shots both duelists fired, aimed at each other, with the first-shot numbers. |
| `core/openings.py` | Round structure: `round_outcomes` / `round_winners`, `openings_table`, the shared `_enemy_kill_rows` / `_round_side_keep` / `_top_weapon`. |
| `core/impact.py` | `impact_stats`: openings, trades, multi-kills, assists from the enemy-kill rows. |
| `core/summary.py` | `player_summary` (overview row with the scoreboard's Rating / KAST / ADR / assists / 2K+ / clutches, best / died-to weapons; `facts=False` skips that per-round pass for the cache), `weapon_stats`, `hitgroup_counts`, `_hurts_of`. |
| `core/replay.py` | `round_replay_data` (incl. the `ECONOMY_PROPS` tick columns and the round's grenades: flights from `parse_grenades` cut where they went off, smoke / fire / flash / HE / decoy effects from the detonate events; parsed once per demo file in `_nade_memo`; the round's length `round_s` from the game rules' `m_iRoundTime`, read in the same tick parse - the clock over the map), `round_duels` (incl. kill-modifier flags), `duel_telemetry`, radar transforms. |
| `core/checks.py` | `data_checks`, `debug_report`. |
| `core/__init__.py` | Facade: star-imports the `__all__` of every submodule. |
| `ui/schema.py` + `ui/tables.toml` | The table schema: loader, `build_cols`, `payload` (the JSON table payload the web grid draws), `validate`; the TOML is the single source of truth for grids (incl. `[table.matches]`). |
| `ui/icons.py` | The icon set loader: SVG sanitizer, SHA-256 verification, weapon-name aliases, `weapon_cells` for grids, `bundle` / `weapon_labels` for the replay. |
| `sources/model.py` | The match-import model: `MatchRecord`, `DemoState`, the Steam config and the localized `ProviderError` family. |
| `sources/http.py` | Shared urllib transport: timeouts, 429/Retry-After and 5xx retries, streaming downloads to `.part`, https-only, `AIMAUDIT_OFFLINE`. |
| `sources/steam_gc.py` | Dependency-free protobuf wire reader for `CMsgGCCStrike15_v2_MatchList` (field numbers from SteamDatabase/Protobufs). |
| `sources/steam.py` | boiler-writter runner + hash-pinned install, recent match lookup and Valve demo downloads. |
| `sources/inbox.py` | The CS2 replays folder (Watch -> Your Matches) as a match source (registry + libraryfolders.vdf). |
| `sources/__init__.py` | Facade: `list_matches`, `fetch_demo`, `import_local` - the only calls the Matches page makes into the package - plus the `matches.json` cache glue (`read_cache` / `write_cache` / `cache_time`). |
| `i18n.py` | Thin loader: `STR`/`LANGS`/`make_t` built from the `i18n/<lang>.toml` files; fails fast on a missing `en.toml`, a non-flat file or a file/LANGS mismatch. |
| `i18n/en.toml` + `i18n/ru.toml` | The UI strings, one flat table per language; every UI text goes through `t("key")` literals, missing keys fall back to `en.toml`. |
| `store/` (package) | The ONE place that knows where files live; the facade re-exports everything so `store.X` is unchanged. |
| `store/paths.py` | The `data/` folder next to `start.bat`: AIMAUDIT_DATA_DIR, the read-only fallback, every subfolder, file names / demo ids, `log_note`. |
| `store/library.py` | The demo library: copies AND linked demos, add / relink / delete, the disk sync that adopts dropped files. |
| `store/caches.py` | Parsed / matchstats caches (parse keys, LRU pruning, drop_matchstats), the storage report and the clear actions. |
| `store/jsonio.py` | `read_json` / `write_json`: atomic writes, a broken file reads as empty. |
| `store/importdata.py` | accounts.json / matches.json: atomic writes, a corrupt file counts as empty. |

Support: `tests/` (pytest: unit tests on synthetic matches, API contract
tests, `test_static.py` the static guardrails, `test_roundrep_js.py` +
`tests/js` the replay renderer under jsdom), `web/src/**/*.test.ts`
(vitest), `tools/` (`fetch_radars.py`, `fetch_icons.py`, `inspect_rounds.py`,
`sync_theme.py`, `build_desktop.ps1`).

## Navigation and state

Navigation is the React router: `/` (Dashboard), `/aim`, `/duels`,
`/utility`, `/impact`, `/maps`, `/progress` (Dashboard modules),
`/matches`, `/match/<demo id>/<tab>` and `/settings`. Everything a link
should restore lives in the URL query (`lib/params.ts`: the dashboard and
match filters; empty and "all" values are dropped), so a reload or a
shared link reopens the same view. Server data goes through React Query
(the match bundle keeps the previous data while filters change); the
small client store (`store/app.ts`, zustand) holds only the language.

The match page fetches ONE bundle per demo + filters + language
(`/api/matches/<id>/bundle`), cached on the server (`server/viewmodels/match.py`);
the replay tab asks for single rounds. The Matches table never parses
demos: its number cells come from `core/matchstats.py`'s JSON cache
(`data/cache/matchstats/`, keyed like the parsed cache), filled when a
match is analyzed. Who "me" is: the `me_sid` remembered in the library
entry first, else the accounts' SteamID64 when they played.

## Where files may live

Nothing may be written outside the app folder: `start.bat` points `TEMP`,
`USERPROFILE`, pip's and npm's caches and Python's `.pyc` folder into `data/`.
The `store` package is the only module that decides locations. Everything
else asks it (`demos_dir`, `unpacked_dir`, `parsed_dir`, `radars_dir`,
`icons_dir`, `logs_dir`, `state_path`) and never calls `tempfile.gettempdir`,
`mkdtemp`, `Path.home` or reads `APPDATA` / `LOCALAPPDATA` / `USERPROFILE`
itself (`tests/test_static.py` enforces it). Demos are added **by path** (a
linked entry, nothing copied); only a browser upload is copied into
`data/demos`. Removing a linked demo never touches the user's file.

## Dependency direction

```
ui/  theme/  i18n.py          leaf libraries: payload builders, no app knowledge
        ↑
      core/                    parsing + metrics (matchlist may import
        ↑                      sources.model + store, matchstats may import store)
        ↑
server/viewmodels  services    JSON read models, caches, jobs
        ↑
server/api   server/app.py     HTTP only, no logic
        ↑
web/  (React, over HTTP)      draws the payloads, formats nothing the server owns

sources/                    match import (Steam): a leaf like core/; may
                            import store for paths (the store package is a
                            stdlib-only leaf under everything).
```

`tests/test_static.py` enforces:

1. **No import cycles** anywhere in the Python graph.
2. **Layering**: `core`, `ui`, `theme`, `sources` and `store` never import
   `server`, `desktop`, FastAPI or uvicorn.
3. **Module size**: every app-code module fails the check past 1500 lines.
4. **i18n** (every `t("key")` in Python and in `web/src` exists in both
   locales, one English fallback per key), **colours** (no literals in
   `ui`, `server`, `i18n`), **launcher**, **generated tokens**; the table
   schema is in `tests/test_tables.py`.

Rules of the road, in one breath: numbers are computed in `core`, shaped
in `server/viewmodels`, drawn in `web`; colors only through `theme` tokens
(CSS variables in the client); every UI string through `t("key")`.

## The table schema (`ui/tables.toml`)

Grids are described by data, not by hand-built column lists. Three layers:
- `[metric.<id>]` — one column definition: `kind` (`num | text | badge |
  icon`), `fmt` (a `str.format` spec, units inside: `"{:.1f}%"`,
  `"{:.0f} u"`), `best` (`high | low | none` — what sorts first), `grade`,
  `bar`, `tone`, `sort_by` (another data column holding the raw sort
  value), `sticky`, `label` (an i18n key, default `col_<id>`), `help`,
  `title_by` (for `icon` columns: the data column holding the display
  name — the tooltip AND the no-icon text fallback) and `tones` for
  badges (raw value → tone token).
- `[table.<id>]` — the column order, the `basic` subset for the
  Basic/All-columns switch, the `stripe` rule (row tint by a data field),
  `selectable`, and `extra` (data columns rows carry but
  never display: sort keys, stripe sources).
- `[table.<id>.override.<col>]` — per-table tweaks on top of the metric
  (e.g. `overview` grades `kdr` with `[0.7, 1.0, 1.4]`, `weapons` turns
  the `hs` flag column into a percentage).

Value colouring (`grade`): `none` keeps the plain text colour; `auto`
grades by the value's position inside the column; `[bad, good]` slides
from red below `bad` to green above `good`; `[bad, ok, good]` adds a
neutral plateau (`ok`) between them — below `ok` the value slides toward
red, above toward green. Bars (`bar`) are cell backgrounds: `pct` for
0..100 values, `rel` for a share of the column maximum; `tone` names the
colour token. All colours resolve through `theme` tokens, never literals.

`ui/schema.py` exposes `build_cols(table_id, all_columns=...)`,
`payload(table_id, rows, ...)` (the one-liner the viewmodels call; every
column is sent, each flagged `bs` when it belongs to the basic set, so the
client switches Basic / All columns without a refetch),
`columns(table_id)` (data column names to prepare) and `validate()`.
`validate()` checks that i18n keys exist in both locales, `fmt` actually
formats a test number, `grade`/`best`/`bar`/`tone` values are legal
(`ok` between `bad` and `good`, `bad != good`), `basic ⊆ columns`,
`sort_by`/`stripe`/`extra` references resolve, and colour tokens exist in
`theme/`. It runs in `tests/test_tables.py`, so a broken edit to the
TOML fails CI, not the browser.

## Weapon and status icons (`ui/icons.py`)

The tables (an `icon` cell shows the weapon silhouette) and the 2D replay
(duel cards, player list, the canvas name plates) draw flat
white silhouettes in the CS2 kill-feed style. The art is Valve's and is
NEVER committed: `tools/fetch_icons.py` downloads it once into
`data/icons` (pinned SHA-256 per file, sanitized content; `--source game`
can instead decompile newer icons straight out of an installed CS2 via
Source2Viewer-CLI — see docs/ASSETS.md for the whole provenance story,
including what could not be verified against a real install).

`ui/icons.py` is the one loader everything asks:

- `sanitize_svg()` runs when the fetcher saves AND again when the loader
  reads — scripts, `on*` handlers, `foreignObject`, external references
  and DOCTYPEs never survive; a hash mismatch means "no icon", never an
  exception.
- `weapon_id()` / `weapon_key()` / `weapon_cells()` map demo weapon
  names to icon keys (with aliases: `usp` → `usp_silencer`, `p2000` →
  `hkp2000`, `knife_*` → `knife`) plus the localized label.
- `payload(keys)` builds the `{key: [data-uri, w, h]}` dicts of the grids;
  `bundle()` / `weapon_labels()` are the whole set for the 2D replay.

Rendering rule: an icon is NEVER inlined as raw SVG. It enters the DOM as
a base64 data URI behind CSS `mask-image` (colour = `background-color`)
or is tinted on canvas through an alpha-mask `source-in` composite — part
of the art carries no white `fill` and would render black otherwise.
Without the icon set every call answers "none" and the UI falls back to
the localized weapon / event name as text; `AIMAUDIT_NO_ICONS=1` opts out
of the download, `AIMAUDIT_ICON_DIR` points tests at a fixture folder.

## How to add a metric (a `tables.toml` row)

1. Compute it: extend the producing function in the metric module it
   belongs to (`core/summary.py::player_summary` for overview-style rows,
   `weapon_stats` for weapons, `core/duels.py::build_duels` for duels,
   `core/shots.py::shots_table` for shot-level cells) and add the raw
   column to the DataFrame.
2. Describe it: add a `[metric.<id>]` block with `fmt`, `best`, `grade`,
   `bar`, `tone` as needed, plus `col_<id>` (and optional
   `col_<id>_help`) in **both** language files.
3. Place it: add the id to the `columns` list (and `basic` if it belongs
   in the default view) of the target `[table.<id>]`.
4. Feed it: the table builder in `server/viewmodels/tables.py` prepares
   the rows dict - add the column under the same key.

`pytest` validates the schema, i18n keys and tokens. The client needs no change.

## How to add a table

1. Add `[table.<id>]` with `columns` (order), optional `basic`, `stripe`,
   `extra`, `selectable`; reuse `[metric.*]` blocks or add new ones, tweak
   per-table with `[table.<id>.override.<col>]`.
2. Build it in a viewmodel: `schema.payload("<id>", rows, t=t, ...)`, and
   put the payload into the bundle.
3. Draw it: `<DataTable payload={...} />` (`full`, `sort` / `onSort` for a
   shared sort across team tables, `onRowClick`, `trailing` for row actions).

## How to add a page or a match tab

1. A page: a component in `web/src/pages/`, a lazy route in `main.tsx`, a
   `nav_<id>` entry in `components/AppShell.tsx` and the label in both
   locales (`test_navigation_labels` checks it).
2. A match tab: add the id to `tabs` in `pages/MatchPage.tsx` and the
   `tab_<id>` label to both locales; put its data under
   `bundle["tabs"]["<id>"]` in `server/viewmodels/match.py` (keep it to
   what the tab draws - the bundle is one response).
3. Cover the viewmodel in `tests/test_match_viewmodel.py` and the route in
   `tests/test_server_api.py`.

## How to add a match source (a provider)

The import pipeline is `sources/`: a leaf package with no app knowledge
(enforced by `tests/test_static.py`). A new provider is four small pieces
plus one dispatch line:

1. **Model**: reuse `sources/model.py` - build `MatchRecord`s (win/loss from
   the player's own perspective, `demo` = a `DemoState` the UI can act on).
   Failures raise the localized `ProviderError` subclasses, never raw
   exceptions.
2. **Client**: a small class taking `(cfg, *, transport)` - the transport is
   always injected, so tests fake `get_json` / `download` and
   never touch the network. Use `sources/http.py` for anything HTTP: it
   owns the offline gate, https enforcement, retries and `.part` handling.
3. **Dispatch**: extend `sources/__init__.py::list_matches` / `fetch_demo`
   with the provider id; downloads end in `store.add_demo(...)` so hashing,
   dedup and the library stay in one place, then `_bind` writes the `match`
   field onto the entry.
4. **UI**: the Matches page renders whatever lands in `matches.json`
   (`sources.read_cache` through `/api/library`); usually only the row
   action is new. `core/matchlist.py` picks the provider up automatically.
5. **Tests**: fixtures in the documented response shapes, a fake transport
   and (for helpers) a fake runner - see `tests/test_sources.py`.

Rules that are easy to break: the network runs only on explicit button
presses (opening a page reads the cache only); secrets live in
`data/secrets.json` or environment variables, never in accounts, caches,
logs or URLs; anything downloaded from the network is hash- or
shape-verified before it runs (`boiler-writter.exe` is the precedent).

## Where cross-match aggregates live

The Dashboard draws its numbers from `core/aggregate.py` and
`core/dashagg.py`, fed by the per-match summaries of `core/matchstats.py`
(cached under `data/cache/matchstats/`, keyed like the parsed cache: demo
id + code version), so an aggregate never parses demos either. Matches
whose summary is missing, stale or belongs to another player are
recomputed by an aggregate job (`server/services/jobs.py`).
`server/viewmodels/dashboard.py` builds the bundle; every Dashboard page
shares the one cached `/api/dashboard/bundle` response for the same filters
(`/api/dashboard/<tab>` projects a single tab for other clients).

## How to add a filter

1. Add the field to `FilterSpec` / `MatchFilterSpec` in `server/schemas.py`
   and map it onto `core.Filters` in the viewmodel.
2. Apply it where the data is cut: `core/filters.py` (`Filters` +
   `apply_filters`) for shot/duel-level filters.
3. Add the control to `components/DashboardControls.tsx` or
   `MatchControls.tsx` through `useFilterParams` (it lands in the URL).
4. Add expectations to `tests/test_filters.py` (semantics) and the API test.

## Tests and tools

```bash
pip install -r requirements-dev.txt
pytest                        # no .dem file, no network
npm ci --prefix tests/js      # once: jsdom for the replay renderer test
npm run typecheck --prefix web
npm test --prefix web
npm run build --prefix web    # web/dist, served by python -m server
python tools/sync_theme.py    # after editing theme/tokens.toml
```
