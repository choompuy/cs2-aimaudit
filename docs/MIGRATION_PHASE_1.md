# Phase 1 · 0101 — API foundation

This slice introduces the local FastAPI boundary without changing the Streamlit entry
point or any calculation/cache implementation.

- `server/app.py`: app factory, ORJSON responses and uniform HTTP/validation errors.
- `server/security.py`: loopback Host allowlist and per-process token (`X-AimAudit-Token`
  or `aimaudit_token` cookie). Health/version/OpenAPI remain reachable for startup checks.
- `server/api/system.py`: health, version, RU/EN dictionaries and SSE stream.
- `server/api/library.py`: local-only read model built from `core.matchlist.build_rows`,
  cached Steam records and locally scanned replay records. It performs no provider request.
- `server/api/filters.py` and `server/schemas.py`: validated FilterSpec and adapter to
  the existing `core.filters.Filters` without changing its semantics.
- `server/services/events.py`: thread-safe event fan-out for queue/library notifications.

Mutating library/import routes and dashboard viewmodels are intentionally not part of
0101; they follow after service/cache boundaries are established.
