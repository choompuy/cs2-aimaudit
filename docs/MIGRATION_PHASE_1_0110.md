# Migration phase 1 — Steam and replay import jobs (0110)

The local match-import workflows are now exposed through explicit FastAPI actions and a bounded in-process job manager.

- Helper status reports the pinned helper version, SteamID64 configuration and detected CS2 replay folders.
- Steam match-list refresh runs as a background job and writes the existing `matches.json` cache through `sources`.
- Share-code import validates the code before queueing a provider lookup; successful records are merged into the existing Steam cache.
- Ready demos can be downloaded through `sources.fetch_demo`; transfer progress and cancellation are exposed through `/api/jobs/{job_id}`.
- Demos found in the configured CS2 replays folder can be imported through `sources.import_local`.
- The pinned Steam helper can be installed on explicit request using the existing version and SHA-256 verification.
- Jobs support queued/running/succeeded/failed/cancelled states, progress polling and cancellation. They are process-local and are not persisted across application restarts.
- Matches exposes refresh, share-code, download, local-import and upload actions; Settings exposes helper installation.

No credentials are requested or stored by the new UI. The helper continues to communicate with the running Steam client as before. Network work starts only after an explicit user action. This phase does not add automatic polling or background network requests.
