# FastAPI backend

The local analysis service: `/api/*` routes over `core/`, `store/` and
`sources/`, plus the built React client (`web/dist`). Run it with
`python -m server` (`--port`, `--open`); `start.bat` and the desktop
launcher start the same app. Routers stay thin (`api/`), caches and jobs live
in `services/`, JSON read models in `viewmodels/`. See docs/ARCHITECTURE.md.
