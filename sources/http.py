"""The HTTP client every source shares (urllib only).

- AIMAUDIT_OFFLINE=1 fails every call with OfflineError;
- https only, except Valve demo servers (http://replay<N>.valve.net/...);
- credentials travel in headers, never URLs;
- JSON calls retry on 429 (Retry-After) and 5xx, at most 3 attempts;
- downloads stream to <dest>.part, renamed only when complete."""

from __future__ import annotations

import http.client
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from sources.model import (
    AuthError,
    DownloadCancelled,
    NetworkError,
    NotFoundError,
    OfflineError,
    ProviderError,
    RateLimitError,
)
import contextlib

USER_AGENT = "cs2-aimaudit"
CHUNK = 1 << 20  # 1 MiB
MAX_ATTEMPTS = 3
MAX_DEMO_BYTES = 4_000_000_000
TIMEOUT_JSON = 15.0
TIMEOUT_DEMO = 60.0
# Valve demo links, e.g. http://replay129.valve.net/730/0036388955_1102521424.dem.bz2
_VALVE_REPLAY = re.compile(
    r"^https?://replay\d+\.valve\.net/730/\d+_\d+\.dem\.bz2$"
)


def offline() -> bool:
    return bool(os.environ.get("AIMAUDIT_OFFLINE"))


def _check_offline() -> None:
    if offline():
        raise OfflineError("AIMAUDIT_OFFLINE is set")


def _scheme_ok(url: str, *, demo: bool) -> bool:
    p = urllib.parse.urlsplit(url)
    if p.scheme == "https":
        return True
    if p.scheme == "http" and demo and _VALVE_REPLAY.match(url):
        return True
    raise NetworkError(f"refusing non-https url: {p.scheme}")


class HttpTransport:
    """Injectable transport; tests pass a fake with the same two methods."""

    def __init__(self, sleeper=time.sleep):
        self._sleep = sleeper

    # ------------------------------------------------------------- plumbing
    def _open(self, url: str, *, headers: dict, timeout: float):
        req = urllib.request.Request(url, headers=headers, method="GET")
        return urllib.request.urlopen(req, timeout=timeout)  # noqa: S310 - schemes checked above

    def _once(self, url: str, *, headers: dict, timeout: float):
        try:
            with self._open(url, headers=headers, timeout=timeout) as resp:
                return resp.status, resp.headers or {}, resp.read()
        except urllib.error.HTTPError as e:
            try:
                body = e.read(4096)
            except (OSError, ValueError, http.client.HTTPException):
                # a half-written error body is fine: the status is what matters
                body = b""
            return e.code, e.headers or {}, body
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise NetworkError(f"{type(e).__name__}: {e}") from e

    def _json_error(self, status: int, body: bytes, url: str) -> ProviderError:
        detail = ""
        try:
            j = json.loads(body.decode("utf-8", "replace"))
            if isinstance(j, dict):
                detail = str(j.get("message") or j.get("error") or "")[:200]
        except ValueError:
            pass
        if status in (401, 403):
            return AuthError(detail or f"HTTP {status}")
        if status == 404:
            return NotFoundError(detail or "HTTP 404", name=urllib.parse.urlsplit(url).netloc)
        if status == 429:
            return RateLimitError(retry_after=0.0)
        return NetworkError(detail or f"HTTP {status}")

    def _request_json(self, url: str, *, headers: dict):
        _check_offline()
        _scheme_ok(url, demo=False)
        hdrs = {"User-Agent": USER_AGENT, **(headers or {})}
        delay = 1.0
        for attempt in range(MAX_ATTEMPTS):
            status, resp_headers, raw = self._once(url, headers=hdrs, timeout=TIMEOUT_JSON)
            if status == 429:
                if attempt == MAX_ATTEMPTS - 1:
                    raise RateLimitError(retry_after=_retry_after(resp_headers))
                self._sleep(_retry_after(resp_headers) or delay)
                delay *= 2
                continue
            if 500 <= status < 600:
                if attempt == MAX_ATTEMPTS - 1:
                    raise self._json_error(status, raw, url)
                self._sleep(delay)
                delay *= 2
                continue
            if status >= 400:
                raise self._json_error(status, raw, url)
            try:
                return json.loads(raw.decode("utf-8")) if raw else {}
            except ValueError as e:
                raise NetworkError(f"bad JSON from {urllib.parse.urlsplit(url).netloc}") from e
        raise NetworkError("unreachable")

    # ----------------------------------------------------------------- API
    def get_json(self, url: str, headers: dict | None = None) -> dict:
        return self._request_json(url, headers=headers or {})

    def post_json(self, url: str, payload: dict, headers: dict | None = None) -> dict:
        """POST a JSON body (same retry policy as get_json)."""
        _check_offline()
        _scheme_ok(url, demo=False)
        hdrs = {
            "User-Agent": USER_AGENT,
            "Content-Type": "application/json",
            "Accept": "application/json",
            **(headers or {}),
        }
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_JSON) as resp:  # noqa: S310
                raw = resp.read()
        except urllib.error.HTTPError as e:
            try:
                raw = e.read(4096)
            except (OSError, ValueError, http.client.HTTPException):
                raw = b""
            raise self._json_error(e.code, raw, url) from e
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            raise NetworkError(f"{type(e).__name__}: {e}") from e
        try:
            return json.loads(raw.decode("utf-8")) if raw else {}
        except ValueError as e:
            raise NetworkError(f"bad JSON from {urllib.parse.urlsplit(url).netloc}") from e

    @staticmethod
    def _stream(resp, part: str, *, max_bytes: int, progress, cancel) -> int:
        """Copy the response body into `part`; returns the bytes written."""
        total_raw = resp.headers.get("Content-Length")
        total = int(total_raw) if total_raw and total_raw.isdigit() else None
        if total is not None and total > max_bytes:
            raise NetworkError(f"file too large: {total} bytes")
        done = 0
        with open(part, "wb") as out:
            while True:
                if cancel is not None and cancel():
                    raise DownloadCancelled("cancelled between chunks")
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                done += len(chunk)
                if done > max_bytes:
                    raise NetworkError(f"file larger than {max_bytes} bytes")
                out.write(chunk)
                if progress is not None:
                    progress(done, total)
        return done

    def download(
        self,
        url: str,
        dest: str,
        *,
        headers: dict | None = None,
        progress=None,
        cancel=None,
        max_bytes: int = MAX_DEMO_BYTES,
    ) -> int:
        """Stream `url` into `dest`; returns the bytes written. `progress(done, total)`
        fires per chunk, `cancel()` is polled between chunks (DownloadCancelled)."""
        _check_offline()
        _scheme_ok(url, demo=True)
        hdrs = {"User-Agent": USER_AGENT, **(headers or {})}
        part = dest + ".part"
        try:
            with self._open(url, headers=hdrs, timeout=TIMEOUT_DEMO) as resp:
                done = self._stream(resp, part, max_bytes=max_bytes, progress=progress, cancel=cancel)
            if done == 0:
                raise NetworkError("the server sent an empty file")
            os.replace(part, dest)
            return done
        except DownloadCancelled:
            _unlink(part)
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            _unlink(part)
            raise NetworkError(f"{type(e).__name__}: {e}") from e
        except BaseException:
            _unlink(part)
            raise


def _unlink(path: str) -> None:
    with contextlib.suppress(OSError):
        os.remove(path)


def _retry_after(headers: dict) -> float:
    v = headers.get("Retry-After") or headers.get("retry-after")
    try:
        n = float(v)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(n, 300.0))
