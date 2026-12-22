"""Trend and breakdown insight families (ranked by core.dashagg)."""

from __future__ import annotations

import pandas as pd

from .registry import METRICS, MIN_N_DUELS, MIN_N_MATCHES, MIN_WINDOW_MATCHES
from .view import View
from .breakdowns import by_band, by_map, by_weapon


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
