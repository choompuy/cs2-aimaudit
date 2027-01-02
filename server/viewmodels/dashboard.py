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
import i18n
import store
from server.schemas import FilterSpec
from server.services.cache import TTLCache
from server.viewmodels import radar as radar_view
from ui import icons as ui_icons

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


def _with_mode(entry: dict) -> dict:
    """The entry with the mode read from its demo: Steam's match list often names none,
    and without it Premier, Competitive and Wingman cannot be told apart."""
    from server.services import library_ranks

    try:
        mode = library_ranks.read_mode(entry)
    except (KeyError, OSError):  # the entry names no readable demo
        mode = None
    return {**entry, "match": {**(entry.get("match") or {}), "mode": mode}} if mode else entry


def _kinds(frames, spec: FilterSpec) -> tuple[str, ...]:
    """The picked modes; by default every 5v5 one - Wingman's short 2v2 games would skew
    the averages - unless there is nothing else."""
    if spec.kinds or not len(frames.matches) or "kind" not in frames.matches:
        return spec.kinds
    present = set(frames.matches["kind"].dropna().astype(str))
    return tuple(sorted(present - {"wingman"})) or tuple(sorted(present))


def _per_map_view(frames, spec: FilterSpec, kinds: tuple[str, ...], view):
    """What the map blocks are built from: "the last N" counted on each map by itself."""
    if spec.period != "last_n":
        return view
    trimmed = aggregate.newest_per_map(frames, spec.last_n, kinds)
    return _view_of(trimmed, spec.model_copy(update={"period": "all", "last_n": None}), kinds)


def _scope(view, spec: FilterSpec, kinds: tuple[str, ...]) -> dict:
    """In words, what the numbers on the page are counted from."""
    played = pd.to_datetime(view.matches.get("played_at", pd.Series(dtype=object)), errors="coerce").dropna()
    return {
        "kinds": list(kinds),
        "last_n": spec.last_n if spec.period == "last_n" else None,
        "from": played.min().date().isoformat() if len(played) else None,
        "to": played.max().date().isoformat() if len(played) else None,
    }


def _library_fingerprint(entries: list[dict], player: str) -> tuple:
    return tuple(
        (
            entry["id"], entry.get("status"),
            matchstats.cache_mtime(store.demo_path(entry), player), entry.get("mtime_ns"),
            (entry.get("match") or {}).get("mode"),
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
    from core.model import WEAPON_CLASSES, weapon_class
    modes = frames.matches["kind"].value_counts() if len(frames.matches) and "kind" in frames.matches else {}
    return {"maps": maps, "kinds": [{"id": str(k), "count": int(n)} for k, n in modes.items()],
            "weapons": sorted(weapons), "weapon_icons": icon_options,
            "classes": sorted(WEAPON_CLASSES),
            "weapon_classes": {w: weapon_class(w) for w in weapons}}


def _previous_spec(spec: FilterSpec, frames) -> FilterSpec | None:
    """The same filters shifted onto the window right before the current one:
    Nd -> the Nd before, dates -> the same span before, last_n -> the N matches
    before (as a date range). None for "all" or when nothing precedes it."""
    base = {
        "player": spec.player, "side": spec.side, "maps": spec.maps, "kinds": spec.kinds,
        "weapons": spec.weapons, "classes": spec.classes, "duel_type": spec.duel_type,
        "distance_min": spec.distance_min, "distance_max": spec.distance_max,
        "exclude_multi_target": spec.exclude_multi_target, "last_n": None,
    }
    if spec.period == "last_n" and spec.last_n:
        played = (
            pd.to_datetime(frames.matches.get("played_at", pd.Series(dtype=object)), errors="coerce")
            .dropna()
            .sort_values(ascending=False)
        )
        n = spec.last_n
        if len(played) <= n:
            return None
        return FilterSpec(
            period="dates",
            date_from=played.iloc[min(2 * n, len(played)) - 1].date(),
            date_to=played.iloc[n].date(),
            **base,
        )
    if spec.period in {"7d", "30d", "90d"}:
        days = int(spec.period[:-1])
        today = date.today()
        return FilterSpec(
            period="dates",
            date_from=today - timedelta(days=2 * days - 1),
            date_to=today - timedelta(days=days),
            **base,
        )
    if spec.period == "dates" and spec.date_from:
        end = spec.date_to or date.today()
        span = (end - spec.date_from).days + 1
        prev_to = spec.date_from - timedelta(days=1)
        return FilterSpec(
            period="dates",
            date_from=prev_to - timedelta(days=span - 1),
            date_to=prev_to,
            **base,
        )
    return None


def _empty_bundle(spec: FilterSpec) -> dict[str, Any]:
    """What the page gets while no player is chosen."""
    return {
        "player": None, "counts": {"matches": 0, "rounds": 0, "duels": 0},
        "counts_previous": None,
        "pending": [], "missing": [], "tabs": {}, "filters": spec.model_dump(mode="json"),
        "filter_options": {"maps": [], "weapons": [], "classes": []},
        "unsupported_filters": ["exclude_multi_target"],
    }


def _view_of(frames, spec: FilterSpec, kinds: tuple[str, ...] = ()):
    last_n, date_from, date_to = _period(spec)
    view = aggregate.apply_view(
        frames,
        side=spec.side,
        maps=spec.maps,
        kinds=kinds,
        last_n=last_n,
        date_from=date_from,
        date_to=date_to,
        weapons=spec.weapons,
        classes=spec.classes,
        dtype=spec.duel_type,
        nolow=False,
    )
    return _apply_exact_distance(view, spec)


def _counts(view, frames) -> dict[str, int]:
    rounds = view.matches.get("rounds", pd.Series(dtype=float))
    return {
        "matches": len(view.matches),
        "rounds": int(pd.to_numeric(rounds, errors="coerce").sum()),
        "duels": len(view.duels),
        "pending": len(frames.pending),
        "missing": len(frames.missing),
    }


def _match_rows(view) -> pd.DataFrame:
    rows = view.matches.copy()
    if len(rows):
        rows["rating"] = aggregate.rating_rows(rows)
    if len(rows) and "played_at" in rows:
        rows["played_at"] = pd.to_datetime(rows["played_at"], errors="coerce")
    return rows


def _view_blocks(view, benchmarks: dict, by_maps) -> dict[str, Any]:
    """Every aggregate block of the filtered view."""
    summary = aggregate.summarize(view)
    return {
        "summary": summary,
        "more": {
            "clutches": aggregate.clutches(view),
            "multikills": aggregate.multikills(view),
            "form": aggregate.form(view),
            "records": aggregate.records(view),
        },
        "data": dashagg.build_tab_data(view, summary, benchmarks, by_maps),
        "trends": {metric: aggregate.trend(view, metric, 5) for metric in aggregate.METRICS},
        "by_map": aggregate.by_map(by_maps),
        "map_matches": _match_rows(by_maps),
        "by_weapon": aggregate.by_weapon(view),
        "by_band": aggregate.by_band(view),
        "by_duel_type": aggregate.by_duel_type(view),
        "matches": _match_rows(view),
    }


def _context(spec: FilterSpec, entries, player, stats_of):
    """The shared preamble of the bundle and the per-map positions: the library
    entries, who "me" is and the stats reader the frames cache keys on."""
    entries = [_with_mode(e) for e in (store.list_demos() if entries is None else entries)]
    if player is None:
        accounts = store.read_accounts()
        from sources.accounts import active_steam_id64

        player = str(
            spec.player
            or accounts.get("active_account")
            or accounts.get("steam_id64")
            or ""
        ).strip() or active_steam_id64()
    if not player:
        return None
    # what the frames were built with; a fresh closure each call must not defeat the cache
    reader = "cached" if stats_of is None else stats_of
    if stats_of is None:
        def stats_of(entry):
            return matchstats.cached_stats(entry, player)
    fingerprint = _library_fingerprint(entries, player)
    return entries, player, reader, stats_of, fingerprint


def _frames_of(ctx) -> object:
    entries, player, reader, stats_of, fingerprint = ctx
    return _frames_cache.get_or_create(
        (reader, player, fingerprint),
        lambda: aggregate.build_frames(entries, player, stats_of),
    )


def build_dashboard_bundle(
    spec: FilterSpec,
    *,
    entries: list[dict] | None = None,
    player: str | None = None,
    stats_of=None,
    benchmarks: dict | None = None,
) -> dict[str, Any]:
    """Build all Dashboard tab data once; injectable dependencies keep it testable."""
    ctx = _context(spec, entries, player, stats_of)
    if ctx is None:
        return _empty_bundle(spec)
    entries, player, reader, stats_of, fingerprint = ctx
    benchmarks = store.read_benchmarks() if benchmarks is None else benchmarks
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
        frames = _frames_of(ctx)
        kinds = _kinds(frames, spec)
        view = _view_of(frames, spec, kinds)
        by_maps = _per_map_view(frames, spec, kinds, view)
        # the same selection on the previous window, for the scope-line comparison
        prev_spec = _previous_spec(spec, frames)
        counts_previous = None
        if prev_spec is not None:
            prev_counts = _counts(_view_of(frames, prev_spec, kinds), frames)
            counts_previous = {key: prev_counts[key] for key in ("matches", "rounds", "duels")}
        return _clean({
            "player": player,
            "stats_version": aggregate.STATS_VERSION,
            "library_signature": hashlib.sha256(repr(fingerprint).encode()).hexdigest()[:16],
            "filters": spec.model_dump(mode="json"),
            "filter_options": _filter_options(frames),
            "counts": _counts(view, frames),
            "counts_previous": counts_previous,
            "scope": _scope(view, spec, kinds),
            **_view_blocks(view, benchmarks, by_maps),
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


# ------------------------------------------------- per-map positions (the /maps/:map page)

_DUEL_WORLD = {"kx": "my_x", "ky": "my_y", "kz": "my_z", "vx": "opp_x", "vy": "opp_y", "vz": "opp_z"}


def _empty_positions(spec: FilterSpec, map_name: str) -> dict[str, Any]:
    return {
        "map": map_name, "player": None, "player_name": None,
        "scope": _scope(_EMPTY_VIEW, spec, ()),
        "counts": {"matches": 0, "rounds": 0, "duels": 0},
        "radar": {"uri": None, "size": 1000, "has_lower": False},
        "thresholds": {}, "icons": {}, "matches": [], "points": [],
        "filters": spec.model_dump(mode="json"),
    }


_EMPTY_VIEW = type("V", (), {"matches": pd.DataFrame(columns=["played_at"]), "duels": pd.DataFrame()})()


def _rosters(entries: list[dict], ids, player: str) -> dict[str, dict]:
    """demo_id -> {sid: name} of those matches' cached summaries (opponent names)."""
    wanted = set(ids)
    out = {}
    for entry in entries:
        if entry["id"] not in wanted:
            continue
        stats = matchstats.cached_stats(entry, player)
        if stats:
            out[entry["id"]] = stats.get("roster") or {}
    return out


def _position_points(view, entries: list[dict], player: str, map_name: str, lang: str) -> dict:
    """The view's duels as radar points: world -> pixel projection plus the names
    and icons the kill feed draws."""
    duels = view.duels
    if len(duels):
        points = duels.rename(columns=_DUEL_WORLD)
    else:
        points = pd.DataFrame()
    projection = radar_view.project_points(points, map_name)
    projected = projection["points"]
    rosters = _rosters(entries, view.matches.get("demo_id", []), player)
    t = i18n.make_t(lang if lang in i18n.STR else "en")
    icon_keys: set[str] = set()
    out = []
    for rec in projected.to_dict("records"):
        raw_weapon = rec.get("w")
        weapon = str(raw_weapon or "")
        # the canonical key: the i18n label and the icon lookup both speak it;
        # payload() drops the keys whose icon file is not installed
        key = ui_icons.weapon_id(weapon) if weapon else ""
        if key:
            icon_keys.add(key)
        weapon_key = key
        out.append({
            "demo_id": rec.get("demo_id"),
            "round": rec.get("r"), "tick": rec.get("t"),
            "opponent": rec.get("o"),
            "opponent_name": (rosters.get(str(rec.get("demo_id")), {}).get(str(rec.get("o")))
                              or (rec.get("o") if rec.get("o") is not None else "")),
            "result": rec.get("res"), "side": rec.get("s"), "my_side": rec.get("s"),
            "place": rec.get("pl") or None, "opp_place": rec.get("opl") or None,
            # the radar components speak the match tab's names
            "zone": rec.get("pl") or None, "opp_zone": rec.get("opl") or None,
            "my_px": rec.get("my_px"), "my_py": rec.get("my_py"), "my_lower": rec.get("my_lower"),
            "opp_px": rec.get("opp_px"), "opp_py": rec.get("opp_py"), "opp_lower": rec.get("opp_lower"),
            "weapon": ui_icons.weapon_label(weapon, t) if weapon else "",
            "weapon_key": weapon_key,
            "headshot": rec.get("hs"),
            "distance": rec.get("d"),
            "first": rec.get("first"), "opening": rec.get("op"),
            "trade": rec.get("tr"), "traded": rec.get("td"), "after_plant": rec.get("bp"),
            "flashed": rec.get("fl"), "speed": rec.get("spd"), "aim_err": rec.get("err"),
            "nearest_mate": rec.get("iso"), "round_sec": rec.get("rsec"),
            "hits": rec.get("hg") or {}, "taken": rec.get("ihg") or {},
        })
    if out:
        icon_keys.add("headshot")  # the kill feed marks headshots
    return {
        "points": out,
        # the shape web/src/components/map reads (the match tab's tabs.map)
        "radar_uri": projection["radar_uri"],
        "radar_size": projection["radar_size"],
        "has_lower": projection["has_lower"],
        "weapon_icons": ui_icons.payload(icon_keys),
        "has_positions": any(
            isinstance(p.get("my_px"), (int, float)) and pd.notna(p["my_px"]) for p in out
        ),
    }


def build_map_positions(
    spec: FilterSpec,
    map_name: str,
    *,
    entries: list[dict] | None = None,
    player: str | None = None,
    stats_of=None,
    lang: str = "en",
) -> dict[str, Any]:
    """Every duel of one map over the same window the map cards use: the last N
    matches OF THIS MAP, the same filters, the same cached frames - no demo is
    parsed here."""
    ctx = _context(spec, entries, player, stats_of)
    if ctx is None or not map_name:
        return _empty_positions(spec, map_name)
    entries, player, _reader, _stats_of, _fingerprint = ctx
    frames = _frames_of(ctx)
    kinds = _kinds(frames, spec)
    trimmed = (
        aggregate.newest_per_map(frames, spec.last_n, kinds)
        if spec.period == "last_n" and spec.last_n
        else frames
    )
    scoped = spec.model_copy(update={"period": "all", "last_n": None, "maps": (map_name,)})
    view = _view_of(trimmed, scoped, kinds)

    matches = _match_rows(view)
    if len(matches):
        matches["rating"] = aggregate.rating_rows(matches)
    payload = _position_points(view, entries, player, map_name, lang)
    rounds = pd.to_numeric(view.matches.get("rounds", pd.Series(dtype=float)), errors="coerce")
    return _clean({
        "map": map_name,
        "player": player,
        "player_name": frames.players.get(str(player)),
        "scope": _scope(view, spec, kinds),
        "counts": {
            "matches": len(view.matches),
            "rounds": int(rounds.sum()) if len(rounds) else 0,
            "duels": len(view.duels),
        },
        "thresholds": {
            "cs_speed": aggregate.CS_SPEED,
            "iso_zone": aggregate.ISO_ZONE,
            "err_bad_deg": aggregate.ERR_BAD_DEG,
            "place_min_n": aggregate.PLACE_MIN_N,
        },
        "matches": [
            {
                "demo_id": row.get("demo_id"),
                "date": (row.get("played_at").isoformat() if hasattr(row.get("played_at"), "isoformat") else row.get("played_at")),
                "result": row.get("result"),
                "score": list(row.get("score")) if isinstance(row.get("score"), tuple) else row.get("score"),
                "rating": row.get("rating"),
            }
            for row in matches.to_dict("records")
        ],
        **payload,
        "filters": spec.model_dump(mode="json"),
    })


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
