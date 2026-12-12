# Migration phase 1 — shared 2D Replay renderer (0106)

This slice reconnects the existing 2D replay experience to the React match page instead of replacing it with a simplified visualization.

- The React client requests a localized replay payload from `GET /api/matches/{demo_id}/replay/{round_no}/payload`.
- The server uses the existing `core.round_replay_data`, `core.round_duels`, radar loader and `ui.roundrep.round_payload` contract. It supplies RU/EN labels and canonical theme colors.
- The existing `ui/roundrep.js` canvas renderer and `ui/roundrep.css` styles are reused directly by the React wrapper. There is no second renderer fork.
- The renderer's round bar changes the React-selected round without a full-page navigation.
- Duels rows can open Replay at the matching round and preselect the corresponding duel window.
- `ui.roundrep` now imports Streamlit component glue only inside the legacy render function, so the payload builder can be imported by FastAPI without importing Streamlit. Its default Streamlit rendering path is unchanged.

## Limits

Radar images are embedded by the existing payload builder when a calibrated local radar is installed; without it, the renderer falls back to its grid. Playback fidelity is reused from the Streamlit component source, but browser-level React integration still needs a full Node 24 build and visual QA. The headless replay JS tests require the `tests/js` npm dependencies and were skipped in this environment.
