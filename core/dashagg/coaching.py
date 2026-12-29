"""The insight engine: the rules and their ranking."""

from __future__ import annotations

import pandas as pd

import core.aggregate as agg
from core.aggregate import MIN_N_DUELS
from .losses import LOSS_CLASSIFIED_MIN, classified_share, cond_winrates, who_first
from .shooting import aim_bias_stats
from .teamplay import isolation
from .grenades import utility_blocks


def _n_ok(n: int, min_n: int) -> bool:
    return n >= min_n


def _cand(key, kind, kw, score, hint, chart, low=False) -> dict:
    """One coaching candidate: what the card says, how much it matters, where to look."""
    return {"key": key, "kind": kind, "low": low, "kw": kw, "score": score, "hint": hint, "chart": chart}


def _rule_spray_heads(view, cur, d, can_blame_ad) -> list[dict]:
    hs, fa, err = cur.get("hs_pct"), cur.get("first_acc"), cur.get("aim_err")
    if not (
        can_blame_ad
        and pd.notna(hs) and pd.notna(fa) and pd.notna(err)
        and hs >= 40.0 and fa <= 25.0 and err > 4.0
        and _n_ok(len(d), MIN_N_DUELS)
    ):
        return []
    return [_cand(
        "dins_spray_heads", "spray_heads", {"hs": hs, "fa": fa, "err": err, "n": len(d)},
        4.0 * min(len(d), 60), "dhint_first_shot", ("shooting", "first_acc"),
    )]


def _rule_stop_cost(view, cur, d, can_blame_ad) -> list[dict]:
    from core.model import share_diff_significant

    cw = cond_winrates(view)
    sn, sk, swr = cw["standing"]
    mn, mk_, mwr = cw["moving"]
    if not (
        pd.notna(swr) and pd.notna(mwr) and swr - mwr >= 8.0
        and share_diff_significant(sk, sn, mk_, mn) is True
        and _n_ok(sn, MIN_N_DUELS) and _n_ok(mn, MIN_N_DUELS)
    ):
        return []
    return [_cand(
        "dins_stop_cost", "stop_cost", {"pp": swr - mwr, "swr": swr, "mwr": mwr, "n": sn + mn},
        (swr - mwr) / 2.0 * min(sn + mn, 60), "dhint_counterstrafe", ("shooting", "cs_pct"),
    )]


def _rule_bias(view, cur, d, can_blame_ad) -> list[dict]:
    ab = aim_bias_stats(view)
    if ab["n"] < 20:
        return []
    # +dYaw = the target is left of the crosshair, +dPitch = above it
    for ax, val, pos, neg in (("dy", ab["dy_med"], "left", "right"), ("dp", ab["dp_med"], "up", "down")):
        if pd.notna(val) and abs(val) >= 1.0:
            return [_cand(
                "dins_bias", f"bias_{ax}", {"val": abs(val), "dir": pos if val > 0 else neg, "n": ab["n"]},
                abs(val) * 2.0 * min(ab["n"], 60), "dhint_crosshair", ("shooting", "aim_err"),
            )]
    return []


def _rule_first_shot_deaths(view, cur, d, can_blame_ad) -> list[dict]:
    wf = who_first(view)
    lost_opened = won_answered = 0
    if len(wf):
        row = wf.set_index("first")
        lost_opened = int(row["lost_opened"].get("me", 0))
        won_answered = int(row["won_answered"].get("opp", 0))
    deaths = int((d["res"] == "death").sum()) if len(d) else 0
    if deaths < 10 or not can_blame_ad:
        return []
    if lost_opened and lost_opened / deaths >= 0.4:
        key, kind, count, hint = "dins_first_aim", "first_aim", lost_opened, "dhint_first_aim"
    elif won_answered and won_answered / deaths >= 0.4:
        key, kind, count, hint = "dins_second_win", "second_win", won_answered, "dhint_timing"
    else:
        return []
    return [_cand(key, kind, {"n": count, "d": deaths}, count / deaths * 20 * min(deaths, 60), hint, ("duels", "aim_err"))]


def _rule_open_side(view, cur, d, can_blame_ad) -> list[dict]:
    if not len(d):
        return []
    op = d[d["op"].fillna(False).astype(bool)]
    if not len(op):
        return []
    g = op.assign(_k=op["res"] == "kill").groupby("s").agg(n=("res", "size"), wr=("_k", "mean"))
    if len(g) != 2 or not (g["n"] >= 10).all():
        return []
    hi, lo = g["wr"].max(), g["wr"].min()
    if (hi - lo) * 100 < 15.0:
        return []
    n = int(g["n"].sum())
    return [_cand(
        "dins_open_side", "open_side",
        {
            "hi_side": g["wr"].idxmax(), "lo_side": g["wr"].idxmin(),
            "hi": hi * 100, "lo": lo * 100,
            "d": (hi - lo) * 100,  # the gap, in pp
            "n": n,
        },
        (hi - lo) * 100 * min(n, 60), "dhint_open_side", ("impact", "open_win_pct"),
    )]


def _rule_unused_utility(view, cur, d, can_blame_ad) -> list[dict]:
    u = utility_blocks(view)
    if not (u["n"] and pd.notna(u["unused_per_death"]) and u["unused_per_death"] >= 300):
        return []
    return [_cand(
        "dins_unused", "unused", {"v": u["unused_per_death"], "n": u["deaths_held"]},
        u["unused_per_death"] / 50.0 * min(u["deaths_held"], 40), "dhint_throw_nades", ("utility", None),
    )]


def _rule_alone(view, cur, d, can_blame_ad) -> list[dict]:
    """Untraded isolated deaths."""
    iso = isolation(view)
    if not (
        iso["n"] >= 8 and iso["in_zone_pct"] is not None and pd.notna(iso["in_zone_pct"])
        and iso["in_zone_pct"] <= 40.0 and cur.get("traded_pct") is not None
        and cur["traded_pct"] < 20.0
    ):
        return []
    return [_cand(
        "dins_alone", "alone", {"zone": iso["in_zone_pct"], "n": iso["n"]},
        (40.0 - iso["in_zone_pct"]) * min(iso["n"], 40), "dhint_stay_close", ("impact", "traded_pct"),
    )]


_INSIGHT_RULES = (
    _rule_spray_heads, _rule_stop_cost, _rule_bias, _rule_first_shot_deaths,
    _rule_open_side, _rule_unused_utility, _rule_alone,
)


def _best_per_kind(cands: list[dict], *, low: bool) -> list[dict]:
    """Highest score first, one card per kind; verdicts (low=False) or grey notes (low=True)."""
    seen: set[str] = set()
    picked = []
    for c in sorted(cands, key=lambda x: -(x.get("score") or 0.0)):
        if bool(c.get("low")) != low or c["kind"] in seen:
            continue
        seen.add(c["kind"])
        picked.append(c)
    return picked


def insights2(view, s: dict, bench: dict, by_maps=None) -> tuple[list[dict], dict | None]:
    """The coaching engine: every rule emits (title kwargs, the effect size, its n, a
    train hint, a chart target). Priority = |effect| x n; at most one insight per
    kind; small-n rules stay grey notes. Returns (insights, focus-of-the-week)."""
    cur = s["cur"]
    d = view.duels
    v1 = agg.insights(view, s, by_maps)  # the trend / breakdown families

    cands: list[dict] = []
    for one in v1:
        if one["kind"] == "trend":
            one["metric"] = one["kw"].get("metric")
            one["score"] = float(one.get("score") or 0.0)
            cands.append(one)

    cs = classified_share(view)
    can_blame_ad = pd.notna(cs) and cs >= LOSS_CLASSIFIED_MIN
    for rule in _INSIGHT_RULES:
        cands += rule(view, cur, d, can_blame_ad)

    for one in v1:
        if one["kind"] != "trend":
            one["metric"] = None
            one["score"] = float(one.get("score") or 0.0)
            one.setdefault("chart", (None, None))
            cands.append(one)

    verdicts = _best_per_kind(cands, low=False)
    greys = _best_per_kind(cands, low=True)
    focus = None
    if verdicts:
        top = verdicts[0]
        metric = top.get("metric") or (top.get("chart", (None, None))[1] if top.get("chart") else None)
        focus = {"key": top["key"], "kind": top["kind"], "kw": top["kw"],
                 "metric": metric, "chart": top.get("chart") or (None, None)}
    return (verdicts[:5] + greys[:2], focus)
