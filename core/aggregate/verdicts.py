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


def _card(kind: str, kw: dict, score: float, *, low: bool, good) -> dict:
    return {
        "key": f"dash_ins_{kind}",
        "kw": kw,
        "score": score,
        "low": low,
        "hint": f"dhint_{kind}_{'good' if good else 'bad'}",
        "hint_kw": {},
        "kind": kind,
        "good": good,
    }


def _kd_cards(kind: str, frame: pd.DataFrame, label: str, n_col: str, min_n: int) -> list[dict]:
    """One card per row of a breakdown, judged by its K/D against 1.0."""
    out = []
    for _, r in frame.iterrows():
        kd, n = r["kd"], int(r[n_col])
        score = abs(kd - 1.0) * 4 * n if pd.notna(kd) else 0.0
        good = pd.notna(kd) and kd >= 1.0
        kw = {label: r[label], "kd": kd, "n": n}
        out.append(_card(kind, kw, score, low=n < min_n, good=good))
    return out


def _opening_cards(view: View) -> list[dict]:
    """One card per map side: the share of opening duels won."""
    if not len(view.duels):
        return []
    op = view.duels[view.duels["op"].fillna(False).astype(bool)]
    if not len(op):
        return []
    g = op.assign(_k=op["res"] == "kill").groupby(["map", "s"]).agg(
        attempts=("res", "size"), wins=("_k", "sum")
    )
    out = []
    for (map_, side), r in g.iterrows():
        attempts = int(r["attempts"])
        if not attempts:
            continue
        rate = 100.0 * r["wins"] / r["attempts"]
        kw = {"map": map_, "side": side, "rate": rate, "n": attempts}
        score = abs(rate - 50.0) / 10.0 * min(attempts, 40)
        out.append(_card("map_open", kw, score, low=attempts < MIN_N_DUELS, good=rate >= 50.0))
    return out


def _breakdown_insights(view: View, by_maps: View) -> list[dict]:
    """Standouts: map / map-side openings / weapon / distance band, best and worst,
    with their n. A group under its threshold becomes a grey note, not a verdict."""
    return [
        *_kd_cards("map", by_map(by_maps), "map", "n", MIN_N_MATCHES),
        *_opening_cards(by_maps),
        *_kd_cards("weapon", by_weapon(view), "weapon", "duels", MIN_N_DUELS),
        *_kd_cards("band", by_band(view), "band", "duels", MIN_N_DUELS),
    ]


def insights(view: View, s: dict, by_maps: View | None = None) -> list[dict]:
    """3-5 short data findings, sorted by importance (|change| x sample size), each
 with its n, a "what to train" hint, and a greyed not-enough-data state instead of
 a verdict under the thresholds."""
    cands = _trend_insights(s) + _breakdown_insights(view, view if by_maps is None else by_maps)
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
