# Migration phase 1 — URL-driven filters (0108)

This slice wires the existing backend filter contracts into the React Dashboard and Match pages.

## Dashboard filters

- Period: 7d, 30d, 90d, all time, or explicit from/to dates.
- Player selection.
- Side, map multi-select, weapon multi-select and weapon-class multi-select.
- Duel type and minimum/maximum duel distance.
- All selections are stored in URL query parameters and shared by Dashboard, Aim, Duels, Utility, Impact, Maps and Progress.
- Filter option lists come from unfiltered cached frames, so choosing one map or weapon does not remove the other available choices.

## Match filters

- Side, inclusive round range, weapons/classes, kill/death result and distance bounds.
- Match filter state is URL-backed and sent to the Match bundle endpoint.
- Duel-to-Replay links preserve round, tick and victim so the matching duel opens preselected.

The API contract is tested for repeated query parameters, date ranges and range validation. `exclude_multi_target` remains explicitly reported as unsupported; the UI does not present it as an active control or pretend it was applied.
