# Phase 1 · 0103 — Dashboard viewmodel foundation

## Implemented

- `server/viewmodels/dashboard.py` builds a single Dashboard bundle from
  `core.aggregate.build_frames`, `apply_view`, `summarize`, `trend`, map/weapon/band
  aggregators and `core.dashagg.build_tab_data`.
- No Streamlit or Plotly imports are used by the viewmodel.
- The response contains language-neutral metric IDs, summary values, chart-ready
  records, all eight Dashboard tab projections, pending/missing match IDs and
  benchmark data.
- The same bundle backs `GET /api/dashboard/bundle` and all
  `GET /api/dashboard/{tab}` routes. A short TTL/LRU cache is keyed by player,
  library/cache fingerprint, normalized filters and stats/benchmark versions.
- Exact distance limits are applied to duel rows only; match-level metrics remain
  unchanged, matching `core.aggregate`'s existing filter semantics.

## Explicit gaps

- `exclude_multi_target` is reported in `unsupported_filters`: the existing cached
  duel schema has no multi-target field. It is not silently mapped to the unrelated
  low-confidence flag.
- Match-page viewmodels (overview/shooting/duels/utility/map/replay) are not yet
  implemented. They require a separate inspection of the match-page data paths and
  the `ui.roundrep.round_payload` contract.
- Golden comparison fixtures against Streamlit have not yet been captured. The
  legacy pages remain untouched and continue to be the reference implementation.
- Server-generated localized prose for insight/coach cards is not yet added; raw
  insight structures are returned for the next extraction pass.

## Validation

The targeted API/viewmodel tests are run independently of the legacy Streamlit test
suite. A local `demoparser2` stub was used only to import the application; no demo
parsing test was run against the stub.
