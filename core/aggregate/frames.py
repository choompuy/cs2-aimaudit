"""Library entries + cached per-match stats -> the matches / duels / weapons frames."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, UTC

import numpy as np
import pandas as pd

from core.matchlist import kind_of
from core.matchstats import STATS_VERSION
from .registry import _SIDES


_MATCH_COLS = (
    "rounds", "kills", "deaths", "shots", "hits", "first_shots", "first_hits",
    "hs_kills", "open_attempts", "open_wins",
    "kast_rounds", "died_rounds", "rounds_won", "assists", "flash_assists",
    "speed_shots", "still_shots",
    "kast_k", "kast_a", "kast_s", "kast_t",
    "mk1", "mk2", "mk3", "mk4", "mk5", "mk_multi",
    "c1_att", "c1_won", "c2_att", "c2_won", "c3_att", "c3_won", "c4_att", "c4_won",
    "c5_att", "c5_won", "clutch_att", "clutch_won",
)


_CLUTCH_X = (1, 2, 3, 4, 5)


_EMPTY_MATCHES = pd.DataFrame(columns=["demo_id", "map", "played_at"])


@dataclass
class Frames:
    """Everything the Dashboard knows, built once per library + player change."""

    matches: pd.DataFrame
    duels: pd.DataFrame
    weapons: pd.DataFrame  # one row per (match, weapon)
    pending: list = field(default_factory=list)  # demo ids without usable stats
    missing: list = field(default_factory=list)  # demo ids whose file is gone
    players: dict = field(default_factory=dict)
    version: int = STATS_VERSION


def _iso(v) -> datetime | None:
    if isinstance(v, datetime):
        return v
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v)
        except ValueError:
            return None
    return None


def _num(v) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return np.nan
    return x


def _fallback_time(entry: dict) -> datetime:
    """No stats date: the entry's file mtime, else when it was added."""
    mt = entry.get("mtime_ns")
    if isinstance(mt, int) and mt > 0:
        return datetime.fromtimestamp(mt / 1e9, tz=UTC)
    when = _iso(entry.get("added"))
    return when or datetime.min.replace(tzinfo=UTC)


def _match_row(entry: dict, stats: dict) -> dict:
    """The matches-frame row of one cached summary. The side blocks become ct_* / t_*
 columns; the match-level numbers stay as the summary computed them."""
    m = entry.get("match") if isinstance(entry.get("match"), dict) else {}
    sides = stats.get("sides") or {}
    row = {
        "demo_id": entry["id"],
        "name": entry.get("name") or "",
        "map": stats.get("map") or entry.get("map") or "",
        "kind": kind_of(m.get("provider"), m.get("mode")),
        "played_at": _iso(stats.get("played_at")) or _fallback_time(entry),
        "result": stats.get("result") or None,
        "score": (
            tuple(stats["score"])
            if isinstance(stats.get("score"), (list, tuple)) and len(stats["score"]) == 2
            else None
        ),
        "rounds": _num(stats.get("rounds")),
        "kills": _num(stats.get("kills")),
        "deaths": _num(stats.get("deaths")),
        "shots": _num(stats.get("shots")),
        "hits": _num(stats.get("hits")),
        "hs_kills": _num(stats.get("hs_kills")),
        "open_attempts": _num(stats.get("open_attempts")),
        "open_wins": _num(stats.get("open_wins")),
        "adr": _num(stats.get("adr")),
        "kd": _num(stats.get("kd")),
        "hs_pct": _num(stats.get("hs_pct")),
        "accuracy": _num(stats.get("accuracy")),
        "open_win_pct": _num(stats.get("open_win_pct")),
        "first_shots": _num(stats.get("first_shots")),
        "first_hits": _num(stats.get("first_hits")),
        "first_acc": np.nan,
        "aim_err": _num(stats.get("aim_err")),
        "duration": _num(stats.get("duration")),
        "trade_kills": _num(stats.get("trade_kills")),
        "traded_deaths": _num(stats.get("traded_deaths")),
        "hs_hits": _num(stats.get("hs_hits")),
        "fl_known": _num(stats.get("fl_known")),
        "fl_shots": _num(stats.get("fl_shots")),
        "sl_known": _num(stats.get("sl_known")),
        "sl_shots": _num(stats.get("sl_shots")),
        "stops": dict(stats.get("stops") or {}),
        "hitgroups": dict(stats.get("hitgroups") or {}),
        "flick": [float(x) for x in (stats.get("flick") or []) if x is not None],
        "settle": [float(x) for x in (stats.get("settle") or []) if x is not None],
        "util": dict(stats.get("util") or {}) or None,
        "tickrate": _num(stats.get("tickrate")),
    }
    if row["first_shots"] > 0:
        row["first_acc"] = 100.0 * row["first_hits"] / row["first_shots"]
    row.update(_flat_v3(stats))
    for side in _SIDES:
        b = dict(sides.get(side) or {})
        b.update(_flat_v3(b))
        for col in _MATCH_COLS:
            row[f"{side.lower()}_{col}"] = _num(b.get(col))
        row[f"{side.lower()}_adr"] = _num(b.get("adr"))
    return row


def _flat_v3(block: dict) -> dict:
    """The v3 round facts of a match or a side block as flat numeric columns: the 0-5
 kill rounds -> mk1..mk5 (+ mk_multi, the 2K+ rounds), the clutch dict ->
 c{x}_att / c{x}_won (+ the totals) and the KAST components kast_k/a/s/t (a round
 can hold several of them - the Dashboard's KAST bar reads the pooled counts).
 A v2 block has none: NaN, no data."""
    out = {
        k: _num(block.get(k))
        for k in ("kast_rounds", "kast_k", "kast_a", "kast_s", "kast_t",
                  "died_rounds", "rounds_won", "assists",
                  "flash_assists", "speed_shots", "still_shots")
    }
    mk = block.get("mk")
    if isinstance(mk, (list, tuple)) and len(mk) >= 6:
        for n in range(1, 6):
            out[f"mk{n}"] = _num(mk[n])
        out["mk_multi"] = float(sum(_num(x) for x in mk[2:6]))
    else:
        for n in range(1, 6):
            out[f"mk{n}"] = np.nan
        out["mk_multi"] = np.nan
    cl = block.get("clutches")
    att = won = 0.0
    for x in _CLUTCH_X:
        cell = cl.get(str(x)) if isinstance(cl, dict) else None
        a, w = (
            (_num(cell[0]), _num(cell[1]))
            if isinstance(cell, (list, tuple)) and len(cell) == 2
            else (np.nan, np.nan)
        )
        out[f"c{x}_att"], out[f"c{x}_won"] = a, w
        att, won = att + (0 if pd.isna(a) else a), won + (0 if pd.isna(w) else w)
    out["clutch_att"] = att if isinstance(cl, dict) else np.nan
    out["clutch_won"] = won if isinstance(cl, dict) else np.nan
    return out


_DUEL_NUM = ("d", "dur", "err", "errhw", "spd", "sh", "dy", "dp", "rsec", "iso",
             "kx", "ky", "vx", "vy")


_DUEL_BOOL = ("hs", "op", "oh", "lc", "ns", "ts", "ab", "pn", "fh", "fl", "sl",
              "rk", "tr", "td", "bp")


_DUEL_KEYS = (
    "r", "res", "w", "c", "s", "d", "dur", "err", "errhw", "spd", "sh", "first", "hs", "op",
    # v4
    "dy", "dp", "oh", "ow", "rsec", "lc", "ns", "ts", "ab", "pn", "fh", "fl", "sl", "rk",
    "tr", "td", "bp", "kx", "ky", "vx", "vy", "iso",
)


def _duel_frame(rows: list[tuple]) -> pd.DataFrame:
    """The duels frame of all matches at once, from (demo_id, map, when, duel)
    tuples (the cache's short keys -> frame columns). One frame is far cheaper
    than one per match glued together."""
    if not rows:
        return pd.DataFrame()
    demo_ids, maps, whens, duels = zip(*rows, strict=True)
    cols = {"demo_id": demo_ids, "map": maps, "played_at": whens}
    for k in _DUEL_KEYS:
        cols[k] = [d.get(k) for d in duels]
    out = pd.DataFrame(cols)
    for k in _DUEL_NUM:
        out[k] = pd.to_numeric(out[k], errors="coerce")
    for k in _DUEL_BOOL:
        out[k] = pd.array([None if v is None else bool(v) for v in cols[k]], dtype="boolean")
    out["r"] = pd.to_numeric(out["r"], errors="coerce").astype("Int64")
    return out


def _weapon_frame(
    demo_id: str, map_: str, when: datetime, weapons: dict
) -> pd.DataFrame:
    if not weapons:
        return pd.DataFrame()
    rows = []
    for w, cell in weapons.items():
        if not isinstance(cell, dict):
            continue
        rows.append(
            {
                "demo_id": demo_id, "map": map_, "played_at": when, "w": str(w),
                "shots": _num(cell.get("shots")), "hits": _num(cell.get("hits")),
                "first_shots": _num(cell.get("first_shots")),
                "first_hits": _num(cell.get("first_hits")),
                "kills": _num(cell.get("kills")),
                "deaths": _num(cell.get("deaths")),
                "hs_kills": _num(cell.get("hs_kills")),
                # v4
                "err_med": _num(cell.get("err_med")),
                "mov": _num(cell.get("mov")),
                "rsk": _num(cell.get("rsk")),
                "med_d": _num(cell.get("med_d")),
                "med_s": _num(cell.get("med_s")),
                "bul": cell.get("bul") or [],
                "spr": cell.get("spr") or [],
            }
        )
    return pd.DataFrame(rows)


def build_frames(entries, me_sid: str, stats_of) -> Frames:
    """Read the cached summaries of every library entry and build the frames. `stats_of`
 is core.matchstats.cached_stats (or a test's stand-in): a missing / stale / other
 player's cache reads as None or a foreign me_sid -> the entry lands in `pending`
 (the background queue recomputes it). A gone linked file is `missing`: it cannot be
 recomputed, so it counts with what was cached while it was there, or is left out.
 `players` collects every identity seen in any cache (the
 profile picker's candidates)."""
    match_rows, duel_rows, weapon_parts = [], [], []
    pending: list[str] = []
    missing: list[str] = []
    players: dict[str, str] = {}
    seen: dict[str, int] = {}  # matches each identity played in
    names: dict[str, str] = {}
    for e in entries:
        gone = e.get("status") == "missing"
        if gone:
            missing.append(e["id"])
        stats = stats_of(e)
        if not stats:
            if not gone:  # nothing to recompute a deleted file from
                pending.append(e["id"])
            continue
        sid = str(stats.get("me_sid") or "")
        roster = stats.get("roster") or {}
        for other, name in roster.items():
            seen[other] = seen.get(other, 0) + 1
            names.setdefault(other, str(name))
        if sid:
            players.setdefault(sid, str(stats.get("me_name") or sid))
        if sid != me_sid:
            if roster and me_sid not in roster:
                continue  # they did not play this one: nothing to compute
            pending.append(e["id"])  # the cache belongs to another player
            continue
        when = _iso(stats.get("played_at")) or _fallback_time(e)
        map_ = stats.get("map") or e.get("map") or ""
        match_rows.append(_match_row(e, stats))
        duel_rows += [(e["id"], map_, when, d) for d in stats.get("duels") or []]
        w = _weapon_frame(e["id"], map_, when, stats.get("weapons") or {})
        if len(w):
            weapon_parts.append(w)
    # pickable: everybody cached summaries belong to, then whoever keeps showing up
    regulars = sorted((s for s, n in seen.items() if n > 1 and s not in players), key=lambda s: (-seen[s], names[s].casefold()))
    players.update({s: names[s] for s in regulars})
    matches = (
        pd.DataFrame(match_rows).sort_values("played_at").reset_index(drop=True)
        if match_rows
        else _EMPTY_MATCHES.copy()
    )
    if len(matches):
        matches["wins"] = (matches["result"] == "win").astype(float)
        matches["n"] = 1.0
    duels = (
        _duel_frame(duel_rows)
    )
    weapons = (
        pd.concat(weapon_parts, ignore_index=True)
        if weapon_parts
        else pd.DataFrame(columns=["demo_id", "map", "played_at", "w"])
    )
    return Frames(
        matches=matches, duels=duels, weapons=weapons, pending=pending,
        missing=missing, players=players, version=STATS_VERSION,
    )
