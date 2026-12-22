"""Per-match series with a rolling mean."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .registry import METRICS
from .view import View, _kd
from .metrics import _col, rating_rows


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
