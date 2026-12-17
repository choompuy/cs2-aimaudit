"""Explicit Steam and local-replay import workflows."""

from __future__ import annotations

import os

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import sources
import store
from server.services.library import invalidate_library
from sources.model import DemoState, ShareCodeError, SteamConfig

router = APIRouter(prefix="/api/import")


class ShareCodeRequest(BaseModel):
    code: str = Field(min_length=5, max_length=64)


def _config() -> SteamConfig:
    accounts = store.read_accounts()
    return SteamConfig(
        steam_id64=str(accounts.get("steam_id64") or ""),
        replays_dir=str(accounts.get("replays_dir") or ""),
    )


def _submit(request: Request, kind: str, work) -> dict:
    try:
        job_id = request.app.state.jobs.submit(kind, work)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Import job service is unavailable") from exc
    return {"job_id": job_id}


@router.get("/status")
def import_status():
    from sources.steam import HELPER_VERSION, helper_installed, helper_path
    from sources.inbox import cs2_replays_dirs

    cfg = _config()
    return {
        "helper_installed": helper_installed() and os.path.isfile(helper_path()),
        "helper_version": HELPER_VERSION,
        "replays_dirs": cs2_replays_dirs(cfg.replays_dir),
        "steam_id64_configured": bool(cfg.steam_id64),
        "share_code_import_available": helper_installed() and os.path.isfile(helper_path()),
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


@router.post("/share-code")
def import_share_code(payload: ShareCodeRequest, request: Request):
    from sources.http import HttpTransport
    from sources.steam import SteamProvider, decode_share_code

    try:
        decode_share_code(payload.code)
    except ShareCodeError as exc:
        raise HTTPException(status_code=422, detail="Invalid Steam share code") from exc
    cfg = _config()

    def work(progress, cancel):
        if cancel():
            return None
        record = SteamProvider(cfg, transport=HttpTransport()).match_by_share_code(payload.code)
        records = sources.read_cache("steam")
        records = [item for item in records if item.match_id != record.match_id]
        records.append(record)
        sources.write_cache("steam", records)
        invalidate_library()
        progress(1, 1)
        return {"match_id": record.match_id, "map": record.map_name, "played_at": record.played_at.isoformat() if record.played_at else None}

    return _submit(request, "share_code", work)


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

    return _submit(request, "download_demo", work)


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
