# Streamlit → FastAPI/React migration inventory (phase 0)

Inventory is based on the current `main` snapshot used for patch `0100`. The
legacy app remains the behavioural reference until phase 6.

| Page / surface | Data required | Existing data providers | Plotly / UI coupling in `views/` |
|---|---|---|---|
| Dashboard · Overview | player summary, trend, KPIs, map rows, insight/focus cards, recent matches | `core.dashagg`, `core.aggregate`, `views.dash_common`, `store.benchmarks`; `core.summary` | **Mixed**: `views/dash_overview.py` calculates headline/score display data and builds figures; `views/dash_common.py` owns shared trend/radar figures and Streamlit rendering. |
| Dashboard · Aim / Shooting | shot distributions, aim error, first-shot accuracy, spray and hitgroup aggregates | `core.aggregate`, `core.shots`, `core.dashagg` | **Mixed**: `views/dash_shooting.py` assembles chart data and `go.Figure`/traces in the same render functions. |
| Dashboard · Duels | duel outcomes, opening/trade splits, distance/weapon breakdowns, loss causes | `core.duels`, `core.openings`, `core.dashagg` | **Mixed**: `views/dash_duels.py` computes display tables and constructs Plotly charts. |
| Dashboard · Movement | speed bins, movement before shots, accuracy while moving/still | `core.aggregate`, `core.dashagg` | **Mixed**: `views/dash_movement.py` prepares grouped values and builds Plotly bars in page functions. |
| Dashboard · Utility | grenade quality/quantity, flash assists, damage and usage | `core.utility`, `core.nades`, `core.dashagg` | **Mixed**: `views/dash_utility.py` combines metric preparation with chart construction. |
| Dashboard · Impact | opening impact, trades, KAST split, clutches, role/timing | `core.impact`, `core.openings`, `core.dashagg` | **Mixed**: `views/dash_impact.py` prepares presentation aggregates and Plotly figures inline. |
| Dashboard · Maps | map-level summaries, radar/position data | `core.aggregate`, `core.dashagg`, `mapview` | **Mixed**: `views/dash_maps.py` builds bar/scatter figures and calls Streamlit. |
| Dashboard · Progress | time-series summaries, daily activity, personal records | `core.dashagg`, `core.summary`, `store.benchmarks` | **Mixed**: `views/dash_progress.py` builds calendar heatmap/trend figures inline. |
| Matches | library records, match filters, import/download/analyze queue state | `core.matchlist`, `store.library`, `sources.*`, `downloads.py`, `jobqueue.py` | Primarily Streamlit orchestration and table rendering; match data/filtering and queue operations are interleaved in `views/matches.py`. |
| Match · Overview | match summary, player rows, score, rounds | `core.matchstats`, `core.summary`, `core.roundstats` | Streamlit layout; inspect per-function boundaries during phase 1. |
| Match · Shooting | shots, aim telemetry, hitgroups and weapon stats | `core.shots`, `core.aggregate`, `core.matchstats` | **Mixed**: `views/shooting.py` prepares risk/scatter data and Plotly figures in render path. |
| Match · Duels | duel timeline and duel detail | `core.duels`, `core.matchstats` | Streamlit tables/cards; inspect extraction boundary in phase 1. |
| Match · Utility | grenade events/effects and utility metrics | `core.utility`, `core.nades`, `core.matchstats` | Streamlit composition; underlying event/metric data is in core. |
| Match · Map | positions, radar, event overlays | `core.replay`, `core.roundstats`, `mapview` | **Mixed**: map rendering is coupled to Plotly in `views/map.py` and `mapview.py`. |
| Match · Replay | round payload and 2D replay | `core.replay`, `ui.roundrep` | JS renderer already separated as `ui/roundrep.js`; Python wrapper `ui/roundrep.py` remains Streamlit-specific. |
| Settings | accounts, storage, cache, sources, preferences | `store.*`, `sources.*`, `store.paths` | Streamlit UI around existing persistence/service functions. |
| Guide / Extras | static explanatory content and diagnostics | `i18n/*.toml`, `core.checks` | Mostly Streamlit presentation; low data-model complexity. |

## Confirmed assumptions

- No `import streamlit` / `from streamlit` statements exist under `core/`,
  `store/`, or `sources/` in the inspected snapshot. These layers can be imported
  by FastAPI without carrying Streamlit into their module graph (their transitive
  imports still need regression tests as routes are added).
- The Plotly extraction work is concentrated in `views/dash_*.py`,
  `views/dash_common.py`, `views/shooting.py`, and `views/map.py`. The page
  render functions currently combine preparation of chart series with Plotly
  figure construction. `core/dashagg.py` is already a valuable framework-free
  seam: its tab-data builder returns dictionaries/dataframes and does not draw.
- `core/filters.py` already contains framework-free shot/duel filtering. The
  phase 1 `FilterSpec` should adapt and extend it, not replace it wholesale.

## Extraction order proposed for phase 1

1. Reuse `core.dashagg` and existing aggregate/view objects for Dashboard data.
2. Extract JSON-safe chart-series builders from each `views/dash_*.py` render
   function; leave Plotly figure builders as legacy adapters until parity.
3. Extract match overview/shooting/duel/utility/map payload builders, keeping
   `ui.roundrep.js` as the existing replay renderer.
4. Move the match list's pure filtering/sorting away from Streamlit callbacks;
   keep `sources`, `store`, `downloads`, and `jobqueue` as the service layer.
