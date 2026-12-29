"""The filter bar's choices applied to the frames, plus the previous window."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date

import numpy as np
import pandas as pd

from .registry import BANDS, _SIDES
from .frames import Frames, _MATCH_COLS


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
        mask = pd.Series(True, index=out.index)
        if date_from is not None:
            mask &= days >= date_from
        if date_to is not None:
            mask &= days <= date_to
        out = out[mask]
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


def _kd(kills: float, deaths: float) -> float:
    """K/D the way the app counts it (core.summary): deaths cap at 1, so a clean
 sheet is not division by zero; no kills and no deaths at all is no data."""
    if kills <= 0 and deaths <= 0:
        return np.nan
    return kills / max(1.0, deaths)


def newest_per_map(frames: Frames, last_n: int, kinds: tuple[str, ...] = ()) -> Frames:
    """The frames cut to the last `last_n` matches of every map (of the picked modes), so
    a map is not judged by the one game that happens to be among the newest overall."""
    matches = frames.matches
    if kinds and len(matches):
        matches = matches[matches["kind"].isin(kinds)]
    if len(matches):
        matches = matches.sort_values("played_at", kind="stable")
        matches = matches.groupby("map", sort=False, dropna=False).tail(last_n)
    return replace(frames, matches=matches.reset_index(drop=True))
