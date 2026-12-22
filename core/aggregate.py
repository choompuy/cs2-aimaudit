"""Cross-match aggregates for the Dashboard page: pure pandas over the cached
per-match summaries (core/matchstats), never a demo parse, no web framework.

Everything the Dashboard draws comes from here, so it is unit-testable on its own:
- build_frames(): library entries + cached stats -> the matches / duels / weapons frames
- apply_view(): the filter bar's choices (side, maps, sources, period, dates) and the
 previous window of the same size for the deltas
- summarize() / trend() / by_map() / by_side() / by_weapon() / by_band() /
 by_duel_type() / distribution() / insights() / best_worst()
- the round-level blocks (cache v3): clutches() / multikills() / form() / records()

Column names stay language-neutral (metric ids); the view translates them. The metric
registry (METRICS) is the one place that knows each metric's unit, format and which
direction is better - the st.metric deltas and the insight wording read it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, UTC

import numpy as np
import pandas as pd

from core.matchlist import kind_of
from core.matchstats import STATS_VERSION
from core.roundstats import rating1

__all__ = [
    "METRICS", "MIN_N_DUELS", "MIN_N_MATCHES", "MIN_WINDOW_MATCHES", "BANDS",
    "ERR_BINS", "CS_SPEED", "DELTA_MAX", "Frames", "View", "apply_view",
    "best_worst", "build_frames", "by_band", "by_duel_type", "by_map",
    "by_side", "by_weapon", "clutches", "delta_block", "delta_windows",
    "distribution", "form", "insights", "metric_value", "multikills",
    "records", "summarize", "trend",
]

# ------------------------------------------------------- metric registry
#        "per_round" -> sum(num) / sum(rounds)
METRICS: dict[str, dict] = {
    "kd": {"label": "m_kd", "help": "m_kd_help", "kind": "ratio", "best": "high", "fmt": "{:.2f}", "unit": ""},
    "adr": {"label": "col_adr", "help": "col_adr_help", "kind": "wmean", "by": "rounds", "best": "high", "fmt": "{:.0f}", "unit": ""},
    "hs_pct": {"label": "col_hs_kills", "help": "col_hs_kills_help", "kind": "pct", "num": "hs_kills", "den": "kills", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "accuracy": {"label": "m_acc", "help": "m_acc_help", "kind": "pct", "num": "hits", "den": "shots", "best": "high", "fmt": "{:.1f}", "unit": "%"},
    "open_win_pct": {"label": "m_open_rate", "help": "m_open_rate_help", "kind": "pct", "num": "open_wins", "den": "open_attempts", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "first_acc": {"label": "m_first_acc", "help": "m_first_acc_help", "kind": "pct", "num": "first_hits", "den": "first_shots", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "win_rate": {"label": "dash_win_rate", "help": "dash_win_rate_help", "kind": "pct", "num": "wins", "den": "n", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "aim_err": {"label": "m_err", "help": "m_err_help", "kind": "duel_median", "col": "err", "best": "low", "fmt": "{:.1f}", "unit": "°"},
    "duration": {"label": "m_dur", "help": "m_dur_help", "kind": "duel_median", "col": "dur", "best": "low", "fmt": "{:.2f}", "unit": "s"},
    "rating": {"label": "dash_rating", "help": "dash_rating_help", "kind": "rating", "best": "high", "fmt": "{:.2f}", "unit": ""},
    "kast": {"label": "dash_kast", "help": "dash_kast_help", "kind": "pct", "num": "kast_rounds", "den": "rounds", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "kpr": {"label": "dash_kpr", "help": "dash_kpr_help", "kind": "per_round", "num": "kills", "best": "high", "fmt": "{:.2f}", "unit": ""},
    "round_win": {"label": "dash_round_win", "help": "dash_round_win_help", "kind": "pct", "num": "rounds_won", "den": "rounds", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "mk_pct": {"label": "dash_mk_pct", "help": "dash_mk_pct_help", "kind": "pct", "num": "mk_multi", "den": "rounds", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "clutch_pct": {"label": "dash_clutch_pct", "help": "dash_clutch_pct_help", "kind": "pct", "num": "clutch_won", "den": "clutch_att", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "traded_pct": {"label": "dash_traded_pct", "help": "dash_traded_pct_help", "kind": "pct", "num": "traded_deaths", "den": "deaths", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "cs_pct": {"label": "dash_cs_pct", "help": "dash_cs_pct_help", "kind": "pct", "num": "still_shots", "den": "speed_shots", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "onhead": {"label": "m_onhead", "help": "m_onhead_help", "kind": "duel_pct", "col": "oh", "best": "high", "fmt": "{:.0f}", "unit": "%"},
    "settle": {"label": "m_settle", "help": "m_settle_help", "kind": "list_median", "col": "settle", "best": "low", "fmt": "{:.0f}", "unit": " ms"},
    "flick": {"label": "m_swing_med", "help": "m_swing_med_help", "kind": "list_median", "col": "flick", "best": "low", "fmt": "{:.0f}", "unit": " ct"},
    "apr": {"label": "dash_apr", "help": "dash_apr_help", "kind": "per_round", "num": "assists", "best": "high", "fmt": "{:.2f}", "unit": ""},
}


MIN_N_DUELS = 15
MIN_N_MATCHES = 4  # matches before a map verdict
MIN_WINDOW_MATCHES = 3

BANDS = (
    ("close", 0.0, 500.0),
    ("mid", 500.0, 1500.0),
    ("long", 1500.0, float("inf")),
)

ERR_BINS = (
    ("e1", 0.0, 1.0),
    ("e13", 1.0, 3.0),
    ("e36", 3.0, 6.0),
    ("e6", 6.0, float("inf")),
)
ERR_BAD_DEG = 3.0
CS_SPEED = 80.0
ISO_ZONE = 600.0

_SIDES = ("CT", "T")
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


# ------------------------------------------------------------------ frames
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
        if sid:
            players.setdefault(sid, str(stats.get("me_name") or sid))
        if sid != me_sid:
            pending.append(e["id"])  # the cache belongs to another player
            continue
        when = _iso(stats.get("played_at")) or _fallback_time(e)
        map_ = stats.get("map") or e.get("map") or ""
        match_rows.append(_match_row(e, stats))
        duel_rows += [(e["id"], map_, when, d) for d in stats.get("duels") or []]
        w = _weapon_frame(e["id"], map_, when, stats.get("weapons") or {})
        if len(w):
            weapon_parts.append(w)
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


# ------------------------------------------------------------------- view
@dataclass
class View:
    """The filtered Dashboard view: what every block draws."""

    matches: pd.DataFrame
    previous: pd.DataFrame
    duels: pd.DataFrame  # duels of `matches`, side-filtered
    duels_prev: pd.DataFrame
    base: pd.DataFrame
    weapons: pd.DataFrame
    side: str = "All"
    n_selected: int = 0


def _side_effective(matches: pd.DataFrame, side: str) -> pd.DataFrame:
    """Rewrite the metric columns with the side block's numbers and recompute the
 derived percents; drop the matches with no data at all on that side."""
    if side not in _SIDES or not len(matches):
        return matches
    out = matches.copy()
    p = f"{side.lower()}_"
    for col in _MATCH_COLS:
        out[col] = matches[f"{p}{col}"]
    out["adr"] = matches[f"{p}adr"]
    out["kd"] = [
        _kd(k, d) for k, d in zip(out["kills"], out["deaths"], strict=True)
    ]
    for tgt, num, den in (
        ("hs_pct", "hs_kills", "kills"),
        ("open_win_pct", "open_wins", "open_attempts"),
        ("first_acc", "first_hits", "first_shots"),
    ):
        out[tgt] = 100.0 * out[num] / out[den].where(out[den] > 0, np.nan)
    has = (out[["rounds", "kills", "deaths", "shots", "open_attempts"]] > 0).any(axis=1)
    return out[has].reset_index(drop=True)


def _within_period(
    matches: pd.DataFrame, last_n: int | None, date_from: date | None, date_to: date | None
) -> pd.DataFrame:
    """The period cut: the last `last_n` matches and/or the inclusive date range."""
    out = matches
    if date_from is not None or date_to is not None:
        days = pd.to_datetime(out["played_at"]).dt.date
        if date_from is not None:
            out = out[days >= date_from]
        if date_to is not None:
            out = out[days <= date_to]
    if last_n is not None and len(out) > last_n:
        out = out.iloc[-last_n:]
    return out.reset_index(drop=True)


def _duels_of(duels: pd.DataFrame, ids: set, side: str) -> pd.DataFrame:
    if not len(duels) or not ids:
        return duels.iloc[:0]
    out = duels[duels["demo_id"].isin(ids)]
    if side in _SIDES and len(out):
        out = out[out["s"] == side]
    return out.reset_index(drop=True)


def _duel_filter(
    duels: pd.DataFrame,
    weapons: tuple[str, ...] = (),
    classes: tuple[str, ...] = (),
    dtype: str = "all",
    bands: tuple[str, ...] = (),
    nolow: bool = True,
) -> pd.DataFrame:
    """The DUEL-level part of the filter bar: weapon / weapon class, duel type
 (opening / trade / other), distance band and the low-confidence exclusion.
 These cuts shape every duel-based block; the match-level numbers (KAST,
 Rating, ...) stay - a cache row is a whole match, they cannot be recomputed
 per gun here (the single-match views show that cut already)."""
    if not len(duels):
        return duels
    out = duels
    if nolow:
        out = out[~out["lc"].fillna(False).astype(bool)] if "lc" in out.columns else out
    if weapons and "w" in out.columns:
        out = out[out["w"].isin(set(weapons))]
    if classes and "c" in out.columns:
        out = out[out["c"].isin(set(classes))]
    if dtype in ("opening", "trades", "other"):
        op = out["op"].fillna(False).astype(bool) if "op" in out.columns else False
        tr = out["tr"].fillna(False).astype(bool) if "tr" in out.columns else False
        if dtype == "opening":
            out = out[op]
        elif dtype == "trades":
            out = out[tr]
        else:
            out = out[~op & ~tr]
    if bands and "d" in out.columns:
        band = pd.Series(False, index=out.index)
        for name in bands:
            lo, hi = next(
                (lo, hi) for n, lo, hi in BANDS if n == name
            )
            band |= (out["d"] >= lo) & (out["d"] < hi)
        out = out[band]
    return out.reset_index(drop=True)


def apply_view(
    frames: Frames,
    side: str = "All",
    maps: tuple[str, ...] = (),
    kinds: tuple[str, ...] = (),
    last_n: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    weapons: tuple[str, ...] = (),
    classes: tuple[str, ...] = (),
    dtype: str = "all",
    bands: tuple[str, ...] = (),
    nolow: bool = True,
) -> View:
    """Apply the filter bar. The side pick rewrites the metric columns with the CT/T
 blocks (and filters the duels by my side); maps / kinds / period are plain row
 cuts. The duel-level picks (weapons / classes / duel type / bands / low-conf)
 cut the duels frame of the view (and of the previous window) - every duel-based
 block follows them. `previous` holds the window of the same size right before
 the selection (same side / maps / kinds, no period) - the deltas of the summary
 tiles."""
    matches = frames.matches
    if maps and len(matches):
        matches = matches[matches["map"].isin(maps)]
    if kinds and len(matches):
        matches = matches[matches["kind"].isin(kinds)]
    matches = matches.reset_index(drop=True)
    n_selected = len(matches)

    current = _within_period(matches, last_n, date_from, date_to)
    base = _side_effective(current, side)
    ids = set(base["demo_id"]) if len(base) else set()

    first_at = current["played_at"].min() if len(current) else None
    before = matches
    if first_at is not None:
        before = matches[matches["played_at"] < first_at]
    prev_raw = before.iloc[-len(current):] if len(current) else before.iloc[:0]
    previous = _side_effective(prev_raw, side)
    prev_ids = set(previous["demo_id"]) if len(previous) else set()

    weapons_view = (
        frames.weapons[frames.weapons["demo_id"].isin(ids)].reset_index(drop=True)
        if len(frames.weapons) and ids
        else frames.weapons.iloc[:0]
    )
    duels_now = _duel_filter(
        _duels_of(frames.duels, ids, side), weapons, classes, dtype, bands, nolow
    )
    duels_prev = _duel_filter(
        _duels_of(frames.duels, prev_ids, side), weapons, classes, dtype, bands, nolow
    )
    return View(
        matches=base,
        previous=previous,
        duels=duels_now,
        duels_prev=duels_prev,
        base=current,
        weapons=weapons_view,
        side=side,
        n_selected=n_selected,
    )


# --------------------------------------------------------------- summary
def _col(frame: pd.DataFrame, name: str) -> pd.Series:
    if not len(frame) or name not in frame.columns:
        return pd.Series(dtype=float)
    return pd.to_numeric(frame[name], errors="coerce")


def _sum(frame: pd.DataFrame, name: str) -> float:
    s = _col(frame, name)
    return float(s.sum()) if len(s) else 0.0


def _wmean(frame: pd.DataFrame, name: str, by: str) -> float:
    """The per-round mean over several matches: sum(value x rounds) / sum(rounds) -
 matches where the value is unknown contribute neither numerator nor denominator."""
    c, w = _col(frame, name), _col(frame, by)
    ok = c.notna() & w.notna() & (w > 0)
    if not ok.any():
        return np.nan
    return float((c[ok] * w[ok]).sum() / w[ok].sum())


def _median(duels: pd.DataFrame, col: str) -> float:
    s = _col(duels, col).dropna()
    return float(s.median()) if len(s) else np.nan


def _duel_pct(duels: pd.DataFrame, col: str) -> float:
    if not len(duels) or col not in duels.columns:
        return np.nan
    v = duels[col].dropna()
    return float(v.mean() * 100.0) if len(v) else np.nan


def _list_median(matches: pd.DataFrame, col: str) -> float:
    vals: list[float] = []
    if len(matches) and col in matches.columns:
        for one in matches[col]:
            if isinstance(one, (list, tuple)):
                vals.extend(float(x) for x in one if x is not None and not pd.isna(x))
    return float(np.median(vals)) if vals else np.nan


def _win_rate(matches: pd.DataFrame, num: str) -> float:
    known = (
        int(matches["result"].notna().sum())
        if len(matches) and "result" in matches.columns
        else 0
    )
    return 100.0 * _sum(matches, num) / known if known else np.nan


# kind -> (matches, duels, metric id, metric spec) -> value
_METRIC_KINDS = {
    "duel_median": lambda ma, du, mid, m: _median(du, m["col"]),
    "duel_pct": lambda ma, du, mid, m: _duel_pct(du, m["col"]),
    "list_median": lambda ma, du, mid, m: _list_median(ma, m["col"]),
    "ratio": lambda ma, du, mid, m: _kd(_sum(ma, "kills"), _sum(ma, "deaths")),
    "wmean": lambda ma, du, mid, m: _wmean(ma, mid, m["by"]),
    "rating": lambda ma, du, mid, m: _rating_of(ma),
    "per_round": lambda ma, du, mid, m: _share(ma, m["num"], "rounds", 1.0),
}


def metric_value(matches: pd.DataFrame, duels: pd.DataFrame, mid: str) -> float:
    """One METRICS id over a (matches, duels) pair - the summary and the deltas both
 go through here, so they can never disagree."""
    m = METRICS[mid]
    compute = _METRIC_KINDS.get(m["kind"])
    if compute is not None:
        return compute(matches, duels, mid, m)
    if mid == "win_rate":
        return _win_rate(matches, m["num"])
    return _share(matches, m["num"], m["den"], 100.0)


def _share(frame: pd.DataFrame, num: str, den: str, scale: float) -> float:
    """scale x sum(num) / sum(den) over the rows that know both (a match without the
 numerator's data adds nothing to the denominator either)."""
    a, b = _col(frame, num), _col(frame, den)
    ok = a.notna() & b.notna()
    total = float(b[ok].sum()) if ok.any() else 0.0
    return scale * float(a[ok].sum()) / total if total else np.nan


def summarize(view: View) -> dict:
    """The summary block's numbers: weighted aggregates over the current view, plus the
 same numbers over the previous window (the st.metric deltas)."""
    cur, prev = view.matches, view.previous
    out = {
        "n": len(cur),
        "n_prev": len(prev),
        "rounds": _sum(cur, "rounds"),
        "kills": _sum(cur, "kills"),
        "deaths": _sum(cur, "deaths"),
        "duels_n": len(view.duels),
        "trade_kills": _sum(cur, "trade_kills"),
        "traded_deaths": _sum(cur, "traded_deaths"),
        "cur": {},
        "prev": {},
    }
    for mid in METRICS:
        out["cur"][mid] = metric_value(cur, view.duels, mid)
        out["prev"][mid] = metric_value(prev, view.duels_prev, mid)
    out["delta"], out["delta_info"] = delta_block(view)
    return out


DELTA_MAX = 10


def delta_windows(view: View) -> dict | None:
    """The ADAPTIVE windows behind the tile deltas: the last W matches
 against the W right before them, W = clamp(floor((n + n_prev) / 2), 3, 10).
 A real previous window (a period cut) wins ("outer"); a selection that
 covers everything is split in half ("split") - 8 matches with no period
 cut still show deltas. Under 2 x MIN_WINDOW_MATCHES matches in the span:
 None ("too few matches to compare")."""
    n_now, n_out = len(view.matches), len(view.previous)
    n_total = n_now + n_out
    if n_total < 2 * MIN_WINDOW_MATCHES:
        return None
    w = min(max(n_total // 2, MIN_WINDOW_MATCHES), DELTA_MAX)
    recent = view.matches.iloc[-w:]
    if n_out:
        prev = view.previous.iloc[-w:]
        prev_duels = (
            view.duels_prev[view.duels_prev["demo_id"].isin(set(prev["demo_id"]))]
            if len(view.duels_prev) and len(prev)
            else view.duels_prev.iloc[:0]
        )
    else:
        prev = view.matches.iloc[:-w].iloc[-w:]
        prev_duels = (
            view.duels[view.duels["demo_id"].isin(set(prev["demo_id"]))]
            if len(view.duels) and len(prev)
            else view.duels.iloc[:0]
        )
    recent_duels = (
        view.duels[view.duels["demo_id"].isin(set(recent["demo_id"]))]
        if len(view.duels) and len(recent)
        else view.duels.iloc[:0]
    )
    return {
        "recent": recent, "prev": prev,
        "recent_duels": recent_duels.reset_index(drop=True),
        "prev_duels": prev_duels.reset_index(drop=True),
        "w": int(w), "prev_n": int(len(prev)),
        "mode": "outer" if n_out else "split",
    }


def delta_block(view: View) -> tuple[dict, dict | None]:
    """({metric: recent-W minus previous-W}, the window's description). The
 VALUE a tile shows stays the whole view's aggregate; the delta describes
 the trend inside it (delta_windows)."""
    dw = delta_windows(view)
    if dw is None:
        return {}, None
    out: dict[str, float] = {}
    for mid in METRICS:
        r = metric_value(dw["recent"], dw["recent_duels"], mid)
        p = metric_value(dw["prev"], dw["prev_duels"], mid)
        out[mid] = (
            float(r) - float(p)
            if r is not None and p is not None and pd.notna(r) and pd.notna(p)
            else None
        )
    return out, {"w": dw["w"], "prev_n": dw["prev_n"], "mode": dw["mode"]}


# ----------------------------------------------------------------- trend
def trend(view: View, metric: str, window: int = 5) -> pd.DataFrame:
    """The per-match line of one metric with its rolling mean and the rolling
 min-max corridor. One row per match, oldest first."""
    m = METRICS[metric]
    cur = view.matches
    if not len(cur):
        return pd.DataFrame(
            columns=["i", "value", "roll", "lo", "hi", "map", "date", "result", "score", "demo_id"]
        )
    if m["kind"] in ("duel_median", "duel_pct"):
        vals = view.duels.copy()
        if len(vals):
            if m["kind"] == "duel_median":
                vals["value"] = pd.to_numeric(vals[m["col"]], errors="coerce")
                vals = vals.dropna(subset=["value"])
                per = vals.groupby("demo_id", sort=False)["value"].median()
            else:
                col = (
                    vals[m["col"]] if m["col"] in vals.columns
                    else pd.Series(dtype="boolean", index=vals.index)
                )
                vals["value"] = col.astype("boolean").astype(float) * 100.0
                per = (
                    vals.groupby("demo_id", sort=False)["value"].mean()
                    if len(vals)
                    else pd.Series(dtype=float)
                )
            src = cur[cur["demo_id"].isin(per.index)].copy()
            src["value"] = src["demo_id"].map(per)
        else:
            src = cur.copy()
            src["value"] = np.nan
    elif m["kind"] == "list_median":
        src = cur.copy()
        raw = cur[m["col"]] if m["col"] in cur.columns else pd.Series(
            dtype=object, index=cur.index
        )
        src["value"] = [
            float(np.median([float(x) for x in one]))
            if isinstance(one, (list, tuple)) and len(one)
            else np.nan
            for one in raw
        ]
    else:
        src = cur.copy()
        if m["kind"] == "ratio":
            src["value"] = [
                _kd(k, d) for k, d in zip(src["kills"], src["deaths"], strict=True)
            ]
        elif m["kind"] == "rating":
            src["value"] = rating_rows(src)
        elif m["kind"] == "per_round":
            src["value"] = _col(src, m["num"]) / _col(src, "rounds").where(
                _col(src, "rounds") > 0, np.nan
            )
        elif m["kind"] == "pct":
            src["value"] = 100.0 * _col(src, m["num"]) / _col(src, m["den"]).where(
                _col(src, m["den"]) > 0, np.nan
            )
        else:
            src["value"] = _col(src, metric)
    w = max(1, int(window))
    roll = src["value"].rolling(w, min_periods=1).mean()
    lo = src["value"].rolling(w, min_periods=1).min()
    hi = src["value"].rolling(w, min_periods=1).max()
    return pd.DataFrame(
        {
            "i": range(1, len(src) + 1),
            "value": src["value"],
            "roll": roll,
            "lo": lo,
            "hi": hi,
            "map": src["map"],
            "date": pd.to_datetime(src["played_at"]).dt.date,
            "result": src["result"],
            "score": src["score"],
            "demo_id": src["demo_id"],
        }
    )


# ------------------------------------------------------------- breakdowns
def _rating(kills, died, rounds, mk1, mk2, mk3, mk4, mk5) -> float:
    """HLTV Rating 1.0: (kill rating + 0.7 x survival rating + multi-kill rating) / 2.7,
 each divided by the average player's value. NaN without rounds or round facts."""
    try:
        vals = [float(x) for x in (kills, died, rounds, mk1, mk2, mk3, mk4, mk5)]
    except (TypeError, ValueError):
        return np.nan
    if any(pd.isna(v) for v in vals) or vals[2] <= 0:
        return np.nan
    r = rating1(vals[0], vals[1], vals[2], vals[3:])
    return np.nan if r is None else r


_RATING_COLS = ("kills", "died_rounds", "rounds", "mk1", "mk2", "mk3", "mk4", "mk5")


def _rating_of(frame: pd.DataFrame) -> float:
    """Rating 1.0 over the summed counts of the matches that carry round facts."""
    if not len(frame) or "died_rounds" not in frame.columns:
        return np.nan
    ok = frame[list(_RATING_COLS)].apply(pd.to_numeric, errors="coerce").notna().all(axis=1)
    if not ok.any():
        return np.nan
    sub = frame[ok]
    return _rating(*(_sum(sub, c) for c in _RATING_COLS))


def rating_rows(frame: pd.DataFrame) -> list[float]:
    """Rating 1.0 of every row (a match, a side block)."""
    if not len(frame) or "died_rounds" not in frame.columns:
        return [np.nan] * len(frame)
    return [
        _rating(*vals)
        for vals in zip(*(frame[c] for c in _RATING_COLS), strict=True)
    ]


def _kd(kills: float, deaths: float) -> float:
    """K/D the way the app counts it (core.summary): deaths cap at 1, so a clean
 sheet is not division by zero; no kills and no deaths at all is no data."""
    if kills <= 0 and deaths <= 0:
        return np.nan
    return kills / max(1.0, deaths)


def _group_metrics(df: pd.DataFrame, by: str) -> pd.DataFrame:
    """The shared cells of every breakdown: n, K/D, HS% (of kills), opening win% and a
 few counts, aggregated over the group's duels."""
    if not len(df):
        return pd.DataFrame(
            columns=[by, "duels", "kills", "deaths", "kd", "hs_pct", "open_win_pct"]
        )
    g = df.assign(_k=df["res"] == "kill")
    g["_hs"] = g["_k"] & g["hs"].fillna(False).astype(bool)
    g["_op"] = g["op"].fillna(False).astype(bool)
    g["_ow"] = g["_op"] & g["_k"]
    agg = g.groupby(by, dropna=False).agg(
        duels=("res", "size"),
        kills=("_k", "sum"),
        hs_kills=("_hs", "sum"),
        open_attempts=("_op", "sum"),
        open_wins=("_ow", "sum"),
    )
    agg["deaths"] = agg["duels"] - agg["kills"]
    agg["kd"] = [
        _kd(k, d) for k, d in zip(agg["kills"], agg["deaths"], strict=True)
    ]
    agg["hs_pct"] = [
        100.0 * h / k if k else np.nan
        for h, k in zip(agg["hs_kills"], agg["kills"], strict=True)
    ]
    agg["open_win_pct"] = [
        100.0 * w / a if a else np.nan
        for w, a in zip(agg["open_wins"], agg["open_attempts"], strict=True)
    ]
    agg = agg.reset_index()
    agg[by] = agg[by].astype(str)
    return agg


def by_map(view: View) -> pd.DataFrame:
    """Per map: match count, the match-level aggregates and the per-match K/D series
 (the mini-trend cells of the table)."""
    cur = view.matches
    if not len(cur):
        return pd.DataFrame(
            columns=["map", "n", "kd", "adr", "hs_pct", "accuracy", "open_win_pct",
                     "win_rate", "rating", "kast", "round_win", "ct_round_win",
                     "t_round_win", "kd_series"]
        )
    rows = []
    for map_, g in cur.groupby("map", dropna=False):
        kills, deaths = _sum(g, "kills"), _sum(g, "deaths")
        shots, hits = _sum(g, "shots"), _sum(g, "hits")
        oa, ow = _sum(g, "open_attempts"), _sum(g, "open_wins")
        rows.append(
            {
                "map": str(map_),
                "n": int(len(g)),
                "kd": _kd(kills, deaths),
                "adr": _wmean(g, "adr", "rounds"),
                "hs_pct": 100.0 * _sum(g, "hs_kills") / kills if kills else np.nan,
                "accuracy": 100.0 * hits / shots if shots else np.nan,
                "open_win_pct": 100.0 * ow / oa if oa else np.nan,
                "win_rate": 100.0 * _sum(g, "wins") / len(g),
                "rating": _rating_of(g),
                "kast": _share(g, "kast_rounds", "rounds", 100.0),
                "round_win": _share(g, "rounds_won", "rounds", 100.0),
                "ct_round_win": _share(g, "ct_rounds_won", "ct_rounds", 100.0),
                "t_round_win": _share(g, "t_rounds_won", "t_rounds", 100.0),
                "kd_series": [
                    None if pd.isna(v) else round(float(v), 3)
                    for v in (
                        [None if pd.isna(x) else x for x in
                         (_kd(k, d) for k, d in zip(g["kills"], g["deaths"], strict=True))]
                    )
                ],
            }
        )
    out = pd.DataFrame(rows)
    return out.sort_values("n", ascending=False).reset_index(drop=True)


def by_side(view: View) -> pd.DataFrame:
    """Per side (CT / T): the side blocks of the selected matches - the split the side
 FILTER would hide (it always shows both sides)."""
    base = view.base
    if not len(base):
        return pd.DataFrame(
            columns=["side", "n", "rounds", "kills", "deaths", "kd", "adr",
                     "hs_pct", "open_win_pct", "accuracy", "rating", "kast",
                     "round_win", "clutch_att", "clutch_won", "cs_pct"]
        )
    rows = []
    for side in _SIDES:
        p = f"{side.lower()}_"
        rounds = _sum(base, f"{p}rounds")
        kills, deaths = _sum(base, f"{p}kills"), _sum(base, f"{p}deaths")
        shots, hits = _sum(base, f"{p}shots"), _sum(base, f"{p}hits")
        hs = _sum(base, f"{p}hs_kills")
        oa, ow = _sum(base, f"{p}open_attempts"), _sum(base, f"{p}open_wins")
        n = int(
            (base[[f"{p}rounds", f"{p}kills", f"{p}deaths", f"{p}shots"]] > 0).any(axis=1).sum()
        )
        blk = pd.DataFrame(
            {c: base[f"{p}{c}"] for c in _MATCH_COLS if f"{p}{c}" in base.columns}
        )
        rows.append(
            {
                "side": side,
                "n": n,
                "rounds": rounds,
                "kills": kills,
                "deaths": deaths,
                "kd": _kd(kills, deaths),
                "adr": _wmean(base, f"{p}adr", f"{p}rounds"),
                "hs_pct": 100.0 * hs / kills if kills else np.nan,
                "open_win_pct": 100.0 * ow / oa if oa else np.nan,
                "accuracy": 100.0 * hits / shots if shots else np.nan,
                "rating": _rating_of(blk),
                "kast": _share(blk, "kast_rounds", "rounds", 100.0),
                "round_win": _share(blk, "rounds_won", "rounds", 100.0),
                "clutch_att": _sum(blk, "clutch_att"),
                "clutch_won": _sum(blk, "clutch_won"),
                "cs_pct": _share(blk, "still_shots", "speed_shots", 100.0),
            }
        )
    return pd.DataFrame(rows)


# ------------------------------------------------------- round-level blocks
def clutches(view: View) -> pd.DataFrame:
    """1v1..1v5 of the view: attempts, wins and the win share per enemy count."""
    rows = []
    for x in _CLUTCH_X:
        att, won = _sum(view.matches, f"c{x}_att"), _sum(view.matches, f"c{x}_won")
        rows.append(
            {"x": x, "att": int(att), "won": int(won),
             "pct": 100.0 * won / att if att else np.nan}
        )
    return pd.DataFrame(rows)


def multikills(view: View) -> dict:
    """The rounds with 1-5 enemy kills over the view, and the rounds played."""
    return {
        "rounds": int(_sum(view.matches, "rounds")),
        "k": {n: int(_sum(view.matches, f"mk{n}")) for n in range(1, 6)},
    }


def _streaks(results: list) -> tuple[tuple[str, int] | None, int]:
    """(the current streak (result, length) at the end of the list, the longest win
 streak anywhere in it); ties break a streak, unknown results are skipped."""
    known = [r for r in results if r in ("win", "loss", "tie")]
    cur = None
    if known:
        last, n = known[-1], 0
        for r in reversed(known):
            if r != last:
                break
            n += 1
        cur = (last, n)
    best = run = 0
    for r in known:
        run = run + 1 if r == "win" else 0
        best = max(best, run)
    return cur, best


def form(view: View, n: int = 10) -> dict:
    """The recent form: the last n results (oldest first, with map / score / demo id),
 the W-L-T counts of the view, the current streak and the longest win streak."""
    m = view.matches
    if not len(m):
        return {"last": [], "w": 0, "l": 0, "t": 0, "streak": None, "best_streak": 0}
    res = [r if isinstance(r, str) else None for r in m["result"]]
    cur, best = _streaks(res)
    tail = m.iloc[-n:]
    return {
        "last": [
            {"result": r if isinstance(r, str) else None, "map": mp, "score": sc,
             "demo_id": did}
            for r, mp, sc, did in zip(
                tail["result"], tail["map"], tail["score"], tail["demo_id"], strict=True
            )
        ],
        "w": res.count("win"),
        "l": res.count("loss"),
        "t": res.count("tie"),
        "streak": cur,
        "best_streak": best,
    }


_RECORDS = (
    # (record id, value column, "high"/"low")
    ("rating", "rating", "high"),
    ("kills", "kills", "high"),
    ("adr", "adr", "high"),
    ("kast", "kast", "high"),
    ("hs_pct", "hs_pct", "high"),
)


def records(view: View) -> list[dict]:
    """Personal bests inside the view: the single match with the highest rating,
 kills, ADR, KAST and HS% (HS% needs 5+ kills), each with where and when."""
    m = view.matches
    if not len(m):
        return []
    frame = m.assign(
        rating=rating_rows(m),
        kast=100.0 * _col(m, "kast_rounds") / _col(m, "rounds").where(
            _col(m, "rounds") > 0, np.nan
        ),
    )
    out = []
    for rid, col, _best in _RECORDS:
        vals = _col(frame, col)
        if rid == "hs_pct":
            vals = vals.where(_col(frame, "kills") >= 5)
        if not vals.notna().any():
            continue
        i = vals.idxmax()
        r = frame.loc[i]
        out.append(
            {
                "id": rid, "value": float(vals[i]), "map": r["map"],
                "played_at": r["played_at"], "score": r["score"],
                "demo_id": r["demo_id"],
            }
        )
    _cur, best = _streaks([x if isinstance(x, str) else None for x in m["result"]])
    if best:
        out.append({"id": "win_streak", "value": float(best), "map": None,
                    "played_at": None, "score": None, "demo_id": None})
    return out


def by_weapon(view: View) -> pd.DataFrame:
    """Per weapon. The counts (duels, kills, deaths, K/D, HS%) come from the cached
 per-weapon blocks (weapons frame) when no side filter applies - so a weapon I only
 fired, without a duel, still shows; under a side pick the duels frame supplies
 everything (it carries my side). "Fired first" and the opening-win share are always
 duel-based."""
    duel = view.duels
    if len(duel):
        d = duel.copy()
        d["_k"] = d["res"] == "kill"
        d["_f"] = d["first"] == "me"
        d["_hs"] = d["_k"] & d["hs"].fillna(False).astype(bool)
        d["_op"] = d["op"].fillna(False).astype(bool)
        g = d.groupby("w").agg(
            duels=("res", "size"), kills=("_k", "sum"), hs_kills=("_hs", "sum"),
            open_attempts=("_op", "sum"), firsts=("_f", "sum"),
        )
        g["open_wins"] = (
            d[d["_op"]].groupby("w")["_k"].sum().reindex(g.index).fillna(0)
        )
        base = pd.DataFrame(
            {
                "weapon": g.index.astype(str),
                "duels": g["duels"].to_numpy(),
                "kills": g["kills"].to_numpy(),
                "hs_kills": g["hs_kills"].to_numpy(),
                "open_attempts": g["open_attempts"].to_numpy(),
                "open_wins": g["open_wins"].to_numpy(),
                "firsts": g["firsts"].to_numpy(),
            }
        )
    else:
        base = pd.DataFrame(
            columns=["weapon", "duels", "kills", "hs_kills", "open_attempts",
                     "open_wins", "firsts"]
        )

    def _finish(frame: pd.DataFrame) -> pd.DataFrame:
        frame = frame.copy()
        frame["deaths"] = frame["duels"] - frame["kills"]
        frame["kd"] = [
            _kd(k, dd) for k, dd in zip(frame["kills"], frame["deaths"], strict=True)
        ]
        frame["hs_pct"] = [
            100.0 * h / k if k else np.nan
            for h, k in zip(frame["hs_kills"], frame["kills"], strict=True)
        ]
        frame["open_win_pct"] = [
            100.0 * w / a if a else np.nan
            for w, a in zip(frame["open_wins"], frame["open_attempts"], strict=True)
        ]
        frame["first_pct"] = [
            100.0 * f / n if n else np.nan
            for f, n in zip(frame["firsts"], frame["duels"], strict=True)
        ]
        return frame

    if view.side == "All" and len(view.weapons):
        ws = (
            view.weapons.groupby("w")
            .agg(
                shots=("shots", "sum"), hits=("hits", "sum"), kills=("kills", "sum"),
                deaths=("deaths", "sum"), hs_kills=("hs_kills", "sum"),
            )
            .reset_index()
        )
        ws = ws.rename(columns={"w": "weapon"})
        ws["weapon"] = ws["weapon"].astype(str)
        ws["duels"] = ws["kills"] + ws["deaths"]
        duel_only = base[
            ["weapon", "hs_kills", "open_attempts", "open_wins", "firsts"]
        ]
        ws = ws.drop(columns=["hs_kills"], errors="ignore")
        out = ws.merge(duel_only, on="weapon", how="outer")
        out["hs_kills"] = out["hs_kills"].fillna(0)
        for c in ("open_attempts", "open_wins", "firsts"):
            out[c] = out[c].fillna(0)
        out = _finish(out)
        shots = pd.to_numeric(out["shots"], errors="coerce")
        hits = pd.to_numeric(out["hits"], errors="coerce")
        out["accuracy"] = [
            100.0 * h / s if pd.notna(s) and s else np.nan
            for h, s in zip(hits, shots, strict=False)
        ]
    else:
        out = _finish(base)
        out["shots"] = np.nan
        out["accuracy"] = np.nan
    if not len(out):
        return out
    for c in ("duels", "kills", "deaths"):
        out[c] = pd.to_numeric(out[c], errors="coerce").fillna(0)
    return out.sort_values("duels", ascending=False).reset_index(drop=True)


def by_band(view: View) -> pd.DataFrame:
    """Per distance band (the match-view cut: close < 500, mid 500-1500, long 1500+,
 game units): the duel-based cells plus the median aim error and duel time."""
    cols = ["band", "duels", "kd", "hs_pct", "open_win_pct", "err_med", "dur_med"]
    duel = view.duels
    if not len(duel):
        return pd.DataFrame(columns=cols)
    d = duel.copy()
    dist = d["d"]
    band = pd.Series(pd.NA, index=d.index, dtype="object")
    for name, lo, hi in BANDS:
        mask = (dist >= lo) & (dist < hi)
        band[mask] = name
    d["band"] = band
    d = d[d["band"].notna()]
    if not len(d):
        return pd.DataFrame(columns=cols)
    g = _group_metrics(d, "band")
    out = pd.DataFrame({"band": g["band"], "duels": g["duels"], "kd": g["kd"],
                        "hs_pct": g["hs_pct"], "open_win_pct": g["open_win_pct"]})
    out["err_med"] = [
        _median(d[d["band"] == name], "err") for name in out["band"]
    ]
    out["dur_med"] = [
        _median(d[d["band"] == name], "dur") for name in out["band"]
    ]
    order = {name: i for i, (name, _lo, _hi) in enumerate(BANDS)}
    out["_o"] = out["band"].map(order)
    return out.sort_values("_o").drop(columns="_o").reset_index(drop=True)


def by_duel_type(view: View) -> pd.DataFrame:
    """Opening duels against the rest, plus the trade counts of the selected matches
 (a `trades` row: `traded` holds the deaths teammates avenged)."""
    duel = view.duels
    if len(duel):
        d = duel.copy()
        d["type"] = np.where(
            d["op"].fillna(False).astype(bool), "opening", "other"
        )
        g = _group_metrics(d, "type")
        out = pd.DataFrame(
            {
                "type": g["type"],
                "duels": g["duels"],
                "kd": g["kd"],
                "hs_pct": g["hs_pct"],
                "open_win_pct": g["open_win_pct"],
                "traded": np.nan,
            }
        )
    else:
        out = pd.DataFrame(
            [
                {"type": tp, "duels": 0, "kd": np.nan, "hs_pct": np.nan,
                 "open_win_pct": np.nan, "traded": np.nan}
                for tp in ("opening", "other")
            ]
        )
    for tp in ("opening", "other"):
        if tp not in set(out["type"]):
            out = pd.concat(
                [out, pd.DataFrame([{"type": tp, "duels": 0, "kd": np.nan,
                                     "hs_pct": np.nan, "open_win_pct": np.nan,
                                     "traded": np.nan}])],
                ignore_index=True,
            )
    order = {"opening": 0, "other": 1}
    out["_o"] = out["type"].map(order)
    out = out.sort_values("_o").drop(columns="_o").reset_index(drop=True)
    trades = {
        "type": "trades",
        "duels": int(_sum(view.matches, "trade_kills")),
        "kd": np.nan,
        "hs_pct": np.nan,
        "open_win_pct": np.nan,
        "traded": int(_sum(view.matches, "traded_deaths")),
    }
    return pd.concat([out, pd.DataFrame([trades])], ignore_index=True)


# ---------------------------------------------------------- distributions
def distribution(view: View, col: str) -> dict:
    """One duel-level metric's distribution: the values plus mean / median / p25 / p75.
 Only aggregates and points - the page never sees raw ticks."""
    s = _col(view.duels, col).dropna()
    if not len(s):
        return {"n": 0, "values": [], "mean": np.nan, "median": np.nan,
                "p25": np.nan, "p75": np.nan, "col": col}
    return {
        "n": int(len(s)),
        "values": [float(v) for v in s],
        "mean": float(s.mean()),
        "median": float(s.median()),
        "p25": float(s.quantile(0.25)),
        "p75": float(s.quantile(0.75)),
        "col": col,
    }


# ---------------------------------------------------------------- insights
def _trend_insights(s: dict) -> list[dict]:
    """The window comparisons: every summary metric with a previous window, scored by
 |change| x sample size. Below MIN_WINDOW_MATCHES on either side: a grey note."""
    out = []
    n, np_ = s["n"], s["n_prev"]
    for mid in ("rating", "kd", "adr", "kast", "hs_pct", "accuracy", "open_win_pct",
                "first_acc", "cs_pct", "aim_err", "duration"):
        m = METRICS[mid]
        cur, prev = s["cur"].get(mid), s["prev"].get(mid)
        if cur is None or prev is None or pd.isna(cur) or pd.isna(prev):
            continue
        delta = float(cur) - float(prev)
        if abs(delta) < 1e-9:
            continue
        is_pct = m["unit"] == "%"
        mag = abs(delta) if is_pct else abs(delta) / max(abs(float(prev)), 1e-9) * 10.0
        if m["best"] == "low":
            mag *= 0.8
        out.append(
            {
                "key": "dash_ins_trend",
                "kw": {
                    "metric": mid, "cur": float(cur), "prev": float(prev),
                    "delta": delta, "n": n, "n_prev": np_,
                },
                "score": mag * min(n, np_ or n),
                "low": min(n, np_ or n) < MIN_WINDOW_MATCHES,
                "hint": (
                    "dhint_trend_good" if (delta > 0) == (m["best"] == "high")
                    else "dhint_trend_bad"
                ),
                "hint_kw": {"metric": mid},
                "good": (delta > 0) if m["best"] == "high" else (delta < 0),
                "kind": "trend",
            }
        )
    return out


def _breakdown_insights(view: View) -> list[dict]:
    """Standouts: map / map-side openings / weapon / distance band, best and worst,
 with their n. A group under its threshold becomes a grey note, not a verdict."""
    out = []
    maps = by_map(view)
    for _, r in maps.iterrows():
        low = int(r["n"]) < MIN_N_MATCHES
        out.append(
            {
                "key": "dash_ins_map",
                "kw": {"map": r["map"], "kd": r["kd"], "n": int(r["n"])},
                "score": abs(r["kd"] - 1.0) * 4 * int(r["n"]) if pd.notna(r["kd"]) else 0.0,
                "low": low,
                "hint": (
                    "dhint_map_good"
                    if pd.notna(r["kd"]) and r["kd"] >= 1.0
                    else "dhint_map_bad"
                ),
                "hint_kw": {},
                "kind": "map",
                "good": pd.notna(r["kd"]) and r["kd"] >= 1.0,
            }
        )
    if len(view.duels):
        op = view.duels[view.duels["op"].fillna(False).astype(bool)]
        if len(op):
            g = op.assign(_k=op["res"] == "kill").groupby(["map", "s"]).agg(
                attempts=("res", "size"), wins=("_k", "sum")
            )
            for (map_, side), r in g.iterrows():
                if not int(r["attempts"]):
                    continue
                rate = 100.0 * r["wins"] / r["attempts"]
                out.append(
                    {
                        "key": "dash_ins_map_open",
                        "kw": {
                            "map": map_, "side": side, "rate": rate,
                            "n": int(r["attempts"]),
                        },
                        "score": abs(rate - 50.0) / 10.0 * min(int(r["attempts"]), 40),
                        "low": int(r["attempts"]) < MIN_N_DUELS,
                        "hint": (
                            "dhint_map_open_good" if rate >= 50.0 else "dhint_map_open_bad"
                        ),
                        "hint_kw": {},
                        "kind": "map_open",
                        "good": rate >= 50.0,
                    }
                )
    weapons = by_weapon(view)
    for _, r in weapons.iterrows():
        low = int(r["duels"]) < MIN_N_DUELS
        out.append(
            {
                "key": "dash_ins_weapon",
                "kw": {"weapon": r["weapon"], "kd": r["kd"], "n": int(r["duels"])},
                "score": abs(r["kd"] - 1.0) * 4 * int(r["duels"]) if pd.notna(r["kd"]) else 0.0,
                "low": low,
                "hint": (
                    "dhint_weapon_good"
                    if pd.notna(r["kd"]) and r["kd"] >= 1.0
                    else "dhint_weapon_bad"
                ),
                "hint_kw": {},
                "kind": "weapon",
                "good": pd.notna(r["kd"]) and r["kd"] >= 1.0,
            }
        )
    bands = by_band(view)
    for _, r in bands.iterrows():
        low = int(r["duels"]) < MIN_N_DUELS
        out.append(
            {
                "key": "dash_ins_band",
                "kw": {"band": r["band"], "kd": r["kd"], "n": int(r["duels"])},
                "score": abs(r["kd"] - 1.0) * 4 * int(r["duels"]) if pd.notna(r["kd"]) else 0.0,
                "low": low,
                "hint": (
                    "dhint_band_good"
                    if pd.notna(r["kd"]) and r["kd"] >= 1.0
                    else "dhint_band_bad"
                ),
                "hint_kw": {},
                "kind": "band",
                "good": pd.notna(r["kd"]) and r["kd"] >= 1.0,
            }
        )
    return out


def insights(view: View, s: dict) -> list[dict]:
    """3-5 short data findings, sorted by importance (|change| x sample size), each
 with its n, a "what to train" hint, and a greyed not-enough-data state instead of
 a verdict under the thresholds."""
    cands = _trend_insights(s) + _breakdown_insights(view)
    if not cands:
        return []
    verdicts = sorted(
        (c for c in cands if not c["low"] and c["score"] > 0), key=lambda c: -c["score"]
    )
    seen, top = set(), []
    for c in verdicts:
        if c["kind"] in seen:
            continue
        seen.add(c["kind"])
        top.append(c)
    grey_seen, greys = set(), []
    for c in sorted((c for c in cands if c["low"]), key=lambda c: -c["score"]):
        if c["kind"] in grey_seen:
            continue
        grey_seen.add(c["kind"])
        greys.append(c)
    return top[:5] + greys[:2]


def _pair(frame: pd.DataFrame, label_col: str, n_col: str, min_n: int) -> tuple:
    """(best, worst) of a breakdown, None when nothing clears its threshold or there
 is only one candidate (one map is neither best nor worst)."""
    ok = frame[frame[n_col] >= min_n] if len(frame) else frame
    if not len(ok):
        return (None, None)
    ok = ok.dropna(subset=["kd"])
    if not len(ok):
        return (None, None)

    def _cell(r):
        return {"label": str(r[label_col]), "value": float(r["kd"]), "n": int(r[n_col])}

    best = ok.loc[ok["kd"].idxmax()]
    worst = ok.loc[ok["kd"].idxmin()]
    if best[label_col] == worst[label_col]:
        return (_cell(best), None)
    return (_cell(best), _cell(worst))


def best_worst(view: View) -> dict:
    """The two compact columns: best and worst of map / side / weapon, each with n
 (None when nothing clears its threshold)."""
    return {
        "map": _pair(by_map(view), "map", "n", MIN_N_MATCHES),
        "side": _pair(by_side(view), "side", "n", MIN_N_MATCHES),
        "weapon": _pair(by_weapon(view), "weapon", "duels", MIN_N_DUELS),
    }
