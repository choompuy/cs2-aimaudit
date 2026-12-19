"""Pure-data Dashboard viewmodel built on the existing core aggregators.

No HTML or frontend-specific structures are built here.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

import core.aggregate as aggregate
import core.dashagg as dashagg
import core.matchstats as matchstats
import store
from server.schemas import FilterSpec
from server.services.cache import TTLCache

_bundle_cache: TTLCache[str, dict[str, Any]] = TTLCache(maxsize=24, ttl=600)
_frames_cache: TTLCache = TTLCache(maxsize=4, ttl=600)


_NOT_A_CONTAINER = object()


def _clean_container(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, pd.Series)):
        return [_clean(v) for v in (value.tolist() if isinstance(value, pd.Series) else value)]
    if isinstance(value, np.ndarray):
        return [_clean(v) for v in value.tolist()]
    if isinstance(value, pd.DataFrame):
        return [_clean(row) for row in value.to_dict(orient="records")]
    return _NOT_A_CONTAINER


def _clean(value: Any) -> Any:
    """Convert pandas/numpy values into strict JSON values (NaN/Inf -> null)."""
    if value is None or value is pd.NA:
        return None
    clean = _clean_container(value)
    if clean is not _NOT_A_CONTAINER:
        return clean
    if isinstance(value, pd.Timestamp):
        return value.isoformat() if not pd.isna(value) else None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not np.isfinite(value):
        return None
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (str, int, float, bool)):
        return value
    if pd.isna(value):
        return None
    return str(value)


def _library_fingerprint(entries: list[dict]) -> tuple:
    return tuple(
        (
            entry["id"], entry.get("status"),
            matchstats.cache_mtime(store.demo_path(entry)), entry.get("mtime_ns"),
        )
        for entry in entries
    )


def _period(spec: FilterSpec) -> tuple[int | None, date | None, date | None]:
    today = date.today()
    if spec.period == "last_n":
        return spec.last_n, None, None
    if spec.period == "dates":
        return None, spec.date_from, spec.date_to
    if spec.period in {"7d", "30d", "90d"}:
        days = int(spec.period[:-1])
        return None, today - timedelta(days=days - 1), today
    return None, None, None


def _apply_exact_distance(view, spec: FilterSpec):
    if spec.distance_min is None and spec.distance_max is None:
        return view
    duels = view.duels
    previous = view.duels_prev
    lo = spec.distance_min if spec.distance_min is not None else 0.0
    hi = spec.distance_max if spec.distance_max is not None else float("inf")

    def cut(frame):
        if not len(frame) or "d" not in frame.columns:
            return frame.copy()
        distance = pd.to_numeric(frame["d"], errors="coerce")
        return frame[distance.between(lo, hi, inclusive="both")].reset_index(drop=True)

    # View is a dataclass in core.aggregate. Replace only the duel frames; match
    # aggregates and their semantics remain untouched by duel-only filters.
    from dataclasses import replace

    return replace(view, duels=cut(duels), duels_prev=cut(previous))


def _filter_options(frames) -> dict[str, list[str]]:
    """Unfiltered option lists so a selected filter never hides its alternatives."""
    maps = sorted(set(frames.matches["map"].dropna().astype(str))) if len(frames.matches) and "map" in frames.matches else []
    weapons = set(frames.weapons["w"].dropna().astype(str)) if len(frames.weapons) and "w" in frames.weapons else set()
    if len(frames.duels) and "w" in frames.duels:
        weapons.update(frames.duels["w"].dropna().astype(str))
    from ui import icons as weapon_icons

    icon_options = {}
    for weapon in weapons:
        key = weapon_icons.weapon_key(weapon)
        icon = weapon_icons.icon(key) if key else None
        if icon:
            icon_options[weapon] = [icon["uri"], icon["w"], icon["h"]]
    from core.model import WEAPON_CLASSES
    return {"maps": maps, "weapons": sorted(weapons), "weapon_icons": icon_options,
            "classes": sorted(WEAPON_CLASSES)}


def build_dashboard_bundle(
    spec: FilterSpec,
    *,
    entries: list[dict] | None = None,
    player: str | None = None,
    stats_of=None,
    benchmarks: dict | None = None,
) -> dict[str, Any]:
    """Build all Dashboard tab data once; injectable dependencies keep it testable."""
    entries = store.list_demos() if entries is None else entries
    if player is None:
        accounts = store.read_accounts()
        from sources.accounts import active_steam_id64

        player = str(spec.player or accounts.get("steam_id64") or "").strip() or active_steam_id64()
    if not player:
        return {
            "player": None, "counts": {"matches": 0, "rounds": 0, "duels": 0},
            "pending": [], "missing": [], "tabs": {}, "filters": spec.model_dump(mode="json"),
            "filter_options": {"maps": [], "weapons": [], "classes": []},
            "unsupported_filters": ["exclude_multi_target"],
        }

    stats_of = matchstats.cached_stats if stats_of is None else stats_of
    benchmarks = store.read_benchmarks() if benchmarks is None else benchmarks
    fingerprint = _library_fingerprint(entries)
    cache_material = {
        "player": player, "library": fingerprint,
        "filters": spec.model_dump(mode="json"),
        "stats_version": aggregate.STATS_VERSION,
        # the whole bands: an edit does not change the file version
        "benchmarks": benchmarks,
        "today": date.today(),  # "7d" / "30d" move with the calendar
    }
    cache_key = hashlib.sha256(
        json.dumps(cache_material, sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()

    def build():
        # reading every match's summary is the slow part, and a filter change
        # leaves it as it was: apply_view only selects from these frames
        frames = _frames_cache.get_or_create(
            (stats_of, player, fingerprint),
            lambda: aggregate.build_frames(entries, player, stats_of),
        )
        filter_options = _filter_options(frames)
        last_n, date_from, date_to = _period(spec)
        view = aggregate.apply_view(
            frames,
            side=spec.side,
            maps=spec.maps,
            last_n=last_n,
            date_from=date_from,
            date_to=date_to,
            weapons=spec.weapons,
            classes=spec.classes,
            dtype=spec.duel_type,
            nolow=False,
        )
        view = _apply_exact_distance(view, spec)
        summary = aggregate.summarize(view)
        more = {
            "clutches": aggregate.clutches(view),
            "multikills": aggregate.multikills(view),
            "form": aggregate.form(view),
            "records": aggregate.records(view),
        }
        tab_data = dashagg.build_tab_data(view, summary, benchmarks)
        trends = {
            metric: aggregate.trend(view, metric, 5)
            for metric in aggregate.METRICS
        }
        maps = aggregate.by_map(view)
        weapons = aggregate.by_weapon(view)
        bands = aggregate.by_band(view)
        duel_types = aggregate.by_duel_type(view)

        match_rows = view.matches.copy()
        if len(match_rows):
            match_rows["rating"] = aggregate.rating_rows(match_rows)
        if len(match_rows) and "played_at" in match_rows:
            match_rows["played_at"] = pd.to_datetime(match_rows["played_at"], errors="coerce")
        return _clean({
            "player": player,
            "stats_version": aggregate.STATS_VERSION,
            "library_signature": hashlib.sha256(repr(fingerprint).encode()).hexdigest()[:16],
            "filters": spec.model_dump(mode="json"),
            "filter_options": filter_options,
            "counts": {
                "matches": len(view.matches),
                "rounds": int(pd.to_numeric(view.matches.get("rounds", pd.Series(dtype=float)), errors="coerce").sum()),
                "duels": len(view.duels),
                "pending": len(frames.pending),
                "missing": len(frames.missing),
            },
            "summary": summary,
            "more": more,
            "data": tab_data,
            "trends": trends,
            "by_map": maps,
            "by_weapon": weapons,
            "by_band": bands,
            "by_duel_type": duel_types,
            "matches": match_rows,
            "pending": frames.pending,
            "missing": frames.missing,
            "players": frames.players,
            "benchmarks": benchmarks,
            "unsupported_filters": ["exclude_multi_target"],
        })

    return _bundle_cache.get_or_create(cache_key, build)


def invalidate_dashboard_cache() -> None:
    _bundle_cache.clear()
    _frames_cache.clear()


# Each tab is a projection of the one bundle: (tab -> the bundle keys it carries).
TAB_KEYS = {
    "overview": ("summary", "data", "by_map"),
    "aim": ("summary", "data", "trends", "by_weapon"),
    "duels": ("summary", "data", "by_band", "by_duel_type"),
    "movement": ("summary", "data", "trends"),
    "utility": ("summary", "data"),
    "impact": ("summary", "data"),
    "maps": ("summary", "by_map"),
    "progress": ("summary", "trends", "matches", "more"),
}


def dashboard_tab(bundle: dict, tab: str) -> dict:
    return {key: bundle.get(key) for key in TAB_KEYS[tab]}
