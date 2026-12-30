"""Local settings and explicit storage-management actions."""

from __future__ import annotations

import os
import tempfile

from fastapi import APIRouter, HTTPException, Query, Request

import store
from sources import http as source_http
from store.paths import DEMO_EXTS
from server.schemas import SettingsAccounts
from server.services.library import invalidate_library
from server.viewmodels.dashboard import invalidate_dashboard_cache
from server.viewmodels.match import invalidate_match_cache

router = APIRouter(prefix="/api/settings")
MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024


@router.get("")
def get_settings():
    from sources.accounts import active_steam_id64, local_accounts

    accounts = store.read_accounts()
    return {
        "local_accounts": local_accounts(),
        "active_steam_id64": active_steam_id64(),
        "downloads": accounts.get("downloads") or {},
        "accounts": {
            "steam_id64": str(accounts.get("steam_id64") or ""),
            "replays_dir": str(accounts.get("replays_dir") or ""),
            "faceit_api_key": str(accounts.get("faceit_api_key") or ""),
            "faceit_limit": int(accounts.get("faceit_limit") or 30),
        },
        "storage": store.storage_report(),
        "offline": source_http.offline(),
        "analysis_defaults": {"thr": 40, "window_s": 3.0, "safe_dist": 500, "strict_dist": 1500},
    }


@router.put("/accounts")
def update_accounts(payload: SettingsAccounts):
    accounts = store.read_accounts()
    accounts.update({
        "steam_id64": payload.steam_id64.strip(),
        "replays_dir": payload.replays_dir.strip(),
    })
    if payload.downloads is not None:
        accounts["downloads"] = {key: target.model_dump() for key, target in payload.downloads.items()}
    if payload.faceit_api_key is not None:
        accounts["faceit_api_key"] = payload.faceit_api_key.strip()
    if payload.faceit_limit is not None:
        accounts["faceit_limit"] = payload.faceit_limit
    accounts.setdefault("version", 1)
    if not store.write_accounts(accounts):
        raise HTTPException(status_code=500, detail="Could not save accounts.json")
    return {"steam_id64": accounts["steam_id64"], "replays_dir": accounts["replays_dir"]}


@router.post("/cache/clear")
def clear_cache():
    freed = store.clear_cache()
    invalidate_dashboard_cache()
    invalidate_match_cache()
    invalidate_library()
    return {"freed_bytes": freed, "storage": store.storage_report()}


@router.post("/icons/clear")
def clear_icons():
    freed = store.clear_icons()
    from ui import icons

    icons.reset_cache()
    invalidate_match_cache()
    return {"freed_bytes": freed, "storage": store.storage_report()}


@router.post("/map-artwork/clear")
def clear_map_artwork():
    freed = store.clear_map_artwork()
    return {"freed_bytes": freed, "storage": store.storage_report()}


@router.post("/library/upload")
async def upload_demo(request: Request, filename: str = Query(min_length=1, max_length=255)):
    safe_name = os.path.basename(filename.replace("\\", "/"))
    if not safe_name.lower().endswith(DEMO_EXTS):
        raise HTTPException(status_code=415, detail="Unsupported demo file extension")
    length = request.headers.get("content-length")
    if length:
        try:
            declared_size = int(length)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid Content-Length") from exc
        if declared_size > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Demo file exceeds the 2 GiB upload limit")
    file = tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024, mode="w+b")
    size = 0
    try:
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="Demo file exceeds the 2 GiB upload limit")
            file.write(chunk)
        if size == 0:
            raise HTTPException(status_code=400, detail="Demo file is empty")
        file.seek(0)
        entry = store.add_demo(file, safe_name)
    except HTTPException:
        raise
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        file.close()
    invalidate_library()
    invalidate_dashboard_cache()
    return {"id": entry["id"], "name": entry["name"], "size": entry["size"]}
