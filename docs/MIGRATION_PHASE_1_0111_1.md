# Migration phase 1 — Match radar map (0111.1)

The Match Map tab now renders an actual 2D kill/death map rather than only listing coordinates.

- The Match ViewModel reuses `core.load_radar`, `core.world_to_radar` and `core.on_lower_level`.
- When a calibrated radar is available, the server embeds the same toned radar image used by the existing Plotly map.
- When radar artwork is unavailable, the client renders normalized world coordinates on a square grid.
- Player positions use circles, opponent positions use diamond markers, and optional lines connect the pair. Kill/death filters and upper/lower floor selection are available.
- The underlying coordinate/event table remains below the map for exact values.

No core coordinate formulas or cache formats are changed. The projection tests cover both calibrated-radar and no-radar paths.
