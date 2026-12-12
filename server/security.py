"""Local-only request guards (loopback Host validation and per-process token)."""

from __future__ import annotations

import hmac
import secrets
from urllib.parse import urlsplit

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


PUBLIC_PATHS = {"/api/health", "/api/version", "/api/session", "/api/openapi.json", "/api/docs"}


def new_token() -> str:
    return secrets.token_urlsafe(32)


def _valid_host(value: str | None) -> bool:
    if not value:
        return False
    try:
        host = urlsplit("//" + value).hostname
    except ValueError:
        return False
    return host in {"127.0.0.1", "localhost", "[::1]", "::1"}


class LocalSecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        host = request.headers.get("host")
        if not _valid_host(host):
            return JSONResponse({"code": "invalid_host", "message": "Host is not allowed"}, 400)

        if request.url.path.startswith("/api/") and request.url.path not in PUBLIC_PATHS:
            expected = request.app.state.api_token
            supplied = request.headers.get("x-aimaudit-token") or request.cookies.get("aimaudit_token", "")
            if not supplied or not hmac.compare_digest(supplied, expected):
                return JSONResponse({"code": "unauthorized", "message": "A valid local session token is required"}, 401)

        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-cache")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response
