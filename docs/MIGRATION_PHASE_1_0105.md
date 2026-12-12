# Migration phase 1 — Match detail vertical slice (0105)

This slice connects the library to the Match API and renders the first read-only detail surface.

- Matches rows with a local demo ID open `/match/{demo_id}/overview`.
- Match navigation covers Overview, Shooting, Duels, Utility, Map and Replay.
- Overview renders the team score, per-player scoreboard and round outcomes.
- Shooting renders match metrics, hitgroup totals and weapon statistics.
- Duels renders player-perspective engagements; opponent names are resolved server-side.
- Utility renders per-player grenade/flash/damage totals when those frames exist.
- Map renders filtered kill/death events and coordinates; radar artwork is not yet connected.
- Replay selects a round and requests its raw tick telemetry, shots, kills, hits and duel windows. This is not yet the interactive 2D canvas player.

The page consumes the 0103.2 read models. It does not introduce new calculation formulas or modify the legacy Streamlit views. Filters beyond the current API query contract, radar asset delivery, and full 2D playback remain separate parity tasks.
