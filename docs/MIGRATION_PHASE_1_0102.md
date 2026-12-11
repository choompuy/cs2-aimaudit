# Phase 1 · 0102 — server-side caches and demo loading

- Added a lock-protected TTL/LRU cache for short-lived API read models. The library
  cache is keyed by a signature of the existing provider cache and library entries;
  it expires after two seconds and retains at most four signatures.
- Added `DemoLRU`, retaining at most three parsed `Demo` objects. It accepts only a
  library demo ID, resolves the path through `store`, and delegates parsing/cache
  compatibility to `core.loader.load_demo_cached` (the existing `PARSE_VERSION` and
  disk-cache format are untouched).
- Concurrent requests for the same demo share one Future. Parsing runs in a bounded
  two-worker executor rather than on the request/event loop.
- `create_app()` owns the service and closes its executor through FastAPI lifespan.
- The library endpoint now uses the cached service read model; its signature and ETag
  remain derived from current local library/provider inputs.

The existing `aggqueue.StatsQueue` remains the intended queue for cross-match summary
recomputation. Its analysis callback currently lives in `views/dashboard.py` and imports
Streamlit, so it is not wired into the backend until that callback is extracted into a
framework-free service in 0103. This avoids importing a Streamlit view into FastAPI.
