# React client

The React client runs alongside the Streamlit application during migration.

## Local development

1. Start the FastAPI service from the repository root: `python -m server`.
2. Use Node.js `24.22.x` and npm `10` as pinned by `package.json`.
3. From `web/`, install dependencies with `npm install` and start Vite with `npm run dev`.
4. Open the Vite URL. The dev proxy forwards `/api` to `127.0.0.1:8765`.

The browser obtains its per-process API token from `/api/session`. The endpoint only accepts a loopback browser Origin with a same-origin/same-site Fetch Metadata header. The token stays in memory; it is not written to local storage or a config file.

## Current scope

The shell, navigation, localization loading, API client, Dashboard library summary and Matches library table are implemented. The remaining analysis routes are intentionally marked as in migration; the Streamlit app remains the complete supported UI until feature parity is verified.
