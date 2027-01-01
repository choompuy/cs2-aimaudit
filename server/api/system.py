"""Health, version, localization and event-stream routes."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

import i18n
from server.schemas import HealthResponse, VersionResponse
from server.services.events import encode_sse

router = APIRouter(prefix="/api")
APP_VERSION = "0.1.0"


@router.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(version=APP_VERSION)


@router.get("/version", response_model=VersionResponse)
def version():
    return VersionResponse(version=APP_VERSION)


@router.get("/session")
def session(request: Request):
    """Bootstrap the in-memory API token for a local browser origin only.

    The endpoint is intentionally not CORS-enabled; browsers on remote origins cannot
    read its response. A loopback Origin or same-origin Fetch Metadata is required;
    browsers omit Origin on same-origin GET fetches, and desktop shells may omit
    Fetch Metadata, so either signal alone is accepted when it is local.
    """
    from urllib.parse import urlsplit

    origin = request.headers.get("origin")
    fetch_site = request.headers.get("sec-fetch-site", "")
    if fetch_site and fetch_site not in {"same-origin", "same-site"}:
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Local browser session required")
    if origin:
        try:
            host = urlsplit(origin).hostname
        except ValueError:
            host = None
        if host not in {"127.0.0.1", "localhost", "::1"}:
            from fastapi import HTTPException
            raise HTTPException(status_code=403, detail="Local browser session required")
    elif fetch_site != "same-origin":
        from fastapi import HTTPException
        raise HTTPException(status_code=403, detail="Local browser session required")
    return {"token": request.app.state.api_token}


@router.get("/i18n/{lang}")
def translations(lang: str):
    if lang not in i18n.STR:
        lang = "en"
    return {"lang": lang, "strings": i18n.STR[lang]}


@router.get("/icons")
def interface_icons():
    """The CS2 interface icons as data URIs ({key: [uri, w, h]}), for the web chrome."""
    from ui import icons

    return icons.ui_payload()


@router.get("/events")
async def events(request: Request):
    async def stream():
        hub = request.app.state.event_hub
        async for message in hub.subscribe():
            if await request.is_disconnected():
                break
            yield encode_sse(message)
            await asyncio.sleep(0)

    return StreamingResponse(
        stream(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
