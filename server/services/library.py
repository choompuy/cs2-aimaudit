"""Cached read model for the local match library."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime

import core
import core.matchstats as matchstats
import sources
import store
from server.schemas import LibraryMatch
from server.services.cache import TTLCache
from server.services import library_ranks
from sources.inbox import replays_records

_library_cache: TTLCache[str, tuple[list[LibraryMatch], str]] = TTLCache(maxsize=4, ttl=2.0)


# bump when LibraryMatch gains or changes a field
_SCHEMA = 9


def _iso(value) -> str | None:
    return value.isoformat() if isinstance(value, datetime) else None


def _bind_faceit_entries(records: list, entries: list[dict]) -> None:
    """A FACEIT demo added by hand (or before the importer existed) still carries the
    match UUID in its filename: bind it to the provider record so the rows merge into
    one "downloaded" entry instead of a duplicate "ready" row."""
    faceit = {r.match_id: r for r in records if r.provider == "faceit"}
    if not faceit:
        return
    from sources.faceit import FaceitProvider

    helper = FaceitProvider()
    for entry in entries:
        meta = entry.get("match") or {}
        if meta.get("provider") or meta.get("match_id"):
            continue
        match_id = helper._match_id_of(entry)
        rec = faceit.get(match_id or "")
        if rec is None:
            continue
        store.update_meta(
            entry["id"],
            match={
                "provider": "faceit",
                "match_id": rec.match_id,
                "map": rec.map_name,
                "played_at": _iso(rec.played_at),
                "score": list(rec.score) if rec.score else None,
                "result": rec.result,
                "page_url": rec.page_url,
                "account": (rec.extra or {}).get("account"),
            },
        )
        entry["match"] = {
            "provider": "faceit",
            "match_id": rec.match_id,
            "map": rec.map_name,
            "played_at": _iso(rec.played_at),
            "score": list(rec.score) if rec.score else None,
            "result": rec.result,
            "page_url": rec.page_url,
            "account": (rec.extra or {}).get("account"),
        }


def _inputs() -> tuple[list, list[dict], str]:
    records = sources.read_cache("steam") + sources.read_cache("faceit")
    # a downloaded demo in the replays folder is the same match: one row, not two
    known = {record.match_id for record in records}
    records += [record for record in replays_records(store.read_accounts().get("replays_dir", "")) if record.match_id not in known]
    entries = store.list_demos()
    _bind_faceit_entries(records, entries)
    benchmarks = store.read_benchmarks()
    payload = {
        # the response shape and every cached summary change the rows too: a stale
        # ETag would let the browser keep an old body after an analysis or an update
        "schema": _SCHEMA,
        "records": [record.to_dict() for record in records],
        "entries": entries,
        "stats": [matchstats.cache_mtime(store.demo_path(entry)) for entry in entries],
        "ranks": [library_ranks.fingerprint(entry) for entry in entries],
        "account": store.read_accounts().get("steam_id64"),
        "benchmarks": benchmarks,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return records, entries, hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _line(stats: dict | None) -> dict | None:
    """The player's numbers for the Matches row, from the cached summary."""
    if not stats:
        return None
    rounds = stats.get("rounds") or 0
    kast = stats.get("kast_rounds")
    rating = None
    multi = stats.get("mk")
    has_rating_facts = (
        rounds
        and stats.get("kills") is not None
        and stats.get("died_rounds") is not None
        and isinstance(multi, (list, tuple))
        and len(multi) >= 6
    )
    if has_rating_facts:
        try:
            from core.roundstats import rating1

            rating = rating1(
                float(stats["kills"]),
                float(stats["died_rounds"]),
                int(rounds),
                [float(value or 0) for value in multi[1:6]],
            )
        except (TypeError, ValueError, ZeroDivisionError):
            rating = None
    return {
        "kills": stats.get("kills"), "deaths": stats.get("deaths"), "assists": stats.get("assists"),
        "kd": stats.get("kd"), "adr": stats.get("adr"), "hs_pct": stats.get("hs_pct"),
        "kast": round(kast / rounds * 100, 1) if rounds and kast is not None else None,
        "rating": rating,
    }


def library_snapshot() -> tuple[list[LibraryMatch], str]:
    records, entries, signature = _inputs()

    def build() -> tuple[list[LibraryMatch], str]:
        rows = core.build_rows(records, entries, matchstats.cached_stats)
        from sources.accounts import active_steam_id64

        account = str(store.read_accounts().get("steam_id64") or active_steam_id64() or "")
        # FACEIT history belongs to one Steam account; caches from before
        # per-record tagging still resolve through the persisted binding
        faceit_account = str(store.read_accounts().get("faceit_steam_id64") or "")

        def rank_for(row):
            if row.entry is None:
                return None
            sid = row.entry.get("me_sid") or (row.stats or {}).get("me_sid") or account
            return (library_ranks.read_ranks(row.entry) or {}).get(str(sid))

        def faceit_for(row):
            sid = (
                (row.entry or {}).get("me_sid")
                or (row.stats or {}).get("me_sid")
                or account
            )
            data = library_ranks.read_faceit(row.entry) if row.entry is not None else {}
            level = (data.get("levels") or {}).get(str(sid))
            elo = (data.get("elo") or {}).get(str(sid))
            if level is None and row.rec is not None and row.provider == "faceit":
                # no demo yet: the history record still knows the level at match time
                try:
                    level = int((row.rec.extra or {}).get("level"))
                except (TypeError, ValueError):
                    level = None
            if level is None and elo is None:
                return None
            return {"level": level, "elo": elo}

        def mode_for(row, rank, cached, parsed_mode):
            if row.kind == "faceit":
                return row.mode, row.kind
            if rank and rank.get("type") in (11, 12):
                rank_type = rank["type"]
            elif parsed_mode == "Premier":
                rank_type = 11
            elif parsed_mode == "Competitive":
                rank_type = 12
            elif parsed_mode == "Wingman":
                rank_type = 7
            else:
                observed_types = {
                    item.get("type") for item in (cached or {}).values()
                    if item.get("type") in (11, 12)
                }
                rank_type = next(iter(observed_types)) if len(observed_types) == 1 else None
            if rank_type == 11:
                return "Premier", "premier"
            if rank_type == 12:
                return "Competitive", "competitive"
            if rank_type == 7:
                return "Wingman", "wingman"
            if row.provider == "steam":
                return None, "other"
            return row.mode, row.kind

        def account_for(row):
            """Which Steam account the row belongs to: the sid that actually
            played (demo stats), else the account the provider history was
            fetched for, else the account stored when the demo was bound."""
            entry = row.entry or {}
            sid = entry.get("me_sid") or (row.stats or {}).get("me_sid")
            if sid:
                return str(sid)
            if row.rec is not None:
                acc = (row.rec.extra or {}).get("account")
                if acc:
                    return str(acc)
            acc = (entry.get("match") or {}).get("account")
            if acc:
                return str(acc)
            if row.provider == "faceit" and faceit_account:
                return faceit_account
            return None

        matches = []
        for row in rows:
            cached = library_ranks.read_ranks(row.entry) if row.entry is not None else None
            rank = rank_for(row)
            parsed_mode = library_ranks.read_mode(row.entry) if row.entry is not None else None
            mode, kind = mode_for(row, rank, cached, parsed_mode)
            matches.append(LibraryMatch(
                key=row.key,
                demo_id=row.demo_id,
                provider=row.provider,
                match_id=row.match_id,
                map=row.map_name,
                mode=mode,
                kind=kind,
                played_at=_iso(row.played_at),
                score=row.score,
                result=row.result,
                demo_state=str(row.demo_state),
                missing=row.missing,
                has_stats=bool(row.stats),
                line=_line(row.stats),
                rank=rank,
                faceit=faceit_for(row),
                page_url=row.page_url,
                account=account_for(row),
            ))
        return matches, signature

    return _library_cache.get_or_create(signature, build)


def invalidate_library() -> None:
    _library_cache.clear()
