"""The 0-100 composite scores and the radar profile."""

from __future__ import annotations

import numpy as np
import pandas as pd

import core.aggregate as agg
from .benchmarks import bench_of, normalise
from .grenades import utility_blocks


def _one_score(bench: dict, key: str, value: float) -> float:
    bands, best = bench_of(bench, key)
    return normalise(value, bands, best)


def _mean(parts: dict, weights: dict) -> tuple[float, list]:
    """Weighted mean of the part scores: a part without data drops out and
 its weight with it; NaN only when nothing has data. Shared by scores()
 and prev_scores(), so it lives at module level."""
    rows = []
    num = den = 0.0
    for k, v in parts.items():
        if v is None or pd.isna(v):
            continue
        num += float(v) * weights.get(k, 0.0)
        den += weights.get(k, 0.0)
        rows.append({"part": k, "value": float(v), "weight": weights.get(k, 0.0)})
    return (num / den if den else np.nan), rows


_AIM_PARTS = (  # part, benchmark, metric, weight
    ("aim_err", "aim_err_deg", "aim_err", 0.25),
    ("onhead", "onhead_pct", "onhead", 0.20),
    ("first_acc", "first_acc_pct", "first_acc", 0.25),
    ("accuracy", "accuracy_pct", "accuracy", 0.15),
    ("cs", "cs_pct", "cs_pct", 0.15),
)


_IMPACT_PARTS = (
    ("open", "open_wr_pct", "open_win_pct", 0.30),
    ("traded", "traded_pct", "traded_pct", 0.25),
    ("kast", "kast_pct", "kast", 0.30),
    ("clutch", "clutch_pct", "clutch_pct", 0.15),
)


def _weighted(spec, values: dict, bench: dict):
    parts = {part: _one_score(bench, key, values.get(metric)) for part, key, metric, _ in spec}
    return _mean(parts, {part: weight for part, _, _, weight in spec})


def _composites(values: dict, u: dict, bench: dict) -> dict:
    """The composite scores of one window: the current one and the previous one
    of the deltas go through the same parts and weights."""
    aim, aim_rows = _weighted(_AIM_PARTS, values, bench)
    quality, quality_rows = _mean(
        {
            "per_flash": _one_score(bench, "enemies_per_flash", u["per_flash"]),
            "per_enemy": _one_score(bench, "blind_s_per_flash", u["per_enemy"]),
            "team_flashed": _one_score(
                bench, "team_flashed_per_match",
                (u["team_flashed"] / u["n"]) if u["n"] else np.nan,
            ),
            "unused": _one_score(bench, "unused_value_per_death", u["unused_per_death"]),
        },
        {"per_flash": 0.35, "per_enemy": 0.20, "team_flashed": 0.20, "unused": 0.25},
    )
    quantity = _one_score(bench, "nades_per_round", u["per_round"])
    utility = (
        0.6 * quality + 0.4 * quantity
        if pd.notna(quality) and pd.notna(quantity)
        else (quality if pd.notna(quality) else quantity)
    )
    impact, impact_rows = _weighted(_IMPACT_PARTS, values, bench)
    return {
        "aim": aim, "aim_parts": aim_rows,
        "utility": utility, "utility_quality": quality,
        "utility_quantity": quantity, "utility_parts": quality_rows,
        "impact": impact, "impact_parts": impact_rows,
    }


def scores(view, s: dict, bench: dict) -> dict:
    """The three composite 0-100 scores and their contributions:
    Aim (aim error, on-head, first-shot accuracy, accuracy, counter-strafe),
    Utility (quality and quantity separately, then combined) and Impact
    (opening WR, traded deaths, KAST, clutches). A score whose data is missing
    stays NaN - the page hides it, never guesses."""
    cur = s["cur"]
    return {
        **_composites(cur, utility_blocks(view), bench),
        "prev": prev_scores(view, bench),
        "risky": _one_score(bench, "risky_pct", risky_pct(view)),
        "settle": _one_score(bench, "settle_ms", cur.get("settle")),
    }


def prev_scores(view, bench: dict) -> dict:
    """The same three composites over the DELTA comparison window's previous
    side (agg.delta_windows - the same window the tile deltas use), so a score
    card's delta is consistent with the KPI grid's. NaN without one."""
    from core.aggregate import delta_windows, metric_value

    dw = delta_windows(view)
    if dw is None:
        return {}
    m, dd = dw["prev"], dw["prev_duels"]
    if not len(m):
        return {}
    block = {mid: metric_value(m, dd, mid) for mid in agg.METRICS}
    got = _composites(block, utility_blocks(_MiniView(m)), bench)
    return {key: got[key] for key in ("aim", "utility", "impact")}


def risky_pct(view) -> float:
    """The pooled risky share of MY first shots (the cache flags those)."""
    d = view.duels
    if not len(d) or "rk" not in d.columns:
        return np.nan
    e = d[d["rk"].notna()]
    return 100.0 * e["rk"].astype(bool).mean() if len(e) else np.nan


def radar_profile(view, s: dict, bench: dict) -> dict:
    """The 6-axis profile (Aim / Utility / Opening / Trades / Clutch /
 Movement), 0-100, of the current window and the one right before it."""
    from core.aggregate import metric_value

    def _vals(matches, duels) -> dict:
        if not len(matches):
            return {}
        block = {mid: metric_value(matches, duels, mid) for mid in agg.METRICS}
        mini = _MiniView(matches)
        return {
            "aim": _one_score(bench, "aim_err_deg", block.get("aim_err")),
            "utility": _one_score(
                bench, "enemies_per_flash", utility_blocks(mini)["per_flash"]
            ),
            "opening": _one_score(bench, "open_wr_pct", block.get("open_win_pct")),
            "trades": _one_score(bench, "traded_pct", block.get("traded_pct")),
            "clutch": _one_score(bench, "clutch_pct", block.get("clutch_pct")),
            "movement": _one_score(bench, "cs_pct", block.get("cs_pct")),
        }

    return {
        "cur": _vals(view.matches, view.duels),
        "prev": _vals(view.previous, view.duels_prev),
    }


class _MiniView:
    """Just the matches (the utility axes of the radar read nothing else)."""

    def __init__(self, matches):
        self.matches = matches
        self.weapons = pd.DataFrame()
