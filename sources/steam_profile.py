"""Public Steam profile avatars for the match scoreboard."""

from functools import lru_cache
import json
import threading
import time
from urllib.parse import urlsplit

from sources.http import HttpTransport, USER_AGENT, TIMEOUT_JSON, _check_offline

_profile_lock = threading.Lock()
_last_request = 0.0


def _public_profile(transport, url, headers):
    """Space profile requests so a scoreboard does not trigger Steam rate limits."""
    global _last_request
    with _profile_lock:
        for attempt in range(3):
            time.sleep(max(0.0, 1.1 - (time.monotonic() - _last_request)))
            status, _, body = transport._once(url, headers=headers, timeout=TIMEOUT_JSON)
            _last_request = time.monotonic()
            if status != 429:
                return status, body
            if attempt < 2:
                time.sleep(2 ** (attempt + 1))
    return status, body


@lru_cache(maxsize=512)
def avatar_image(steam_id: str) -> bytes:
    """Fetch a public avatar. Failed lookups are not cached."""
    _check_offline()
    if not steam_id.isdigit() or len(steam_id) != 17:
        raise ValueError("Invalid Steam ID")
    transport = HttpTransport()
    headers = {"User-Agent": USER_AGENT}
    account_id = int(steam_id) - 76561197960265728
    if not 0 < account_id <= 0xFFFFFFFF:
        raise ValueError("Invalid Steam ID")
    status, body = _public_profile(
        transport,
        f"https://steamcommunity.com/miniprofile/{account_id}/json",
        headers,
    )
    if status != 200:
        raise ValueError("Steam profile unavailable")
    try:
        url = json.loads(body).get("avatar_url") or ""
    except (ValueError, AttributeError) as exc:
        raise ValueError("Steam profile unavailable") from exc
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname not in {
        "avatars.steamstatic.com", "avatars.cloudflare.steamstatic.com",
        "avatars.akamai.steamstatic.com",
        "avatars.fastly.steamstatic.com",
        "cdn.akamai.steamstatic.com", "steamcdn-a.akamaihd.net",
    }:
        raise ValueError("Steam avatar unavailable")
    status, _, image = transport._once(url, headers=headers, timeout=TIMEOUT_JSON)
    if status != 200 or not image:
        raise ValueError("Steam avatar unavailable")
    return image
