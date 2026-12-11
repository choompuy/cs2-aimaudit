"""Health, version, localization and event-stream routes."""

from __future__ import annotations

import asyncio
from pathlib import Path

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


@router.get("/i18n/{lang}")
def translations(lang: str):
    if lang not in i18n.STR:
        lang = "en"
    return {"lang": lang, "strings": i18n.STR[lang]}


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
