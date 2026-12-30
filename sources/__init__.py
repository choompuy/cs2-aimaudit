"""Match import: the only calls the pages make into the package. The network runs on
explicit actions only; a leaf package (no web framework)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime

import store

from sources import http, model
from sources.model import (
    DEMO_KEEP_DAYS,
    AuthError,
    DemoState,
    DownloadCancelled,
    HelperError,
    MatchRecord,
    NetworkError,
    NotFoundError,
    OfflineError,
    ProviderError,
    RateLimitError,
    SteamConfig,
)

__all__ = [
    "DEMO_KEEP_DAYS",
    "AuthError",
    "DemoState",
    "DownloadCancelled",
    "HelperError",
    "MatchRecord",
    "NetworkError",
    "NotFoundError",
    "OfflineError",
    "ProviderError",
    "RateLimitError",
    "SteamConfig",
    "http",
    "model",
    "import_local",
    "list_matches",
    "fetch_demo",
    "read_cache",
    "write_cache",
    "cache_time",
    "sorted_records",
]


def _live_transport() -> http.HttpTransport:
    return http.HttpTransport()


# ------------------------------------------------------------ local cache
def sorted_records(records: list[MatchRecord]) -> list[MatchRecord]:
    """By date, newest first; undated records keep to the end."""
    return sorted(
        records,
        key=lambda r: r.played_at or datetime.min.replace(tzinfo=UTC),
        reverse=True,
    )


def read_cache(provider: str) -> list[MatchRecord]:
    """A provider's cached match list (empty when nothing was loaded yet)."""
    data = (store.read_matches_cache().get("providers") or {}).get(provider) or {}
    # caches written before per-record tagging still carry the account once at
    # the provider level — stamp the records that lack it
    account = str(data.get("account") or "")
    out: list[MatchRecord] = []
    for d in data.get("records") or []:
        try:
            rec = MatchRecord.from_dict(d)
        except (TypeError, ValueError):
            continue
        if account and not (rec.extra or {}).get("account"):
            rec = replace(rec, extra={**rec.extra, "account": account})
        out.append(rec)
    return out


def write_cache(provider: str, records: list[MatchRecord]) -> None:
    """Store a provider's list in the cache (newest first)."""
    cache = store.read_matches_cache()
    cache.setdefault("version", 1)
    cache.setdefault("providers", {})
    account = next(
        (str((r.extra or {}).get("account")) for r in records if (r.extra or {}).get("account")),
        "",
    )
    entry = {
        "updated_at": datetime.now(UTC).isoformat(),
        "records": [r.to_dict() for r in sorted_records(records)],
    }
    if account:
        entry["account"] = account
    cache["providers"][provider] = entry
    store.write_matches_cache(cache)


def cache_time(provider: str) -> str | None:
    """When a provider's cache was last written (ISO string), None if never."""
    iso = ((store.read_matches_cache().get("providers") or {}).get(provider) or {}).get(
        "updated_at"
    )
    return iso or None


def list_matches(
    provider: str, cfg, n: int | None = None, *, transport=None
) -> list[MatchRecord]:
    """The most recent matches of one provider (network!): all it gives (Steam's game
    coordinator: the last 8), or the `n` newest."""
    if transport is None:
        transport = _live_transport()
    if provider == "steam":
        from sources.steam import SteamProvider

        return SteamProvider(cfg, transport=transport).list_matches(n)
    if provider == "faceit":
        from sources.faceit import FaceitProvider

        return FaceitProvider(cfg, transport=transport).list_matches(n)
    raise ProviderError(f"unknown provider {provider!r}", key="src_err_generic")


def _bind(entry: dict, rec: MatchRecord) -> dict:
    store_match = {
        "provider": rec.provider,
        "match_id": rec.match_id,
        "map": rec.map_name,
        "played_at": rec.played_at.isoformat() if rec.played_at else None,
        "score": list(rec.score) if rec.score else None,
        "result": rec.result,
        "page_url": rec.page_url,
        "account": (rec.extra or {}).get("account"),
    }
    store.update_meta(entry["id"], match=store_match)
    return store.get_demo(entry["id"]) or entry


def fetch_demo(
    rec: MatchRecord,
    cfg,
    *,
    transport=None,
    progress=None,
    cancel=None,
    folder: str | None = None,
) -> dict:
    """Download the demo of `rec` into the library; returns its entry."""
    if transport is None:
        transport = _live_transport()
    if rec.provider == "steam":
        from sources.steam import SteamProvider

        entry = SteamProvider(cfg, transport=transport).fetch_demo(
            rec, progress=progress, cancel=cancel, folder=folder
        )
        return _bind(entry, rec)
    if rec.provider == "faceit":
        from sources.faceit import FaceitProvider

        entry = FaceitProvider(cfg, transport=transport).fetch_demo(
            rec, progress=progress, cancel=cancel
        )
        return _bind(entry, rec)
    raise ProviderError(f"unknown provider {rec.provider!r}")


def import_local(rec: MatchRecord, path: str) -> dict:
    """Add a demo that already sits on disk (the replays folder) to the library."""
    entry = store.add_demo(path)
    return _bind(entry, rec)
