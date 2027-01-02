"""Splits by map, weapon, distance band and duel type, and distributions."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .registry import BANDS
from .view import View, _kd
from .metrics import _col, _median, _rating_of, _share, _sum, _wmean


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


def _total(frame: pd.DataFrame, name: str) -> float:
    """Sum of a count column; NaN when no match of the group knows it."""
    return float(frame[name].sum(min_count=1)) if name in frame.columns else np.nan


def _map_totals(g: pd.DataFrame) -> dict:
    """The raw counts behind the map cards."""
    names = ("kills", "deaths", "mk2", "mk3", "mk4", "mk5")
    attempts, won = _sum(g, "open_attempts"), _sum(g, "open_wins")
    return {
        **{name: _total(g, name) for name in names},
        **{key: int((g["result"] == value).sum()) for key, value in (("wins_n", "win"), ("ties_n", "tie"), ("losses_n", "loss"))},
        "first_kills": won,
        "first_deaths": attempts - won,
    }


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
                **_map_totals(g),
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


_DUEL_COUNTS = ["weapon", "duels", "kills", "hs_kills", "open_attempts", "open_wins", "firsts"]


def _weapon_duels(duels: pd.DataFrame) -> pd.DataFrame:
    """The per-weapon counts of the duel rows."""
    if not len(duels):
        return pd.DataFrame(columns=_DUEL_COUNTS)
    d = duels.copy()
    d["_k"] = d["res"] == "kill"
    d["_f"] = d["first"] == "me"
    d["_hs"] = d["_k"] & d["hs"].fillna(False).astype(bool)
    d["_op"] = d["op"].fillna(False).astype(bool)
    g = d.groupby("w").agg(
        duels=("res", "size"), kills=("_k", "sum"), hs_kills=("_hs", "sum"),
        open_attempts=("_op", "sum"), firsts=("_f", "sum"),
    )
    g["open_wins"] = d[d["_op"]].groupby("w")["_k"].sum().reindex(g.index).fillna(0)
    return pd.DataFrame(
        {"weapon": g.index.astype(str), **{c: g[c].to_numpy() for c in _DUEL_COUNTS[1:]}}
    )


def _pct_of(part: pd.Series, whole: pd.Series) -> list[float]:
    """Row-wise percentage; NaN where the whole is zero."""
    return [100.0 * p / w if w else np.nan for p, w in zip(part, whole, strict=True)]


def _weapon_rates(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame["deaths"] = frame["duels"] - frame["kills"]
    frame["kd"] = [_kd(k, dd) for k, dd in zip(frame["kills"], frame["deaths"], strict=True)]
    frame["hs_pct"] = _pct_of(frame["hs_kills"], frame["kills"])
    frame["open_win_pct"] = _pct_of(frame["open_wins"], frame["open_attempts"])
    frame["first_pct"] = _pct_of(frame["firsts"], frame["duels"])
    return frame


def _with_weapon_blocks(weapons: pd.DataFrame, base: pd.DataFrame) -> pd.DataFrame:
    """Counts from the cached per-weapon blocks, the duel-only ones from the duels."""
    ws = (
        weapons.groupby("w")
        .agg(
            shots=("shots", "sum"), hits=("hits", "sum"), kills=("kills", "sum"),
            deaths=("deaths", "sum"), hs_kills=("hs_kills", "sum"),
        )
        .reset_index()
        .rename(columns={"w": "weapon"})
    )
    ws["weapon"] = ws["weapon"].astype(str)
    ws["duels"] = ws["kills"] + ws["deaths"]
    duel_only = base[["weapon", "hs_kills", "open_attempts", "open_wins", "firsts"]]
    out = ws.drop(columns=["hs_kills"], errors="ignore").merge(duel_only, on="weapon", how="outer")
    for c in ("hs_kills", "open_attempts", "open_wins", "firsts"):
        out[c] = out[c].fillna(0)
    out = _weapon_rates(out)
    shots = pd.to_numeric(out["shots"], errors="coerce")
    hits = pd.to_numeric(out["hits"], errors="coerce")
    out["accuracy"] = [
        100.0 * h / s if pd.notna(s) and s else np.nan
        for h, s in zip(hits, shots, strict=False)
    ]
    return out


def by_weapon(view: View) -> pd.DataFrame:
    """Per weapon. The counts (duels, kills, deaths, K/D, HS%) come from the cached
    per-weapon blocks (weapons frame) when no side filter applies - so a weapon I only
    fired, without a duel, still shows; under a side pick the duels frame supplies
    everything (it carries my side). "Fired first" and the opening-win share are always
    duel-based."""
    base = _weapon_duels(view.duels)
    if view.side == "All" and len(view.weapons):
        out = _with_weapon_blocks(view.weapons, base)
    else:
        out = _weapon_rates(base)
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
