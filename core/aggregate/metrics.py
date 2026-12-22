"""Metric values over a frame: the summary, the deltas and Rating 1.0."""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.roundstats import rating1
from .registry import METRICS, MIN_WINDOW_MATCHES
from .view import View, _kd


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
