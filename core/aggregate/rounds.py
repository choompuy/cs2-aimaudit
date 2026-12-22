"""Round-level blocks: clutches, multi-kills, form and records."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .view import View
from .frames import _CLUTCH_X
from .metrics import _col, _sum, rating_rows


def clutches(view: View) -> pd.DataFrame:
    """1v1..1v5 of the view: attempts, wins and the win share per enemy count."""
    rows = []
    for x in _CLUTCH_X:
        att, won = _sum(view.matches, f"c{x}_att"), _sum(view.matches, f"c{x}_won")
        rows.append(
            {"x": x, "att": int(att), "won": int(won),
             "pct": 100.0 * won / att if att else np.nan}
        )
    return pd.DataFrame(rows)


def multikills(view: View) -> dict:
    """The rounds with 1-5 enemy kills over the view, and the rounds played."""
    return {
        "rounds": int(_sum(view.matches, "rounds")),
        "k": {n: int(_sum(view.matches, f"mk{n}")) for n in range(1, 6)},
    }


def _streaks(results: list) -> tuple[tuple[str, int] | None, int]:
    """(the current streak (result, length) at the end of the list, the longest win
 streak anywhere in it); ties break a streak, unknown results are skipped."""
    known = [r for r in results if r in ("win", "loss", "tie")]
    cur = None
    if known:
        last, n = known[-1], 0
        for r in reversed(known):
            if r != last:
                break
            n += 1
        cur = (last, n)
    best = run = 0
    for r in known:
        run = run + 1 if r == "win" else 0
        best = max(best, run)
    return cur, best


def form(view: View, n: int = 10) -> dict:
    """The recent form: the last n results (oldest first, with map / score / demo id),
 the W-L-T counts of the view, the current streak and the longest win streak."""
    m = view.matches
    if not len(m):
        return {"last": [], "w": 0, "l": 0, "t": 0, "streak": None, "best_streak": 0}
    res = [r if isinstance(r, str) else None for r in m["result"]]
    cur, best = _streaks(res)
    tail = m.iloc[-n:]
    return {
        "last": [
            {"result": r if isinstance(r, str) else None, "map": mp, "score": sc,
             "demo_id": did}
            for r, mp, sc, did in zip(
                tail["result"], tail["map"], tail["score"], tail["demo_id"], strict=True
            )
        ],
        "w": res.count("win"),
        "l": res.count("loss"),
        "t": res.count("tie"),
        "streak": cur,
        "best_streak": best,
    }


_RECORDS = (
    # (record id, value column, "high"/"low")
    ("rating", "rating", "high"),
    ("kills", "kills", "high"),
    ("adr", "adr", "high"),
    ("kast", "kast", "high"),
    ("hs_pct", "hs_pct", "high"),
)


def records(view: View) -> list[dict]:
    """Personal bests inside the view: the single match with the highest rating,
 kills, ADR, KAST and HS% (HS% needs 5+ kills), each with where and when."""
    m = view.matches
    if not len(m):
        return []
    frame = m.assign(
        rating=rating_rows(m),
        kast=100.0 * _col(m, "kast_rounds") / _col(m, "rounds").where(
            _col(m, "rounds") > 0, np.nan
        ),
    )
    out = []
    for rid, col, _best in _RECORDS:
        vals = _col(frame, col)
        if rid == "hs_pct":
            vals = vals.where(_col(frame, "kills") >= 5)
        if not vals.notna().any():
            continue
        i = vals.idxmax()
        r = frame.loc[i]
        out.append(
            {
                "id": rid, "value": float(vals[i]), "map": r["map"],
                "played_at": r["played_at"], "score": r["score"],
                "demo_id": r["demo_id"],
            }
        )
    _cur, best = _streaks([x if isinstance(x, str) else None for x in m["result"]])
    if best:
        out.append({"id": "win_streak", "value": float(best), "map": None,
                    "played_at": None, "score": None, "demo_id": None})
    return out
