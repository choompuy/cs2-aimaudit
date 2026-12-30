"""Trades, isolation at death, the KAST split, event timing and the role."""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.aggregate import ISO_ZONE, _sum


def trade_funnel(view) -> dict:
    """The trade funnel on ONE base: the deaths the isolation data covers,
 of them the ones inside the trade zone, of those the avenged ones. Every
 step's n and the base itself are returned, so the page can label numerator
 and base."""
    d = view.duels
    out = {
        "base": 0, "in_zone": 0, "avenged": 0,
        "avenged_in_zone": np.nan, "avenged_pct": np.nan,
        "deaths_total": 0,
    }
    if not len(d):
        return out
    deaths = d[d["res"] == "death"]
    out["deaths_total"] = int(len(deaths))
    known = deaths[deaths["iso"].notna()] if "iso" in deaths.columns else deaths.iloc[:0]
    out["base"] = int(len(known))
    if not out["base"]:
        return out
    zone = known[known["iso"] <= ISO_ZONE] if len(known) else known.iloc[:0]
    out["in_zone"] = int(len(zone))
    td = (
        known["td"].fillna(False).astype(bool)
        if "td" in known.columns
        else pd.Series(False, index=known.index)
    )
    out["avenged"] = int(td.sum())
    if out["in_zone"]:
        out["avenged_in_zone"] = 100.0 * td[td.index.isin(zone.index)].mean()
    out["avenged_pct"] = 100.0 * out["avenged"] / out["base"]
    return out


def isolation(view) -> dict:
    """4.4: how alone I was when I died - the distance to the nearest living
 teammate at the duel's last shot. NaN-free counts only: n, the median, the
 share of deaths inside the trade zone (<= ISO_ZONE) and the link to the
 traded-death rate."""
    d = view.duels
    out = {
        "n": 0, "med": np.nan, "in_zone": 0, "in_zone_pct": np.nan,
        "traded_in_zone": np.nan, "traded_alone": np.nan, "values": [],
        "open_wr_near": np.nan, "open_wr_far": np.nan,
    }
    if not len(d) or "iso" not in d.columns:
        return out
    deaths = d[(d["res"] == "death") & d["iso"].notna()]
    if not len(deaths):
        return out
    out["n"] = int(len(deaths))
    out["values"] = [float(x) for x in deaths["iso"]]
    out["med"] = float(deaths["iso"].median())
    near = deaths[deaths["iso"] <= ISO_ZONE]
    out["in_zone"] = int(len(near))
    out["in_zone_pct"] = 100.0 * len(near) / len(deaths)
    if "td" in deaths.columns:
        td = deaths["td"].fillna(False).astype(bool)
        if len(near):
            out["traded_in_zone"] = 100.0 * td[td.index.isin(near.index)].mean()
        alone = deaths[deaths["iso"] > ISO_ZONE]
        if len(alone):
            out["traded_alone"] = 100.0 * td[td.index.isin(alone.index)].mean()
    if "op" in d.columns and "iso" in d.columns:
        op = d[d["op"].fillna(False).astype(bool) & d["iso"].notna()]
        if len(op) >= 10:
            near = op[op["iso"] <= ISO_ZONE]
            far = op[op["iso"] > ISO_ZONE]
            if len(near):
                out["open_wr_near"] = 100.0 * (near["res"] == "kill").mean()
            if len(far):
                out["open_wr_far"] = 100.0 * (far["res"] == "kill").mean()
    return out


def kast_split(view) -> dict:
    """The pooled KAST components K/A/S/T (rounds where each held; a round can
 hold several) - the stacked KAST bar."""
    m = view.matches
    out = {"k": 0, "a": 0, "s": 0, "t": 0, "rounds": 0}
    if not len(m):
        return out
    for key in ("k", "a", "s", "t"):
        out[key] = int(_sum(m, f"kast_{key}"))
    out["rounds"] = int(_sum(m, "rounds"))
    return out


def event_timing(view) -> dict:
    """4.7: when my kills and deaths land in the round (seconds from the live
 round start, 5 s bins) and how many deaths came after the bomb plant."""
    d = view.duels
    out = {
        "kills": [], "deaths": [], "after_bomb_pct": np.nan, "deaths_n": 0,
    }
    if not len(d) or "rsec" not in d.columns:
        return out
    e = d[d["rsec"].notna()]
    if not len(e):
        return out
    bins = np.arange(0, 121, 5)
    k = e[e["res"] == "kill"]["rsec"]
    dd = e[e["res"] == "death"]["rsec"]
    out["kills"] = np.histogram(k, bins=bins)[0].tolist()
    out["deaths"] = np.histogram(dd, bins=bins)[0].tolist()
    out["bins"] = bins.tolist()
    if "bp" in e.columns and len(dd):
        deaths = e[e["res"] == "death"]
        known = deaths["bp"].notna()
        if known.any():
            out["after_bomb_pct"] = 100.0 * deaths["bp"].fillna(False).astype(
                bool
            )[known].mean()
        out["deaths_n"] = int(len(dd))
    return out


def role_of(view) -> str:
    """4.11: the auto-detected ROLE from the cached metrics - a description of
 what the numbers look like, not a verdict about the player. Entry / AWP /
 Support / Anchor / Lurker by the strongest signal (opening attempts,
 AWP kills, flash assists, clutch wins per round)."""
    m = view.matches
    if not len(m):
        return ""
    rounds = _sum(m, "rounds") or 1.0
    kills = _sum(m, "kills") or 1.0
    open_rate = _sum(m, "open_attempts") / rounds
    flash_rate = _sum(m, "flash_assists") / rounds
    clutch_won = _sum(m, "clutch_won") / rounds
    assists_rate = _sum(m, "assists") / rounds
    awp_kills = 0.0
    if len(view.weapons) and "kills" in view.weapons.columns:
        awp = view.weapons[view.weapons["w"].isin(("awp", "ssg08"))]
        awp_kills = float(awp["kills"].sum()) / kills
    scores = {
        "entry": open_rate / 0.20,
        "support": (flash_rate / 0.08 + assists_rate / 0.15) / 2,
        "awp": awp_kills / 0.25,
        "anchor": clutch_won / 0.08,
        "lurker": (open_rate / 0.10 + flash_rate / 0.03) / 2,
    }
    role = max(scores, key=scores.get)
    return role if scores[role] >= 1.0 else "lurker"
