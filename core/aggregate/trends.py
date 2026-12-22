"""Per-match series with a rolling mean."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .registry import METRICS
from .view import View, _kd
from .metrics import _col, rating_rows


_COLUMNS = ["i", "value", "roll", "lo", "hi", "map", "date", "result", "score", "demo_id"]


def _duel_values(view: View, m: dict) -> pd.DataFrame:
    """Matches with the median / share of a duel column; only those that have one."""
    vals = view.duels.copy()
    if not len(vals):
        src = view.matches.copy()
        src["value"] = np.nan
        return src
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
        per = vals.groupby("demo_id", sort=False)["value"].mean()
    src = view.matches[view.matches["demo_id"].isin(per.index)].copy()
    src["value"] = src["demo_id"].map(per)
    return src


def _list_medians(matches: pd.DataFrame, col: str) -> list[float]:
    raw = matches[col] if col in matches.columns else pd.Series(dtype=object, index=matches.index)
    return [
        float(np.median([float(x) for x in one]))
        if isinstance(one, (list, tuple)) and len(one)
        else np.nan
        for one in raw
    ]


def _over(src: pd.DataFrame, num: str, den: str) -> pd.Series:
    """Column / column, NaN where the denominator is not positive."""
    whole = _col(src, den)
    return _col(src, num) / whole.where(whole > 0, np.nan)


# kind -> (matches, metric id, metric spec) -> the value of every match
_MATCH_VALUES = {
    "list_median": lambda src, mid, m: _list_medians(src, m["col"]),
    "ratio": lambda src, mid, m: [
        _kd(k, d) for k, d in zip(src["kills"], src["deaths"], strict=True)
    ],
    "rating": lambda src, mid, m: rating_rows(src),
    "per_round": lambda src, mid, m: _over(src, m["num"], "rounds"),
    # not 100 * _over(): the order of the float operations is kept
    "pct": lambda src, mid, m: (
        100.0 * _col(src, m["num"]) / _col(src, m["den"]).where(_col(src, m["den"]) > 0, np.nan)
    ),
}


def _series(view: View, metric: str) -> pd.DataFrame:
    """The matches with the metric in a "value" column."""
    m = METRICS[metric]
    if m["kind"] in ("duel_median", "duel_pct"):
        return _duel_values(view, m)
    src = view.matches.copy()
    value_of = _MATCH_VALUES.get(m["kind"], lambda frame, mid, _: _col(frame, mid))
    src["value"] = value_of(src, metric, m)
    return src


def trend(view: View, metric: str, window: int = 5) -> pd.DataFrame:
    """The per-match line of one metric with its rolling mean and the rolling
    min-max corridor. One row per match, oldest first."""
    if not len(view.matches):
        return pd.DataFrame(columns=_COLUMNS)
    src = _series(view, metric)
    rolling = src["value"].rolling(max(1, int(window)), min_periods=1)
    return pd.DataFrame(
        {
            "i": range(1, len(src) + 1),
            "value": src["value"],
            "roll": rolling.mean(),
            "lo": rolling.min(),
            "hi": rolling.max(),
            "map": src["map"],
            "date": pd.to_datetime(src["played_at"]).dt.date,
            "result": src["result"],
            "score": src["score"],
            "demo_id": src["demo_id"],
        }
    )
