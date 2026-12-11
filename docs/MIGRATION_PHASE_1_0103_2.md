# Migration phase 1 — match viewmodels (0103.2)

This slice adds read-only Match API projections while leaving the Streamlit pages intact.

## API

- `GET /api/matches/{demo_id}/bundle` returns match metadata and data projections for `overview`, `shooting`, `duels`, `utility`, `map`, and `replay`.
- `GET /api/matches/{demo_id}/replay/{round_no}` returns the raw parsed round timeline, round duels, and outcome for one round.
- Match filters are URL/query serializable: side, inclusive round bounds, weapons/classes, kill/death result, and distance bounds.
- Demo IDs are resolved through the library and the bounded `DemoLRU`; filesystem paths are never accepted from the client.

## Compatibility

The projections call existing `core` functions and do not modify `core/`, `store/`, source adapters, cache schemas, or Streamlit rendering. The API converts pandas/numpy data to strict JSON (`NaN` and infinities become `null`).

## Deliberate limits

- The match bundle exposes chart/table-ready rows and raw replay round data; the browser replay payload/renderer port is a separate frontend slice.
- Radar image/geometry delivery is not yet included; map points and map name are present.
- Match analysis thresholds currently use the same defaults as the legacy shell (40 u/s, 500/1500 units, 3-second duel window). Settings wiring is a later configuration slice.
- Multi-target exclusion remains unsupported because the existing duel cache does not expose a reliable target-count field.
- Golden parity fixtures against the Streamlit pages remain outstanding.
