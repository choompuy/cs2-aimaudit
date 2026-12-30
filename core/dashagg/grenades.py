"""Pooled utility blocks: quality and quantity."""

from __future__ import annotations

import numpy as np
import pandas as pd


_UTIL_NUMS = (
    "rounds", "flash", "smoke", "he", "molotov", "decoy", "thrown",
    "enemies_flashed", "enemy_blind_s", "team_flashed", "team_blind_s",
    "flash_assists", "he_dmg", "fire_dmg", "util_dmg", "team_util_dmg",
    "deaths_held", "unused", "unused_value", "kills", "assists",
)


def _util_row_of(r, u: dict) -> dict:
    """One match's point of the quantity x quality scatter."""
    return {
        "demo_id": r["demo_id"],
        "date": pd.to_datetime(r["played_at"]).date(),
        "map": r["map"],
        "per_flash": float(u["enemies_flashed"]) / float(u["flash"]) if u.get("flash") else np.nan,
        "per_round": float(u["thrown"]) / float(u["rounds"]) if u.get("rounds") else np.nan,
        "unused_per_death": (
            float(u["unused_value"]) / float(u["deaths_held"]) if u.get("deaths_held") else np.nan
        ),
        "enemy_blind_s": float(u.get("enemy_blind_s") or 0.0),
        "team_flashed": float(u.get("team_flashed") or 0),
    }


def _util_rates(out: dict) -> None:
    """The derived pooled rates (only where their base is not zero)."""
    if out["flash"]:
        out["per_flash"] = out["enemies_flashed"] / out["flash"]
        out["per_enemy"] = out["enemy_blind_s"] / max(out["enemies_flashed"], 1)
        out["assist_share"] = 100.0 * out["flash_assists"] / out["flash"]
        out["kills_per_flash"] = out["flash_assists"] / out["flash"]
    if out["rounds"]:
        out["per_round"] = out["thrown"] / out["rounds"]
    if out["deaths_held"]:
        out["unused_per_death"] = out["unused_value"] / out["deaths_held"]


def utility_blocks(view) -> dict:
    """The pooled utility numbers of the view: sums over the matches that have
 a util block, plus the per-match series (the quantity x quality scatter),
 the PER-DEATH unused $ pool (v5 caches; the histogram bins it by $100 and
 sums to the deaths, not to the matches) and the derived rates."""
    m = view.matches
    out = {
        "n": 0, "rounds": 0, "thrown": 0, "flash": 0, "smoke": 0, "he": 0,
        "molotov": 0, "decoy": 0, "enemies_flashed": 0, "enemy_blind_s": 0.0,
        "team_flashed": 0, "team_blind_s": 0.0, "flash_assists": 0,
        "he_dmg": 0.0, "fire_dmg": 0.0, "util_dmg": 0.0, "team_util_dmg": 0.0,
        "deaths_held": 0, "unused": 0, "unused_value": 0.0, "kills": 0,
        "assists": 0, "unused_values": [],
        "per_flash": np.nan, "per_enemy": np.nan, "assist_share": np.nan,
        "per_round": np.nan, "unused_per_death": np.nan,
        "kills_per_flash": np.nan, "matches": pd.DataFrame(
            columns=["demo_id", "date", "map", "per_flash", "per_round",
                     "unused_per_death", "enemy_blind_s", "team_flashed"]
        ),
    }
    if not len(m) or "util" not in m.columns:
        return out
    rows = []
    for _, r in m.iterrows():
        u = r["util"]
        if not isinstance(u, dict) or not u.get("rounds"):
            continue
        out["n"] += 1
        for k in _UTIL_NUMS:
            if k in u and u[k] is not None and not pd.isna(u[k]):
                out[k] += float(u[k])
        if isinstance(u.get("unused_values"), (list, tuple)):
            out["unused_values"].extend(
                float(x) for x in u["unused_values"] if x is not None and not pd.isna(x)
            )
        rows.append(_util_row_of(r, u))
    if not out["n"]:
        return out
    out["matches"] = pd.DataFrame(rows)
    _util_rates(out)
    return out
