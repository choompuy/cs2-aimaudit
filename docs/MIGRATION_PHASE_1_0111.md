# Migration phase 1 — Windows desktop packaging (0111)

The React client can now be served by FastAPI from a built Vite bundle, and a Windows desktop launcher embeds it in WebView2.

- FastAPI serves `web/dist/index.html`, `/assets/*` and SPA deep links when a production build exists. API routes remain under `/api`.
- `desktop/launcher.py` binds the service to a random loopback port, creates a fresh per-process API token, starts Uvicorn in a worker thread and opens the embedded Edge WebView2 window. Closing the window shuts down the service and job workers.
- `desktop/CS2-AimAudit.spec` defines a PyInstaller one-file executable and includes the Vite bundle, translation dictionaries, theme tokens, parser and runtime dependencies.
- `tools/build_desktop.ps1` performs the pinned Node/Python checks, frontend checks/build and Windows packaging.
- `.github/workflows/desktop-build.yml` provides a manual Windows x64 build artifact workflow.
- The session bootstrap accepts a local Origin even when WebView2 omits Fetch Metadata; a present cross-site Fetch Metadata value or non-loopback Origin is still rejected.

## Runtime and validation limits

The executable does not require Python or Node.js on the target PC. It does require the Microsoft Edge WebView2 Evergreen Runtime; that runtime is not bundled into the one-file executable. The executable itself cannot be built or smoke-tested in this Linux environment. The Windows workflow is the authoritative packaging validation and must pass before publishing a release.
