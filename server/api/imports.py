"""Explicit Steam and local-replay import workflows."""

from __future__ import annotations

import os

from fastapi import APIRouter, HTTPException, Request

import sources
import store
from server.services.library import invalidate_library
from sources.model import DemoState, SteamConfig

router = APIRouter(prefix="/api/import")


def _config() -> SteamConfig:
    accounts = store.read_accounts()
    return SteamConfig(
        steam_id64=str(accounts.get("steam_id64") or ""),
        replays_dir=str(accounts.get("replays_dir") or ""),
    )


def _submit(request: Request, kind: str, work, *, title: str | None = None) -> dict:
    try:
        job_id = request.app.state.jobs.submit(kind, work, title=title)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Import job service is unavailable") from exc
    return {"job_id": job_id}


def _demo_title(record) -> str:
    parts = [record.map_name or "Demo"]
    if record.played_at:
        parts.append(record.played_at.strftime("%Y-%m-%d"))
    return " · ".join(parts)


@router.get("/status")
def import_status():
    from sources.accounts import active_steam_id64
    from sources.steam import HELPER_VERSION, helper_installed, helper_path
    from sources.inbox import cs2_replays_dirs

    cfg = _config()
    from sources.faceit import api_key as faceit_key

    return {
        "helper_installed": helper_installed() and os.path.isfile(helper_path()),
        "helper_version": HELPER_VERSION,
        "replays_dirs": cs2_replays_dirs(cfg.replays_dir),
        "steam_id64_configured": bool(cfg.steam_id64) or bool(active_steam_id64()),
        "faceit": {"configured": bool(faceit_key())},
    }


@router.post("/helper/install")
def install_helper(request: Request):
    from sources.http import HttpTransport
    from sources.steam import HELPER_VERSION, install_helper as install

    def work(progress, cancel):
        if cancel():
            return None
        path = install(HttpTransport())
        progress(1, 1)
        return {"version": HELPER_VERSION, "installed": True, "file": path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]}

    return _submit(request, "install_helper", work)


@router.post("/refresh")
def refresh_matches(request: Request):
    from sources.http import HttpTransport

    cfg = _config()

    def work(progress, cancel):
        if cancel():
            return None
        progress(0, 1)
        records = sources.list_matches("steam", cfg, transport=HttpTransport())
        if cancel():
            return None
        sources.write_cache("steam", records)
        invalidate_library()
        progress(1, 1)
        return {"count": len(records), "records": [record.to_dict() for record in records]}

    return _submit(request, "refresh_matches", work)


@router.post("/download/{match_id}")
def download_match(match_id: str, request: Request):
    from sources.http import HttpTransport

    record = next((item for item in sources.read_cache("steam") if item.match_id == match_id), None)
    if record is None:
        raise HTTPException(status_code=404, detail="Steam match record not found; refresh the match list first")
    from core.matchlist import _aged

    if _aged(record) != DemoState.READY or not record.demo_ref:
        raise HTTPException(status_code=409, detail="This match does not have an available demo download")
    cfg = _config()
    from sources.accounts import active_steam_id64, download_folder

    owner = str(record.extra.get("account") or cfg.steam_id64 or active_steam_id64())
    try:
        folder = download_folder(store.read_accounts(), owner)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    def work(progress, cancel):
        entry = sources.fetch_demo(record, cfg, transport=HttpTransport(), progress=progress, cancel=cancel, folder=folder)
        invalidate_library()
        return {"demo_id": entry["id"], "name": entry["name"], "size": entry["size"]}

    return _submit(request, "download_demo", work, title=_demo_title(record))


@router.post("/faceit/refresh")
def refresh_faceit_matches(request: Request):
    from sources.http import HttpTransport

    def work(progress, cancel):
        if cancel():
            return None
        progress(0, 1)
        limit = int(store.read_accounts().get("faceit_limit") or 30)
        records = sources.list_matches("faceit", _config(), limit, transport=HttpTransport())
        if cancel():
            return None
        sources.write_cache("faceit", records)
        invalidate_library()
        progress(1, 1)
        return {"count": len(records), "provider": "faceit"}

    return _submit(request, "refresh_faceit", work)


@router.post("/faceit/download/{match_id}")
def download_faceit_match(match_id: str, request: Request):
    from sources.http import HttpTransport

    record = next(
        (item for item in sources.read_cache("faceit") if item.match_id == match_id), None
    )
    if record is None:
        raise HTTPException(status_code=404, detail="FACEIT match record not found; refresh the match list first")
    from core.matchlist import _aged

    if _aged(record) != DemoState.READY:
        raise HTTPException(status_code=409, detail="This match does not have an available demo download")
    cfg = _config()

    def work(progress, cancel):
        entry = sources.fetch_demo(record, cfg, transport=HttpTransport(), progress=progress, cancel=cancel)
        invalidate_library()
        return {"demo_id": entry["id"], "name": entry["name"], "size": entry["size"]}

    return _submit(request, "download_demo", work, title=_demo_title(record))


@router.post("/local/{match_id}")
def import_local_match(match_id: str, request: Request):
    from sources.inbox import replays_records

    cfg = _config()
    record = next((item for item in replays_records(cfg.replays_dir) if item.match_id == match_id), None)
    if record is None or record.demo != DemoState.MANUAL or not record.demo_ref:
        raise HTTPException(status_code=404, detail="Local replay not found in the configured CS2 replays folder")

    def work(progress, cancel):
        if cancel():
            return None
        entry = sources.import_local(record, record.demo_ref)
        invalidate_library()
        progress(1, 1)
        return {"demo_id": entry["id"], "name": entry["name"], "size": entry["size"]}

    return _submit(request, "import_local_demo", work)
