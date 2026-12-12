"""Pure-data Match viewmodels built from the existing core analysis functions."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import pandas as pd

import core
import i18n
from server.schemas import MatchFilterSpec
from server.services.cache import TTLCache
from server.viewmodels import tables
from server.viewmodels.dashboard import _clean
from ui import radar as radar_image

_match_cache: TTLCache[str, dict[str, Any]] = TTLCache(maxsize=12, ttl=1.0)


def _frame(value) -> pd.DataFrame:
    return value.copy() if isinstance(value, pd.DataFrame) else pd.DataFrame()


def _match_filters(spec: MatchFilterSpec):
    from core.filters import Filters

    return Filters(
        weapons=set(spec.weapons) or None,
        classes=set(spec.classes) or None,
        rounds=(spec.round_from, spec.round_to)
        if spec.round_from is not None and spec.round_to is not None else None,
        side=None if spec.side == "All" else spec.side,
        results=set(spec.results) or None,
        dist=(spec.distance_min if spec.distance_min is not None else 0.0,
              spec.distance_max if spec.distance_max is not None else float("inf"))
        if spec.distance_min is not None or spec.distance_max is not None else None,
    )


def _map_projection(points: pd.DataFrame, map_name: str) -> dict:
    """Project world coordinates into the same radar pixel space as the legacy Map page."""
    if points.empty:
        return {"points": points, "radar_uri": None, "radar_size": 1000, "has_lower": False}
    radar = core.load_radar(map_name)
    projected = points.copy()
    if radar:
        size = float(radar["size"])
        my_x, my_y = core.world_to_radar(projected["my_x"], projected["my_y"], radar)
        opp_x, opp_y = core.world_to_radar(projected["opp_x"], projected["opp_y"], radar)
        projected["my_px"] = my_x
        projected["my_py"] = size - my_y
        projected["opp_px"] = opp_x
        projected["opp_py"] = size - opp_y
        projected["my_lower"] = core.on_lower_level(projected["my_z"], radar)
        projected["opp_lower"] = core.on_lower_level(projected["opp_z"], radar)
        radar_uri = radar_image.radar_uri(radar["png"])
        return {"points": projected, "radar_uri": radar_uri, "radar_size": size,
                "has_lower": bool(radar.get("lower"))}

    xs = pd.concat([projected["my_x"], projected["opp_x"]], ignore_index=True).dropna().astype(float)
    ys = pd.concat([projected["my_y"], projected["opp_y"]], ignore_index=True).dropna().astype(float)
    if xs.empty or ys.empty:
        return {"points": projected, "radar_uri": None, "radar_size": 1000, "has_lower": False}
    span = max(float(xs.max() - xs.min()), float(ys.max() - ys.min()), 1.0) * 1.1
    pad_x = (span - float(xs.max() - xs.min())) / 2
    pad_y = (span - float(ys.max() - ys.min())) / 2
    size = 1000.0
    projected["my_px"] = 50 + (projected["my_x"].astype(float) - float(xs.min()) + pad_x) / span * 900
    projected["my_py"] = 950 - (projected["my_y"].astype(float) - float(ys.min()) + pad_y) / span * 900
    projected["opp_px"] = 50 + (projected["opp_x"].astype(float) - float(xs.min()) + pad_x) / span * 900
    projected["opp_py"] = 950 - (projected["opp_y"].astype(float) - float(ys.min()) + pad_y) / span * 900
    projected["my_lower"] = False
    projected["opp_lower"] = False
    return {"points": projected, "radar_uri": None, "radar_size": size, "has_lower": False}


def _scope_rounds(demo, filters) -> set[int] | None:
    if filters.rounds is None and not filters.rounds_set:
        return None
    rounds = {r for r in (demo.sides or {}) if isinstance(r, int)}
    if filters.rounds is not None:
        lo, hi = filters.rounds
        rounds = {r for r in rounds if lo <= r <= hi}
    if filters.rounds_set:
        rounds &= set(filters.rounds_set)
    return rounds


def _weapon_filter(frame: pd.DataFrame, spec: MatchFilterSpec) -> pd.DataFrame:
    if not len(frame) or not (spec.weapons or spec.classes) or "weapon" not in frame:
        return frame.copy()
    from core.model import weapon_class

    masks = []
    if spec.weapons:
        masks.append(frame["weapon"].isin(spec.weapons))
    if spec.classes:
        masks.append(frame["weapon"].map(weapon_class).isin(spec.classes))
    mask = masks[0]
    for item in masks[1:]:
        mask = mask | item
    return frame[mask].copy()


def _duel_handover(demo, duels: pd.DataFrame, player: str) -> dict[str, dict]:
    """Per duel row key (its tick): the round the 2D replay plays it in and the victim."""
    out = {}
    for row in duels.itertuples() if len(duels) else ():
        tick = int(row.tick)
        out[str(row.tick)] = {
            "round": int(core.round_of_tick(demo.round_windows, tick) or row.round),
            "tick": tick,
            "victim": player if row.result == "death" else str(row.opponent),
        }
    return out


def build_match_bundle(
    demo: core.Demo,
    *,
    demo_id: str,
    player: str | None = None,
    spec: MatchFilterSpec | None = None,
    thresholds: dict | None = None,
    lang: str = "en",
) -> dict[str, Any]:
    """Build the full match read model: plain data plus the tables.toml grid payloads."""
    spec = spec or MatchFilterSpec()
    thresholds = thresholds or {}
    thr = float(thresholds.get("thr", 40))
    safe_dist = int(thresholds.get("safe_dist", 500))
    strict_dist = max(int(thresholds.get("strict_dist", 1500)), safe_dist + 100)
    window_s = float(thresholds.get("window_s", 3.0))
    player = str(player or "").strip()
    if player not in set(map(str, demo.players.get("sid", []))):
        player = str(demo.players.iloc[0]["sid"]) if len(demo.players) else ""

    material = {
        "demo": demo_id,
        "player": player,
        "filters": spec.model_dump(mode="json"),
        "thresholds": [thr, safe_dist, strict_dist, window_s],
        "lang": lang,
    }
    cache_key = hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()
    cached = _match_cache.get(cache_key)
    if cached is not None:
        return cached

    filters = _match_filters(spec)
    shots = _frame(core.shots_table(demo))
    shots = core.add_stop_quality(core.add_risk(shots, thr, safe_dist, strict_dist), thr)
    hurts = _frame(core.hurts_table(demo, shots))
    duels_all = _frame(core.build_duels(demo, window_s))
    shots_f, duels_f, hurts_f = core.apply_filters(shots, duels_all, hurts, filters)
    hurts_f = _frame(hurts_f)

    summary = _frame(core.player_summary(
        demo, duels_f, shots_f, thr, safe_dist, strict_dist,
        hurts=hurts_f, f=filters,
    ))
    winners = {int(r): outcome["winner"] for r, outcome in core.round_outcomes(demo).items()
               if outcome.get("winner")}
    scores = core.team_scores(demo, winners, _scope_rounds(demo, filters), filters.side)

    my_duels = core.duels_for(duels_f, player, filters.side) if player and len(duels_f) else pd.DataFrame()
    if filters.results and len(my_duels):
        my_duels = my_duels[my_duels["result"].isin(filters.results)].copy()

    my_shots = shots_f[shots_f["sid"].astype(str) == player].copy() if len(shots_f) else shots_f.copy()
    my_hurts = hurts_f[hurts_f["attacker_steamid"].astype(str) == player].copy() if len(hurts_f) and "attacker_steamid" in hurts_f else hurts_f.iloc[0:0].copy()
    hitgroups = core.hitgroup_counts(demo, player, my_hurts) if player else pd.Series(dtype=float)
    hit_damage = core.hitgroup_damage(demo, player, my_hurts) if player else pd.Series(dtype=float)
    weapon_stats = core.weapon_stats(demo, shots_f, player, thr, safe_dist, strict_dist, hurts_f) if player else pd.DataFrame()

    duels_for_stats = my_duels
    duel_kills = int((duels_for_stats["result"] == "kill").sum()) if len(duels_for_stats) else 0
    duel_deaths = int((duels_for_stats["result"] == "death").sum()) if len(duels_for_stats) else 0
    known_speed = my_shots["speed"].dropna() if len(my_shots) and "speed" in my_shots else pd.Series(dtype=float)
    known_risk = my_shots.loc[my_shots["dist"].notna() & my_shots["speed"].notna(), "risky"] if len(my_shots) else pd.Series(dtype=float)
    stops = my_shots[my_shots["stop"] == "stopped"] if len(my_shots) and "stop" in my_shots else my_shots.iloc[0:0]
    duel_errors = duels_for_stats["my_err"].dropna() if len(duels_for_stats) and "my_err" in duels_for_stats else pd.Series(dtype=float)
    first_shots = my_shots[my_shots["first_shot"]] if len(my_shots) and "first_shot" in my_shots else my_shots.iloc[0:0]
    shooting = {
        "shots": len(my_shots),
        "hits": int(my_shots["hit"].sum()) if len(my_shots) else 0,
        "accuracy_pct": float(my_shots["hit"].mean() * 100) if len(my_shots) else None,
        "headshot_hit_pct": float(hitgroups.get("head", 0) / hitgroups.sum() * 100) if hitgroups.sum() else None,
        "moving_shot_pct": float((known_speed > thr).mean() * 100) if len(known_speed) else None,
        "risky_shot_pct": float(known_risk.mean() * 100) if len(known_risk) else None,
        "counter_strafe_pct": float(stops["counter_strafe"].mean() * 100) if len(stops) and "counter_strafe" in stops else None,
        "first_shot_accuracy_pct": float(first_shots["hit"].mean() * 100) if len(first_shots) else None,
        "duel_kills": duel_kills,
        "duel_deaths": duel_deaths,
        "median_aim_error": float(duel_errors.median()) if len(duel_errors) else None,
        "median_duel_duration": float(duels_for_stats["duration_s"].median()) if len(duels_for_stats) else None,
        "hitgroups": hitgroups.to_dict(),
        "damage_by_hitgroup": hit_damage.to_dict(),
    }

    weapon_options = sorted(
        set(shots["weapon"].dropna().astype(str)) if len(shots) and "weapon" in shots else set()
    )
    from core.model import WEAPON_CLASSES
    utility_known = bool(core.utility_known(demo))
    utility = core.utility_table(demo, filters) if utility_known else pd.DataFrame()
    if len(utility):
        utility["player"] = utility["sid"].astype(str).map(demo.names).fillna(utility["sid"].astype(str))
    map_points = core.kill_points(demo, player, filters) if player else pd.DataFrame()
    if len(map_points):
        map_points["opponent_name"] = map_points["opponent"].astype(str).map(demo.names).fillna(map_points["opponent"].astype(str))
    map_projection = _map_projection(map_points, str(demo.header.get("map_name") or ""))
    outcomes = core.round_outcomes(demo)
    rounds = [
        {"round": int(n), "winner": row.get("winner"), "reason": row.get("reason"),
         "start_tick": (demo.round_windows or {}).get(int(n), (None, None))[0],
         "end_tick": (demo.round_windows or {}).get(int(n), (None, None))[1]}
        for n, row in sorted(outcomes.items())
    ]
    t = i18n.make_t(lang if lang in i18n.STR else "en")
    names = {str(k): str(v) for k, v in (demo.names or {}).items()}
    bundle = _clean({
        "demo_id": demo_id,
        "player": player,
        "match": {
            "map": demo.header.get("map_name"),
            "tickrate": demo.tickrate,
            "players": len(demo.players),
            "rounds": len(demo.round_windows or {}),
            "duration_ticks": max((int(v[1]) for v in (demo.round_windows or {}).values() if v and v[1] is not None), default=0),
        },
        "filters": spec.model_dump(mode="json"),
        "filter_options": {"weapons": weapon_options, "classes": sorted(WEAPON_CLASSES)},
        "counts": {"shots": len(my_shots), "duels": len(my_duels), "utility_known": utility_known,
                   "map_points": len(map_points)},
        "tabs": {
            "overview": {"scores": scores, "rounds": rounds,
                         "hero": tables.match_hero(summary, demo, player, scores),
                         "table": tables.overview_table(summary, demo, player, t)},
            "shooting": {**shooting, "table": tables.weapons_table(weapon_stats, t)},
            "duels": {"replay": _duel_handover(demo, my_duels, player),
                      "table": tables.duels_table(my_duels, names, t)},
            "utility": {"known": utility_known,
                        "table": tables.utility_table(utility, demo, player, t) if utility_known else None},
            "map": {"map": demo.header.get("map_name"), **map_projection,
                    "has_positions": bool(len(map_points))},
            "replay": {"rounds": rounds, "has_data": bool(demo.round_windows)},
        },
    })
    _match_cache.set(cache_key, bundle)
    return bundle


def invalidate_match_cache(demo_id: str | None = None) -> None:
    # TTL is deliberately short; a full clear is safer than partial key inspection.
    _match_cache.clear()
