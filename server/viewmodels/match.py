"""Pure-data Match viewmodels built from the existing core analysis functions."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import pandas as pd

import core
import i18n
import store
from core.duel_detail import duel_details
from core.matchstats import resolve_me
from server.schemas import MatchFilterSpec
from server.services.cache import TTLCache
from server.viewmodels import tables
from server.viewmodels.dashboard import _clean
from ui import icons as ui_icons
from ui import radar as radar_image

# A finished match does not change: entries leave only when the cache is full or the user
# deletes or clears something (invalidate_match_cache).
_match_cache: TTLCache[str, dict[str, Any]] = TTLCache(maxsize=32, ttl=float("inf"))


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
        projected["my_py"] = my_y  # world_to_radar is already y-down, like the SVG
        projected["opp_px"] = opp_x
        projected["opp_py"] = opp_y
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
    for who in ("my", "opp"):
        x, y = projected[f"{who}_x"].astype(float), projected[f"{who}_y"].astype(float)
        projected[f"{who}_px"] = 50 + (x - float(xs.min()) + pad_x) / span * 900
        projected[f"{who}_py"] = 950 - (y - float(ys.min()) + pad_y) / span * 900
        projected[f"{who}_lower"] = False
    return {"points": projected, "radar_uri": None, "radar_size": 1000.0, "has_lower": False}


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


def _rows(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    """The frame if it has that column, else an empty one."""
    return frame if len(frame) and column in frame else frame.iloc[0:0]


def _values(frame: pd.DataFrame, column: str) -> pd.Series:
    """The known values of a column; empty when the column is missing."""
    return frame[column].dropna() if len(frame) and column in frame else pd.Series(dtype=float)


def _pct(values: pd.Series) -> float | None:
    return float(values.mean() * 100) if len(values) else None


def _median(values: pd.Series) -> float | None:
    return float(values.median()) if len(values) else None


def _shooting_stats(
    shots: pd.DataFrame, duels: pd.DataFrame,
    hitgroups: pd.Series, damage: pd.Series, thr: float,
) -> dict:
    """The player's numbers on the Shooting tab."""
    speed = _values(shots, "speed")
    risk = (shots.loc[shots["dist"].notna() & shots["speed"].notna(), "risky"]
            if len(shots) else pd.Series(dtype=float))
    stops = _rows(shots, "stop")
    stops = stops[stops["stop"] == "stopped"] if len(stops) else stops
    first = _rows(shots, "first_shot")
    first = first[first["first_shot"]] if len(first) else first
    return {
        "shots": len(shots),
        "hits": int(shots["hit"].sum()) if len(shots) else 0,
        "accuracy_pct": _pct(shots["hit"]) if len(shots) else None,
        "headshot_hit_pct": float(hitgroups.get("head", 0) / hitgroups.sum() * 100) if hitgroups.sum() else None,
        "moving_shot_pct": _pct(speed > thr),
        "risky_shot_pct": _pct(risk),
        "counter_strafe_pct": _pct(stops["counter_strafe"]) if len(stops) and "counter_strafe" in stops else None,
        "first_shot_accuracy_pct": _pct(first["hit"]) if len(first) else None,
        "duel_kills": int((duels["result"] == "kill").sum()) if len(duels) else 0,
        "duel_deaths": int((duels["result"] == "death").sum()) if len(duels) else 0,
        "median_aim_error": _median(_values(duels, "my_err")),
        "median_duel_duration": float(duels["duration_s"].median()) if len(duels) else None,
        "hitgroups": hitgroups.to_dict(),
        "damage_by_hitgroup": damage.to_dict(),
    }


def _round_rows(demo, outcomes: dict) -> list[dict]:
    windows = demo.round_windows or {}
    return [
        {"round": int(n), "winner": row.get("winner"), "reason": row.get("reason"),
         "start_tick": windows.get(int(n), (None, None))[0],
         "end_tick": windows.get(int(n), (None, None))[1]}
        for n, row in sorted(outcomes.items())
    ]


def _account_in_match(demo, demo_id: str) -> str | None:
    """The user's own player in this match: the account the record was downloaded for,
    else the pick remembered for the match or the selected / running Steam account."""
    entry = store.get_demo(demo_id) or {}
    account = str(((entry.get("match") or {}).get("extra") or {}).get("account") or "")
    if account in set(demo.players["sid"].astype(str)):
        return account
    return resolve_me(demo, entry, store.read_accounts())


def _default_player(demo, account: str | None) -> str:
    """The account when it played, otherwise the first player by name."""
    if account:
        return account
    sids = demo.players["sid"].astype(str)
    return min(sids, key=lambda sid: str(demo.names.get(sid, sid)).casefold(), default="")


def _roster(demo, account: str | None) -> list[dict]:
    """Everybody in the match, for the player picker."""
    players = [
        {"sid": sid, "name": str(demo.names.get(sid, sid)), "team": demo.team_start.get(sid, "?"), "me": sid == account}
        for sid in demo.players["sid"].astype(str)
    ]
    return sorted(players, key=lambda p: (p["team"], p["name"].casefold()))


def _recorded_result(demo, demo_id: str, player: str, account: str | None) -> str | None:
    """The win/loss/tie the match record states (what the provider showed), as seen by
    `player`. The score comparison can disagree with it (inferred round winners), so it
    wins over the computed one. None without a record or when the teams are unknown."""
    record = (store.get_demo(demo_id) or {}).get("match") or {}
    result = record.get("result")
    if result not in ("win", "loss", "tie"):
        return None
    # the record is written from one account's side
    theirs, mine = demo.team_start.get(account), demo.team_start.get(player)
    if theirs is None or mine is None:
        return None
    if mine == theirs or result == "tie":
        return result
    return "loss" if result == "win" else "win"


def _match_header(demo) -> dict:
    windows = (demo.round_windows or {}).values()
    return {
        "map": demo.header.get("map_name"),
        "tickrate": demo.tickrate,
        "players": len(demo.players),
        "rounds": len(windows),
        "duration_ticks": max((int(v[1]) for v in windows if v and v[1] is not None), default=0),
    }


def build_match_bundle(
    demo: core.Demo,
    *,
    demo_id: str,
    revision: tuple = (),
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
    account = _account_in_match(demo, demo_id)
    if player not in set(map(str, demo.players.get("sid", []))):
        player = _default_player(demo, account)

    recorded = _recorded_result(demo, demo_id, player, account)
    material = {
        "demo": demo_id,
        "result": recorded,  # the record can be bound after the first build
        "account": account,  # names the user's team
        "revision": list(revision),  # a linked file can be replaced under the same id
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
    outcomes = core.round_outcomes(demo)
    winners = {int(r): outcome["winner"] for r, outcome in outcomes.items()
               if outcome.get("winner")}
    scores = core.team_scores(demo, winners, _scope_rounds(demo, filters), filters.side)

    my_duels = core.duels_for(duels_f, player, filters.side) if player and len(duels_f) else pd.DataFrame()
    if filters.results and len(my_duels):
        my_duels = my_duels[my_duels["result"].isin(filters.results)].copy()

    my_shots = shots_f[shots_f["sid"].astype(str) == player].copy() if len(shots_f) else shots_f.copy()
    my_hurts = (hurts_f[hurts_f["attacker_steamid"].astype(str) == player].copy()
                if len(hurts_f) and "attacker_steamid" in hurts_f else hurts_f.iloc[0:0].copy())
    hitgroups = core.hitgroup_counts(demo, player, my_hurts) if player else pd.Series(dtype=float)
    hit_damage = core.hitgroup_damage(demo, player, my_hurts) if player else pd.Series(dtype=float)
    weapon_stats = core.weapon_stats(demo, shots_f, player, thr, safe_dist, strict_dist, hurts_f) if player else pd.DataFrame()
    shooting = _shooting_stats(my_shots, my_duels, hitgroups, hit_damage, thr)

    weapon_options = sorted(
        set(shots["weapon"].dropna().astype(str)) if len(shots) and "weapon" in shots else set()
    )
    from core.model import WEAPON_CLASSES, weapon_class
    utility_known = bool(core.utility_known(demo))
    utility = core.utility_table(demo, filters) if utility_known else pd.DataFrame()
    if len(utility):
        utility["player"] = utility["sid"].astype(str).map(demo.names).fillna(utility["sid"].astype(str))
    map_points = core.kill_points(demo, player, filters) if player else pd.DataFrame()
    weapon_icon_keys: set[str] = set()
    if len(map_points):
        map_points["opponent_name"] = map_points["opponent"].astype(str).map(demo.names).fillna(map_points["opponent"].astype(str))
        keys = [ui_icons.weapon_key(w) or "" for w in map_points["weapon"]]
        map_points["weapon_key"] = keys
        weapon_icon_keys = {k for k in keys if k} | {"headshot"}  # the kill feed marks headshots
    t = i18n.make_t(lang if lang in i18n.STR else "en")
    if len(map_points):
        # the names people know, not the game's keys; the icons already went by weapon_key
        map_points["weapon"] = ui_icons.weapon_cells(map_points["weapon"], t)[1]
    map_projection = _map_projection(map_points, str(demo.header.get("map_name") or ""))
    rounds = _round_rows(demo, outcomes)
    names = {str(k): str(v) for k, v in (demo.names or {}).items()}
    bundle = _clean({
        "demo_id": demo_id,
        "account": account,
        "roster": _roster(demo, account),
        "player": player,
        "match": _match_header(demo),
        "filters": spec.model_dump(mode="json"),
        "filter_options": {"weapons": weapon_options, "classes": sorted(WEAPON_CLASSES),
                           "weapon_classes": {w: weapon_class(w) for w in weapon_options}},
        "counts": {"shots": len(my_shots), "duels": len(my_duels), "utility_known": utility_known,
                   "map_points": len(map_points)},
        "tabs": {
            "overview": {"scores": scores,
                         "hero": tables.match_hero(summary, demo, player, scores,
                                                  result=recorded, account=account),
                         "table": tables.overview_table(summary, demo, player, t, account)},
            "shooting": {**shooting, "table": tables.weapons_table(weapon_stats, t)},
            "duels": {"replay": _duel_handover(demo, my_duels, player),
                      "details": tables.name_duels(duel_details(demo, player, my_duels, shots, hurts, window_s), names, t),
                      "table": tables.duels_table(my_duels, names, t)},
            "utility": {"known": utility_known,
                        "table": tables.utility_table(utility, demo, player, t, account) if utility_known else None},
            "map": {"map": demo.header.get("map_name"), **map_projection,
                    "player_name": names.get(str(player), str(player or "—")),
                    "weapon_icons": ui_icons.payload(weapon_icon_keys) if weapon_icon_keys else {},
                    "has_positions": bool(len(map_points))},
            "replay": {"rounds": rounds, "has_data": bool(demo.round_windows)},
        },
    })
    _match_cache.set(cache_key, bundle)
    return bundle


def invalidate_match_cache() -> None:
    _match_cache.clear()
