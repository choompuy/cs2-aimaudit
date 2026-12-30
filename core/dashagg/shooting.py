"""Aim bias, the bullet ladder, sprays, hitgroups and movement checks."""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.aggregate import CS_SPEED


def aim_bias_stats(view) -> dict:
    """The (dYaw, dPitch) pool of the first shots: the medians (my systematic
 bias), the spread and every point for the scatter (coloured by outcome)."""
    d = view.duels
    out = {
        "n": 0, "dy_med": np.nan, "dp_med": np.nan, "dy_iqr": np.nan,
        "dp_iqr": np.nan, "points": pd.DataFrame(columns=["dy", "dp", "kill"]),
    }
    if not len(d) or "dy" not in d.columns:
        return out
    e = d[d["dy"].notna() & d["dp"].notna()]
    if not len(e):
        return out
    out["n"] = int(len(e))
    out["dy_med"] = float(e["dy"].median())
    out["dp_med"] = float(e["dp"].median())
    out["dy_iqr"] = float(e["dy"].quantile(0.75) - e["dy"].quantile(0.25))
    out["dp_iqr"] = float(e["dp"].quantile(0.75) - e["dp"].quantile(0.25))
    out["points"] = e[["dy", "dp", "res"]].rename(columns={"res": "kill"})
    return out


def weapon_ladder(view) -> pd.DataFrame:
    """The pooled per-bullet accuracy ladder (1..15, 15 = 15+) from the weapons
 blocks: [[shots, hits], ...] summed over the view's matches - all weapons
 together (the page can cut by the weapon filter)."""
    w = view.weapons
    cols = ["idx", "shots", "hits", "acc"]
    if not len(w) or "bul" not in w.columns:
        return pd.DataFrame(columns=cols)
    bul = [
        b for b in w["bul"] if isinstance(b, (list, tuple)) and b
    ]
    if not bul:
        return pd.DataFrame(columns=cols)
    n = min(len(b) for b in bul)
    rows = []
    for i in range(n):
        shots = sum(int(b[i][0]) for b in bul if len(b[i]) == 2)
        hits = sum(int(b[i][1]) for b in bul if len(b[i]) == 2)
        rows.append(
            {"idx": i + 1, "shots": shots, "hits": hits,
             "acc": 100.0 * hits / shots if shots else np.nan}
        )
    return pd.DataFrame(rows)


def sprays(view) -> pd.DataFrame:
    """The pooled spray-length histogram (1..15+, 15 = 15+)."""
    w = view.weapons
    cols = ["len", "n"]
    if not len(w) or "spr" not in w.columns:
        return pd.DataFrame(columns=cols)
    tot = [0] * 15
    for s in w["spr"]:
        if not isinstance(s, (list, tuple)):
            continue
        for i, v in enumerate(s[:15]):
            tot[i] += int(v)
    return pd.DataFrame({"len": range(1, 16), "n": tot})


def hitgroups(view) -> pd.DataFrame:
    """The pooled hitgroup table (hits, damage) of the view's matches."""
    m = view.matches
    if not len(m) or "hitgroups" not in m.columns:
        return pd.DataFrame(columns=["zone", "hits", "dmg"])
    tot: dict[str, list[int]] = {}
    for hg in m["hitgroups"]:
        if not isinstance(hg, dict):
            continue
        for zone, cell in hg.items():
            cur = tot.setdefault(zone, [0, 0])
            try:
                cur[0] += int(cell[0])
                cur[1] += int(cell[1])
            except (TypeError, ValueError, IndexError):
                continue
    if not tot:
        return pd.DataFrame(columns=["zone", "hits", "dmg"])
    all_hits = sum(v[0] for v in tot.values())
    frame = pd.DataFrame(
        [{"zone": k, "hits": v[0], "dmg": v[1],
          "share": 100.0 * v[0] / all_hits if all_hits else np.nan}
         for k, v in tot.items()]
    )
    return frame.sort_values("hits", ascending=False).reset_index(drop=True)


def speed_accuracy(view) -> pd.DataFrame:
    """The first-shot accuracy by speed bin (0-50 / 50-80 / 80-150 / 150-250 /
 250+ u/s): the 80 u/s counter-strafe line reads as a step in the curve.
 First shots only - the cache carries per-shot outcome for those alone.
 Each bin carries its first-shot hit count, so the page draws Wilson
 intervals instead of a line through 4 points ."""
    d = view.duels
    cols = ["bin", "lo", "n", "k", "acc", "wr"]
    if not len(d) or "spd" not in d.columns:
        return pd.DataFrame(columns=cols)
    e = d[d["spd"].notna() & d["fh"].notna()].copy() if "fh" in d.columns else d.iloc[:0]
    if not len(e):
        return pd.DataFrame(columns=cols)
    bins = ((0.0, 50.0), (50.0, CS_SPEED), (CS_SPEED, 150.0), (150.0, 250.0),
            (250.0, 1e9))
    rows = []
    for i, (lo, hi) in enumerate(bins):
        part = e[(e["spd"] >= lo) & (e["spd"] < hi)]
        if not len(part):
            rows.append({"bin": i, "lo": lo, "n": 0, "k": 0, "acc": np.nan,
                         "wr": np.nan})
            continue
        k = int(part["fh"].astype(bool).sum())
        acc = 100.0 * part["fh"].astype(bool).mean()
        wr = 100.0 * (part["res"] == "kill").mean()
        rows.append({"bin": i, "lo": lo, "n": len(part), "k": k, "acc": float(acc),
                     "wr": float(wr)})
    return pd.DataFrame(rows)


def risky_validation(view) -> dict:
    """4.6: does the risky heuristic actually predict a miss? First-shot
 accuracy of risky against non-risky first shots, at comparable distances
 (the mid band 500-1500, where the rule bites). If risky first shots do not
 miss more, the page warns and the heuristic stays flagged as one."""
    d = view.duels
    out = {"risky": (0, np.nan), "safe": (0, np.nan), "validates": None}
    if not len(d) or "rk" not in d.columns or "fh" not in d.columns:
        return out
    e = d[d["rk"].notna() & d["fh"].notna() & (d["d"] >= 500) & (d["d"] < 1500)]
    if not len(e):
        return out
    r = e[e["rk"].astype(bool)]
    s = e[~e["rk"].astype(bool)]
    ra = 100.0 * r["fh"].astype(bool).mean() if len(r) else np.nan
    sa = 100.0 * s["fh"].astype(bool).mean() if len(s) else np.nan
    out["risky"] = (len(r), ra)
    out["safe"] = (len(s), sa)
    if len(r) >= 10 and len(s) >= 10 and pd.notna(ra) and pd.notna(sa):
        out["validates"] = bool(sa - ra >= 5.0)
    return out
