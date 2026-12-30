"""Per-player utility numbers of a match (the Utility tab): grenades thrown by kind,
flashes (enemies and teammates blinded, blind time, flash assists), grenade damage
to enemies and teammates, and the utility still carried at death.

Reads the frames core.nades built (demo.nades / blinds / util_hurts / held). Like the
K/D, every number follows the round range and the side of a core.Filters (the rounds
the player spent on that side), never the weapon / distance filters.

Rules:
- a flash counts on a player blinded for at least FLASH_MIN_S, alive at that moment;
 the thrower blinding himself counts for nobody;
- enemy / teammate is the sides of that round (a halftime swap is no team change);
- unused utility is what a player carried at his death (survivors keep theirs for
 the next round: that is not wasted)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from core.nades import KINDS
from core.openings import _enemy_kill_rows, _round_side_keep

if TYPE_CHECKING:
    from core.filters import Filters
    from core.model import Demo

__all__ = ["FLASH_MIN_S", "utility_table", "utility_known"]

FLASH_MIN_S = 0.5

_COLS = (
    ["sid", "rounds"]
    + list(KINDS)
    + [
        "thrown", "enemies_flashed", "enemy_blind_s", "team_flashed", "team_blind_s",
        "flash_assists", "he_dmg", "fire_dmg", "util_dmg", "team_util_dmg",
        "deaths_held", "unused", "unused_value", "unused_values",
    ]
)


def utility_known(demo: Demo) -> bool:
    """The demo was parsed with the utility frames (an older cached parse was not)."""
    return getattr(demo, "nades", None) is not None


def _keep_mask(df: pd.DataFrame, col: str, keep) -> np.ndarray:
    if keep is None or not len(df):
        return np.ones(len(df), dtype=bool)
    return np.array([keep(int(r), s) for r, s in zip(df["round"], df[col], strict=True)], dtype=bool)


def _sides(demo, df: pd.DataFrame, a: str, b: str) -> tuple[pd.Series, pd.Series]:
    """The sides of columns ``a`` and ``b`` in each row's round."""
    sa = pd.Series(
        [demo.side_at(int(r), s) for r, s in zip(df["round"], df[a], strict=True)],
        index=df.index, dtype=object,
    )
    sb = pd.Series(
        [demo.side_at(int(r), s) for r, s in zip(df["round"], df[b], strict=True)],
        index=df.index, dtype=object,
    )
    return sa, sb


def _alive_blinds(demo, bl: pd.DataFrame) -> pd.DataFrame:
    """The blinds of players still alive (a dead player's spectator view is no flash)."""
    d = demo.deaths
    if not len(bl) or not len(d) or not {"tick", "user_steamid"} <= set(d.columns):
        return bl
    died = (
        pd.DataFrame({"victim": d["user_steamid"].astype(str), "died": pd.to_numeric(d["tick"], errors="coerce")})
        .dropna()
        .groupby("victim")["died"]
        .apply(list)
        .to_dict()
    )
    ws = demo.round_windows or {}

    def alive(row) -> bool:
        lo = ws.get(int(row.round), (None, None))[0]
        return all(not ((lo is None or t >= lo) and t < row.tick) for t in died.get(row.victim, ()))

    return bl[[alive(r) for r in bl.itertuples(index=False)]]


def _rounds_of(demo, sid: str, keep) -> int:
    rs = demo.round_windows or {}
    if keep is None:
        return len(rs)
    return sum(1 for r in rs if keep(int(r), sid))


def _enemy_mask(sa: pd.Series, sv: pd.Series) -> pd.Series:
    return (sa != sv) & sa.isin(["CT", "T"]) & sv.isin(["CT", "T"])


def _add(out: dict, sid, key: str, value) -> None:
    """out[sid][key] += value, for the players the table knows."""
    if sid in out:
        out[sid][key] += value


def _count_throws(out: dict, demo, keep) -> None:
    nd = demo.nades
    if not len(nd):
        return
    nd = nd[_keep_mask(nd, "sid", keep)]
    for (s, k), n in nd.groupby(["sid", "kind"]).size().items():
        _add(out, s, k, int(n))


def _count_flashes(out: dict, demo, keep) -> None:
    bl = demo.blinds if demo.blinds is not None else pd.DataFrame()
    if len(bl):
        bl = bl[(bl["dur"] >= FLASH_MIN_S) & (bl["attacker"] != bl["victim"])]
        bl = bl[_keep_mask(bl, "attacker", keep)]
        bl = _alive_blinds(demo, bl)
    if not len(bl):
        return
    sa, sv = _sides(demo, bl, "attacker", "victim")
    enemy = _enemy_mask(sa, sv)
    team = (sa == sv) & sa.isin(["CT", "T"])
    for name, mask, secs in (
        ("enemies_flashed", enemy, "enemy_blind_s"),
        ("team_flashed", team, "team_blind_s"),
    ):
        g = bl[mask].groupby("attacker")["dur"]
        for s, n in g.size().items():
            _add(out, s, name, int(n))
        for s, v in g.sum().items():
            _add(out, s, secs, float(v))


def _count_flash_assists(out: dict, demo, keep) -> None:
    ek = _enemy_kill_rows(demo)
    if not (len(ek) and {"assister_steamid", "assistedflash"} <= set(ek.columns)):
        return
    fa = ek[ek["assistedflash"].fillna(False).astype(bool)]
    fa = fa.assign(round=fa["round_idx"].astype(int) + 1, sid=fa["assister_steamid"].astype(str))
    fa = fa[_keep_mask(fa, "sid", keep)]
    for s, n in fa.groupby("sid").size().items():
        _add(out, s, "flash_assists", int(n))


def _count_util_damage(out: dict, demo, keep) -> None:
    uh = demo.util_hurts if demo.util_hurts is not None else pd.DataFrame()
    if len(uh):
        uh = uh[_keep_mask(uh, "attacker", keep)]
    if not len(uh):
        return
    sa, sv = _sides(demo, uh, "attacker", "victim")
    enemy = _enemy_mask(sa, sv)
    for (s, k), v in uh[enemy].groupby(["attacker", "kind"])["dmg"].sum().items():
        _add(out, s, "he_dmg" if k == "he" else "fire_dmg", float(v))
    for s, v in uh[~enemy & (sa == sv)].groupby("attacker")["dmg"].sum().items():
        _add(out, s, "team_util_dmg", float(v))


def _count_held(out: dict, demo, sids: list[str], keep) -> None:
    """Utility still carried at death; unknown (NaN) when the demo has no inventories."""
    held = demo.held
    if held is None:
        for s in sids:
            out[s]["deaths_held"] = out[s]["unused"] = out[s]["unused_value"] = np.nan
        return
    if not len(held):
        return
    hd = held[_keep_mask(held, "sid", keep)]
    cnt = hd[[*KINDS, "incendiary"]].sum(axis=1)
    g = hd.assign(_n=cnt).groupby("sid")
    for s, row in g.agg(deaths_held=("_n", "size"), unused=("_n", "sum"), unused_value=("value", "sum")).iterrows():
        if s in out:
            out[s].update(row.to_dict())
    for s, vals in hd.groupby("sid")["value"]:
        if s in out:
            out[s]["unused_values"] = [float(v) for v in vals]


def utility_table(demo: Demo, f: Filters | None = None) -> pd.DataFrame:
    """One row per player (sid + the _COLS counts; NaN = unknown). Empty when the
 demo carries no utility frames (see utility_known)."""
    if not utility_known(demo):
        return pd.DataFrame(columns=_COLS)
    keep = _round_side_keep(demo, f)
    sids = [str(s) for s in demo.players["sid"]]
    out = {s: dict.fromkeys(_COLS[1:], 0.0) for s in sids}
    for s in sids:
        out[s]["rounds"] = _rounds_of(demo, s, keep)

    _count_throws(out, demo, keep)
    _count_flashes(out, demo, keep)
    _count_flash_assists(out, demo, keep)
    _count_util_damage(out, demo, keep)
    _count_held(out, demo, sids, keep)

    df = pd.DataFrame([{"sid": s, **v} for s, v in out.items()], columns=_COLS)
    df["thrown"] = df[list(KINDS)].sum(axis=1)
    df["util_dmg"] = df["he_dmg"] + df["fire_dmg"]
    for c in ("rounds", *KINDS, "thrown", "enemies_flashed", "team_flashed", "flash_assists"):
        df[c] = df[c].astype(int)
    return df
