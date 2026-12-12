"""The Dashboard's tab data on top of core.aggregate: pure pandas, no web framework.

Everything the eight Dashboard tabs draw beyond the summary tiles:
- who fired first and the conditional win rates (first shooter, standing vs
 moving, aim-error bins, distance x weapon) - the "price of my habits";
- the lost-duel CAUSE classifier (mutually exclusive, rules in a fixed order,
 the rest folds into "other") and its splits by map / side;
- the aim-bias scatter pool (dYaw x dPitch) and the pooled per-bullet ladder;
- the pooled hitgroup table, the speed-bin accuracy and the risky-heuristic
 validation;
- the pooled utility blocks (quality / quantity separately), the isolation at
 death, the KAST K/A/S/T split, the event timing (round seconds, after plant);
- the composite 0-100 scores (Aim / Utility / Impact) from store.benchmarks
 bands, the radar profile, the auto-detected ROLE and the insight engine.

Every function takes the View of core.aggregate (or its pieces) and returns
plain dicts / frames - unit-testable, cacheable, never a web framework call.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

import core.aggregate as agg
from core.aggregate import (
    BANDS,
    CS_SPEED,
    ERR_BAD_DEG,
    ERR_BINS,
    ISO_ZONE,
    MIN_N_DUELS,
    _sum,
)
__all__ = [
    "bench_of", "build_tab_data", "cause_of", "cond_winrates", "event_timing",
    "hitgroups", "insights2", "isolation", "kast_split", "loss_causes",
    "normalise", "radar_profile", "role_of", "scores", "speed_accuracy",
    "sprays", "trade_funnel", "weapon_ladder", "who_first",
]

LOSS_CLASSIFIED_MIN = 0.6


def build_tab_data(view, s: dict, bench: dict) -> dict:
    """Everything the eight Dashboard tabs draw beyond the summary, computed once
 per filter set (the page caches this whole dict). All NaN-safe: a library of
 v3-sized caches (tests) simply draws empty blocks."""
    from core.aggregate import distribution

    ins, focus = insights2(view, s, bench)
    return {
        "cond": cond_winrates(view),
        "loss": loss_causes(view),
        "loss_map": loss_causes(view, "map"),
        "loss_side": loss_causes(view, "s"),
        "loss_weapon": loss_causes(view, "w"),
        "classified": classified_share(view),
        "funnel": trade_funnel(view),
        "bias": aim_bias_stats(view),
        "ladder": weapon_ladder(view),
        "sprays": sprays(view),
        "hitgroups": hitgroups(view),
        "speed_acc": speed_accuracy(view),
        "risky_val": risky_validation(view),
        "util": utility_blocks(view),
        "iso": isolation(view),
        "kast": kast_split(view),
        "timing": event_timing(view),
        "role": role_of(view),
        "scores": scores(view, s, bench),
        "radar": radar_profile(view, s, bench),
        "insights": ins,
        "focus": focus,
        "dist_err": distribution(view, "err"),
        "dist_dur": distribution(view, "dur"),
        "dist_spd": distribution(view, "spd"),
        "dist_d": distribution(view, "d"),
        "dyaw_dist": distribution(view, "dy"),
        "dpitch_dist": distribution(view, "dp"),
        "rsec_dist": distribution(view, "rsec"),
    }


# ------------------------------------------------------------ benchmarks
def normalise(value: float, bands, best: str) -> float:
    """One metric as 0..100 against its benchmark bands [excellent, ok, weak]
 (from the metric's good direction). NaN in -> NaN out. Excellent and past
 -> 90+ (100 past a further step), weak and beyond -> 30 to 0."""
    try:
        great, ok, weak = (float(x) for x in bands)
    except (TypeError, ValueError):
        return np.nan
    v = float(value)
    if not np.isfinite(v):
        return np.nan
    step = abs(great - ok) or 1.0
    if best == "low":
        if v <= great:
            return min(100.0, 90.0 + (great - v) / step * 10.0)
        if v <= ok:
            return 60.0 + (ok - v) / step * 30.0
        step2 = abs(weak - ok) or step
        if v <= weak:
            return max(0.0, 30.0 + (weak - v) / step2 * 30.0)
        return max(0.0, 30.0 - (v - weak) / step2 * 30.0)
    if v >= great:
        return min(100.0, 90.0 + (v - great) / step * 10.0)
    if v >= ok:
        return 60.0 + (v - ok) / step * 30.0
    step2 = abs(weak - ok) or step
    if v >= weak:
        return max(0.0, 30.0 + (v - weak) / step2 * 30.0)
    return max(0.0, 30.0 - (weak - v) / step2 * 30.0)


def bench_of(bench: dict, key: str) -> tuple:
    """(bands, best) of one benchmark entry, with the default fallback."""
    m = (bench.get("metrics") or {}).get(key) or {}
    return (m.get("bands") or [0, 0, 0], m.get("best") or "high")


# ------------------------------------------------- who fired first (4.2a)
def who_first(view) -> pd.DataFrame:
    """Per first-shooter case (me / opponent / simultaneous / none): duels, wins,
 the win rate - plus the two headline counters the coaching card quotes
 (opened and lost / answered and won)."""
    d = view.duels
    cols = ["first", "duels", "wins", "wr", "lost_opened", "won_answered"]
    if not len(d) or "first" not in d.columns:
        return pd.DataFrame(columns=cols)
    dd = d.copy()
    dd["_k"] = dd["res"] == "kill"
    g = dd.groupby("first").agg(duels=("res", "size"), wins=("_k", "sum"))
    g["wr"] = 100.0 * g["wins"] / g["duels"]
    g = g.reindex(["me", "opp", "simultaneous", "none"]).dropna(
        subset=["duels"], how="all"
    )
    g["lost_opened"] = (
        dd[(dd["first"] == "me") & (dd["res"] == "death")].groupby("first").size()
    )
    g["won_answered"] = (
        dd[(dd["first"] == "opp") & (dd["res"] == "kill")].groupby("first").size()
    )
    g["lost_opened"] = g["lost_opened"].fillna(0).astype(int)
    g["won_answered"] = g["won_answered"].fillna(0).astype(int)
    return g.reset_index().rename(columns={"index": "first"})


def _win_share(df: pd.DataFrame) -> tuple[int, int, float]:
    """(n, wins, win%) of a duel slice (wr NaN without duels)."""
    if not len(df):
        return 0, 0, np.nan
    k = int((df["res"] == "kill").sum())
    return len(df), k, 100.0 * k / len(df)


def cond_winrates(view) -> dict:
    """The conditional win rates: (a) by first shooter, (b) standing vs
 moving, (c) by aim-error bin, (d) by distance band and weapon. Every cell
 carries its n - a rate without enough duels behind it is decoration."""
    d = view.duels
    out: dict = {"by_first": [], "standing": (0, 0, np.nan), "moving": (0, 0, np.nan)}
    if not len(d):
        return out
    wf = who_first(view)
    out["by_first"] = [
        {
            "case": r["first"], "n": int(r["duels"]), "wins": int(r["wins"]),
            "wr": float(r["wr"]) if pd.notna(r["wr"]) else np.nan,
            "lost_opened": int(r["lost_opened"]),
            "won_answered": int(r["won_answered"]),
        }
        for _, r in wf.iterrows()
    ]
    if "spd" in d.columns:
        known = d[d["spd"].notna()]
        out["standing"] = _win_share(known[known["spd"] <= CS_SPEED])
        out["moving"] = _win_share(known[known["spd"] > CS_SPEED])
    # (c) the error bins
    if "err" in d.columns:
        e = d[d["err"].notna()].copy()
        if len(e):
            rows = []
            for name, lo, hi in ERR_BINS:
                part = e[(e["err"] >= lo) & (e["err"] < hi)]
                n, k, wr = _win_share(part)
                rows.append(
                    {"bin": name, "n": n, "wins": k, "wr": wr,
                     "kills_pct": 100.0 * k / n if n else np.nan}
                )
            out["by_err"] = rows
    # (d) the distance bands
    out["by_band"] = []
    for name, lo, hi in BANDS:
        n, k, wr = _win_share(d[(d["d"] >= lo) & (d["d"] < hi)])
        out["by_band"].append({"band": name, "n": n, "wins": k, "wr": wr})
    return out


# --------------------------------------------------- the loss classifier
_CAUSES = ("blinded", "opponent_first", "bad_aim", "moving", "spray", "lowconf")


def classified_share(view) -> float:
    """The share of LOST duels a real cause explains (lowconf/other excluded):
 the confidence of every aim / discipline conclusion built on the
 classifier . NaN without lost duels."""
    d = view.duels
    if not len(d):
        return np.nan
    lost = d[d["res"] == "death"]
    if not len(lost):
        return np.nan
    real = sum(
        1 for _, r in lost.iterrows() if cause_of(r) != "lowconf"
    )
    return real / len(lost)


def _flag(row, key: str) -> bool:
    """A duel-row flag as a plain bool (absent / NA reads as False)."""
    v = row.get(key)
    if v is None or v is pd.NA or (isinstance(v, float) and pd.isna(v)):
        return False
    try:
        return bool(v)
    except TypeError:
        return False


def cause_of(row) -> str:
    """Why one LOST duel was lost (the rule order matters - first hit wins):
 blinded/slowed at my first shot -> the opponent fired first -> I fired
 first but the aim error was above ERR_BAD_DEG -> fired moving/risky ->
 fine aim, standing, still lost (spray / weapon / distance choice) ->
 low confidence / other. A heuristic to read with your own eyes, not a
 verdict."""
    if _flag(row, "lc"):
        return "lowconf"
    if _flag(row, "fl") or _flag(row, "sl"):
        return "blinded"
    if row.get("first") == "opp":
        return "opponent_first"
    err = row.get("err")
    spd = row.get("spd")
    if err is not None and not pd.isna(err) and float(err) > ERR_BAD_DEG:
        return "bad_aim"
    if _flag(row, "rk") or (
        spd is not None and not pd.isna(spd) and float(spd) > CS_SPEED
    ):
        return "moving"
    return "spray"


def loss_causes(view, by: str = "") -> pd.DataFrame:
    """The lost duels by cause: n and the share of all losses (sums to 100%).
 `by`: "" | "map" | "s" (side) | "w" (weapon) - the same exclusive rules,
 grouped."""
    d = view.duels
    cols = ["cause", "n", "share"]
    if not len(d):
        return pd.DataFrame(columns=cols)
    lost = d[d["res"] == "death"]
    if not len(lost):
        return pd.DataFrame(columns=cols)
    causes = [cause_of(r) for _, r in lost.iterrows()]
    frame = pd.DataFrame({"cause": causes})
    if by in ("map", "s", "w") and by in lost.columns:
        frame[by] = lost[by].to_numpy()
        g = frame.groupby([by, "cause"]).size().reset_index(name="n")
        tot = frame.groupby(by).size()
        g["share"] = g["n"] / g[by].map(tot) * 100.0
        return g
    g = frame.groupby("cause").size().reset_index(name="n")
    g["share"] = g["n"] / len(frame) * 100.0
    order = {c: i for i, c in enumerate(_CAUSES)}
    g["_o"] = g["cause"].map(order)
    return g.sort_values("_o").drop(columns="_o").reset_index(drop=True)


# ------------------------------------------------------ aim bias + ladder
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


# --------------------------------------------------- movement validation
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


# ------------------------------------------------------------- utility
_UTIL_NUMS = (
    "rounds", "flash", "smoke", "he", "molotov", "decoy", "thrown",
    "enemies_flashed", "enemy_blind_s", "team_flashed", "team_blind_s",
    "flash_assists", "he_dmg", "fire_dmg", "util_dmg", "team_util_dmg",
    "deaths_held", "unused", "unused_value", "kills", "assists",
)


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
                float(x) for x in u["unused_values"]
                if x is not None and not pd.isna(x)
            )
        rows.append(
            {
                "demo_id": r["demo_id"],
                "date": pd.to_datetime(r["played_at"]).date(),
                "map": r["map"],
                "per_flash": (
                    float(u["enemies_flashed"]) / float(u["flash"])
                    if u.get("flash") else np.nan
                ),
                "per_round": float(u["thrown"]) / float(u["rounds"])
                if u.get("rounds") else np.nan,
                "unused_per_death": (
                    float(u["unused_value"]) / float(u["deaths_held"])
                    if u.get("deaths_held") else np.nan
                ),
                "enemy_blind_s": float(u.get("enemy_blind_s") or 0.0),
                "team_flashed": float(u.get("team_flashed") or 0),
            }
        )
    if not out["n"]:
        return out
    out["matches"] = pd.DataFrame(rows)
    if out["flash"]:
        out["per_flash"] = out["enemies_flashed"] / out["flash"]
        out["per_enemy"] = out["enemy_blind_s"] / max(out["enemies_flashed"], 1)
        out["assist_share"] = 100.0 * out["flash_assists"] / out["flash"]
        out["kills_per_flash"] = out["flash_assists"] / out["flash"]
    if out["rounds"]:
        out["per_round"] = out["thrown"] / out["rounds"]
    if out["deaths_held"]:
        out["unused_per_death"] = out["unused_value"] / out["deaths_held"]
    return out


# ---------------------------------------------------------- isolation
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


# ------------------------------------------------------- KAST + timing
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


# ---------------------------------------------------------------- role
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


# ------------------------------------------------------- composite scores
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


def scores(view, s: dict, bench: dict) -> dict:
    """The three composite 0-100 scores and their contributions:
 Aim (aim error, on-head, first-shot accuracy, accuracy, counter-strafe),
 Utility (quality and quantity separately, then combined) and Impact
 (opening WR, traded deaths, KAST, clutches). A score whose data is missing
 stays NaN - the page hides it, never guesses."""
    cur = s["cur"]
    # ---- aim
    aim_parts = {
        "aim_err": _one_score(bench, "aim_err_deg", cur.get("aim_err")),
        "onhead": _one_score(bench, "onhead_pct", cur.get("onhead")),
        "first_acc": _one_score(bench, "first_acc_pct", cur.get("first_acc")),
        "accuracy": _one_score(bench, "accuracy_pct", cur.get("accuracy")),
        "cs": _one_score(bench, "cs_pct", cur.get("cs_pct")),
    }
    aim_w = {"aim_err": 0.25, "onhead": 0.20, "first_acc": 0.25,
             "accuracy": 0.15, "cs": 0.15}
    # ---- utility
    u = utility_blocks(view)
    quality_parts = {
        "per_flash": _one_score(bench, "enemies_per_flash", u["per_flash"]),
        "per_enemy": _one_score(bench, "blind_s_per_flash", u["per_enemy"]),
        "team_flashed": _one_score(
            bench, "team_flashed_per_match",
            (u["team_flashed"] / u["n"]) if u["n"] else np.nan,
        ),
        "unused": _one_score(bench, "unused_value_per_death", u["unused_per_death"]),
    }
    quantity = _one_score(bench, "nades_per_round", u["per_round"])
    quality_w = {"per_flash": 0.35, "per_enemy": 0.20, "team_flashed": 0.20,
                 "unused": 0.25}
    # ---- impact
    impact_parts = {
        "open": _one_score(bench, "open_wr_pct", cur.get("open_win_pct")),
        "traded": _one_score(bench, "traded_pct", cur.get("traded_pct")),
        "kast": _one_score(bench, "kast_pct", cur.get("kast")),
        "clutch": _one_score(bench, "clutch_pct", cur.get("clutch_pct")),
    }
    impact_w = {"open": 0.30, "traded": 0.25, "kast": 0.30, "clutch": 0.15}

    aim, aim_rows = _mean(aim_parts, aim_w)
    quality, quality_rows = _mean(quality_parts, quality_w)
    util = (
        0.6 * quality + 0.4 * quantity
        if pd.notna(quality) and pd.notna(quantity)
        else (quality if pd.notna(quality) else quantity)
    )
    impact, impact_rows = _mean(impact_parts, impact_w)
    return {
        "aim": aim, "aim_parts": aim_rows,
        "utility": util, "utility_quality": quality,
        "utility_quantity": quantity,
        "utility_parts": quality_rows,
        "impact": impact, "impact_parts": impact_rows,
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
    u = utility_blocks(_MiniView(m))
    q = _one_score(bench, "enemies_per_flash", u["per_flash"])
    qty = _one_score(bench, "nades_per_round", u["per_round"])
    aim, _ = _mean(
        {
            "aim_err": _one_score(bench, "aim_err_deg", block.get("aim_err")),
            "onhead": _one_score(bench, "onhead_pct", block.get("onhead")),
            "first_acc": _one_score(bench, "first_acc_pct", block.get("first_acc")),
            "accuracy": _one_score(bench, "accuracy_pct", block.get("accuracy")),
            "cs": _one_score(bench, "cs_pct", block.get("cs_pct")),
        },
        {"aim_err": 0.25, "onhead": 0.20, "first_acc": 0.25,
         "accuracy": 0.15, "cs": 0.15},
    )
    quality, _ = _mean(
        {
            "per_flash": q,
            "per_enemy": _one_score(bench, "blind_s_per_flash", u["per_enemy"]),
            "team_flashed": _one_score(
                bench, "team_flashed_per_match",
                (u["team_flashed"] / u["n"]) if u["n"] else np.nan,
            ),
            "unused": _one_score(
                bench, "unused_value_per_death", u["unused_per_death"]
            ),
        },
        {"per_flash": 0.35, "per_enemy": 0.20, "team_flashed": 0.20, "unused": 0.25},
    )
    util = (
        0.6 * quality + 0.4 * qty
        if pd.notna(quality) and pd.notna(qty)
        else (quality if pd.notna(quality) else qty)
    )
    impact, _ = _mean(
        {
            "open": _one_score(bench, "open_wr_pct", block.get("open_win_pct")),
            "traded": _one_score(bench, "traded_pct", block.get("traded_pct")),
            "kast": _one_score(bench, "kast_pct", block.get("kast")),
            "clutch": _one_score(bench, "clutch_pct", block.get("clutch_pct")),
        },
        {"open": 0.30, "traded": 0.25, "kast": 0.30, "clutch": 0.15},
    )
    return {"aim": aim, "utility": util, "impact": impact}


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


# ------------------------------------------------------------- insights
def _n_ok(n: int, min_n: int) -> bool:
    return n >= min_n


def insights2(view, s: dict, bench: dict) -> tuple[list[dict], dict | None]:
    """The 8-rule coaching engine: every rule emits (title kwargs, the effect
 size, its n, a train hint, a chart target). Priority = |effect| x n; at
 most one insight per METRIC; small-n rules stay grey notes. Returns
 (insights, focus-of-the-week)."""
    cur = s["cur"]
    cands: list[dict] = []
    d = view.duels

    v1 = agg.insights(view, s)  # the trend / breakdown families
    for one in v1:
        if one["kind"] == "trend":
            one["metric"] = one["kw"].get("metric")
            one["score"] = float(one.get("score") or 0.0)
            cands.append(one)

    cs = classified_share(view)
    can_blame_ad = pd.notna(cs) and cs >= LOSS_CLASSIFIED_MIN
    hs, fa, err = cur.get("hs_pct"), cur.get("first_acc"), cur.get("aim_err")
    if (
        can_blame_ad
        and pd.notna(hs) and pd.notna(fa) and pd.notna(err)
        and hs >= 40.0 and fa <= 25.0 and err > 4.0
        and _n_ok(len(d), MIN_N_DUELS)
    ):
        cands.append(
            {
                "key": "dins_spray_heads", "kind": "spray_heads", "low": False,
                "kw": {"hs": hs, "fa": fa, "err": err, "n": len(d)},
                "score": 4.0 * min(len(d), 60), "hint": "dhint_first_shot",
                "chart": ("shooting", "first_acc"),
            }
        )

    cw = cond_winrates(view)
    sn, sk, swr = cw["standing"]
    mn, mk_, mwr = cw["moving"]
    from core.model import share_diff_significant

    if (
        pd.notna(swr) and pd.notna(mwr) and swr - mwr >= 8.0
        and share_diff_significant(sk, sn, mk_, mn) is True
        and _n_ok(sn, MIN_N_DUELS) and _n_ok(mn, MIN_N_DUELS)
    ):
        cands.append(
            {
                "key": "dins_stop_cost", "kind": "stop_cost", "low": False,
                "kw": {"pp": swr - mwr, "swr": swr, "mwr": mwr,
                       "n": sn + mn},
                "score": (swr - mwr) / 2.0 * min(sn + mn, 60),
                "hint": "dhint_counterstrafe", "chart": ("shooting", "cs_pct"),
            }
        )

    ab = aim_bias_stats(view)
    if ab["n"] >= 20:
        # +dYaw = the target is left of the crosshair, +dPitch = above it
        for ax, val, pos, neg in (
            ("dy", ab["dy_med"], "left", "right"), ("dp", ab["dp_med"], "up", "down")
        ):
            if pd.notna(val) and abs(val) >= 1.0:
                cands.append(
                    {
                        "key": "dins_bias", "kind": f"bias_{ax}", "low": False,
                        "kw": {"val": abs(val), "dir": pos if val > 0 else neg, "n": ab["n"]},
                        "score": abs(val) * 2.0 * min(ab["n"], 60),
                        "hint": "dhint_crosshair", "chart": ("shooting", "aim_err"),
                    }
                )
                break

    wf = who_first(view)
    lost_opened = won_answered = 0
    if len(wf):
        row = wf.set_index("first")
        lost_opened = int(row["lost_opened"].get("me", 0))
        won_answered = int(row["won_answered"].get("opp", 0))
    deaths = int((d["res"] == "death").sum()) if len(d) else 0
    if deaths >= 10 and can_blame_ad:
        if lost_opened and lost_opened / deaths >= 0.4:
            cands.append(
                {
                    "key": "dins_first_aim", "kind": "first_aim", "low": False,
                    "kw": {"n": lost_opened, "d": deaths},
                    "score": lost_opened / deaths * 20 * min(deaths, 60),
                    "hint": "dhint_first_aim", "chart": ("duels", "aim_err"),
                }
            )
        elif won_answered and won_answered / deaths >= 0.4:
            cands.append(
                {
                    "key": "dins_second_win", "kind": "second_win", "low": False,
                    "kw": {"n": won_answered, "d": deaths},
                    "score": won_answered / deaths * 20 * min(deaths, 60),
                    "hint": "dhint_timing", "chart": ("duels", "aim_err"),
                }
            )

    if len(d):
        op = d[d["op"].fillna(False).astype(bool)]
        if len(op):
            g = op.assign(_k=op["res"] == "kill").groupby("s").agg(
                n=("res", "size"), wr=("_k", "mean")
            )
            if len(g) == 2 and (g["n"] >= 10).all():
                hi, lo = g["wr"].max(), g["wr"].min()
                if (hi - lo) * 100 >= 15.0:
                    cands.append(
                        {
                            "key": "dins_open_side", "kind": "open_side",
                            "low": False,
                            "kw": {
                                "hi_side": g["wr"].idxmax(),
                                "lo_side": g["wr"].idxmin(),
                                "hi": hi * 100, "lo": lo * 100,
                                "d": (hi - lo) * 100,  # the gap, in pp
                                "n": int(g["n"].sum()),
                            },
                            "score": (hi - lo) * 100 * min(int(g["n"].sum()), 60),
                            "hint": "dhint_open_side", "chart": ("impact", "open_win_pct"),
                        }
                    )

    u = utility_blocks(view)
    if u["n"] and pd.notna(u["unused_per_death"]) and u["unused_per_death"] >= 300:
        cands.append(
            {
                "key": "dins_unused", "kind": "unused", "low": False,
                "kw": {"v": u["unused_per_death"], "n": u["deaths_held"]},
                "score": u["unused_per_death"] / 50.0 * min(u["deaths_held"], 40),
                "hint": "dhint_throw_nades", "chart": ("utility", None),
            }
        )

    # rule 7: untraded isolated deaths
    iso = isolation(view)
    if (
        iso["n"] >= 8 and iso["in_zone_pct"] is not None and pd.notna(iso["in_zone_pct"])
        and iso["in_zone_pct"] <= 40.0 and cur.get("traded_pct") is not None
        and cur["traded_pct"] < 20.0
    ):
        cands.append(
            {
                "key": "dins_alone", "kind": "alone", "low": False,
                "kw": {"zone": iso["in_zone_pct"], "n": iso["n"]},
                "score": (40.0 - iso["in_zone_pct"]) * min(iso["n"], 40),
                "hint": "dhint_stay_close", "chart": ("impact", "traded_pct"),
            }
        )

    for one in v1:
        if one["kind"] != "trend":
            one["metric"] = None
            one["score"] = float(one.get("score") or 0.0)
            one.setdefault("chart", (None, None))
            cands.append(one)

    seen: set[str] = set()
    verdicts: list[dict] = []
    for c in sorted(cands, key=lambda x: -(x.get("score") or 0.0)):
        if c["kind"] in seen or c.get("low"):
            continue
        seen.add(c["kind"])
        verdicts.append(c)
    greys: list[dict] = []
    grey_seen: set[str] = set()
    for c in sorted(cands, key=lambda x: -(x.get("score") or 0.0)):
        if not c.get("low") or c["kind"] in grey_seen:
            continue
        grey_seen.add(c["kind"])
        greys.append(c)
    focus = None
    if verdicts:
        top = verdicts[0]
        metric = top.get("metric") or (
            top.get("chart", (None, None))[1] if top.get("chart") else None
        )
        focus = {"key": top["key"], "kind": top["kind"], "kw": top["kw"],
                 "metric": metric, "chart": top.get("chart") or (None, None)}
    return (verdicts[:5] + greys[:2], focus)
