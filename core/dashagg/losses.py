"""Who fired first, conditional win rates and the lost-duel cause classifier."""

from __future__ import annotations

import numpy as np
import pandas as pd

from core.aggregate import BANDS, CS_SPEED, ERR_BAD_DEG, ERR_BINS


LOSS_CLASSIFIED_MIN = 0.6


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
    return float((_causes(lost) != "lowconf").sum()) / len(lost)


def _flag(row, key: str) -> bool:
    """A duel-row flag as a plain bool (absent / NA reads as False)."""
    v = row.get(key)
    if v is None or v is pd.NA or (isinstance(v, float) and pd.isna(v)):
        return False
    try:
        return bool(v)
    except TypeError:
        return False


def _causes(lost: pd.DataFrame) -> np.ndarray:
    """cause_of for every lost duel at once - the same rules in the same order."""

    def flag(key: str) -> np.ndarray:
        if key not in lost.columns:
            return np.zeros(len(lost), dtype=bool)
        return lost[key].fillna(False).astype(bool).to_numpy()

    def number(key: str) -> pd.Series:
        if key not in lost.columns:
            return pd.Series(np.nan, index=lost.index)
        return pd.to_numeric(lost[key], errors="coerce")

    opp = (lost["first"] == "opp").to_numpy() if "first" in lost.columns else np.zeros(len(lost), dtype=bool)
    bad_aim = (number("err") > ERR_BAD_DEG).to_numpy()
    moving = flag("rk") | (number("spd") > CS_SPEED).to_numpy()
    return np.select(
        [flag("lc"), flag("fl") | flag("sl"), opp, bad_aim, moving],
        ["lowconf", "blinded", "opponent_first", "bad_aim", "moving"],
        default="spray",
    )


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
    frame = pd.DataFrame({"cause": _causes(lost)})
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
