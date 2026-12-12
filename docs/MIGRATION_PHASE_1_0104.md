# Migration phase 1 — React shell and Dashboard vertical slice (0104)

This slice replaces the static Vite placeholder with the first usable React 19 application surface.

- React Router, TanStack Query and Zustand are wired into the app.
- A shared API client handles the local session token, JSON requests and normalized API errors.
- Dashboard reads the real `/api/dashboard/bundle`: Rating, K/D, ADR, KAST and win-rate KPIs, per-match sparklines, benchmark profile scores, period/player URL state, and map-performance rows.
- Matches reads `/api/library` and displays the local demo cache.
- Navigation and language selection use the server's RU/EN translation dictionaries.
- Vite proxies `/api` to the local FastAPI process.
- `/api/session` returns the process token only to a loopback browser Origin carrying same-origin/same-site Fetch Metadata. The frontend keeps the token in memory only.

The legacy Streamlit application is unchanged and remains the complete UI. Aim, Duels, Utility, Impact, Maps, Progress, Settings and match-detail interactions remain explicit migration slices; this is not a feature-parity cutover.

## Validation

Backend API/viewmodel tests and Python compilation cover the session bootstrap contract. The web package is pinned to Node 24.22.x; run `npm install`, `npm test`, `npm run typecheck`, and `npm run build` in that supported runtime. The current execution environment uses Node 22 and has no installed web dependencies, so a production frontend build cannot be claimed here.
