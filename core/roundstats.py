"""Per-round facts of one player's match: KAST, multi-kill rounds, clutches, assists and
rounds won - over the whole match and per side (CT / T).

These are the scoreboard-style numbers the public stat sites lead with (KAST, Rating
1.0, 1vX clutches, 2K-5K rounds). Pure pandas over the parsed demo's death events and
round sides; core.matchstats caches the counts, core.aggregate turns them into rates
(weighted by rounds, never a mean of per-match percents).

Rules:
- assists are the scoreboard's (damage assists); flash assists are counted apart;
- a round is KAST when I killed an enemy, assisted a kill of one (flash too), survived, or my death
  was traded (my killer died to a teammate of mine within TRADE_S, same round);
- mk[n] counts the rounds with exactly n enemy kills (n = 0..5, 5+ folds into 5);
- a clutch starts the moment I am the last one alive on my side with X >= 1 enemies
  alive (X fixed at that moment); it is won when my side wins the round;
- every death counts for "alive" (suicides, the world, team kills too), only enemy
  kills count as kills."""

from __future__ import annotations

import pandas as pd

from core.model import TRADE_S, _safe_int
from core.openings import _enemy_kill_rows

__all__ = ["round_facts", "empty_facts", "players_facts", "rating1"]

_SIDES = ("CT", "T")

# HLTV Rating 1.0: the average player's kills, survived rounds and multi-kill points
# per round
R_KPR, R_SURV, R_MK = 0.679, 0.317, 1.277


def rating1(kills, died, rounds, mk) -> float | None:
    """HLTV Rating 1.0 from the counts: (kill rating + 0.7 x survival rating + multi-kill
    rating) / 2.7. ``mk``: the rounds with 1..5 kills. None without rounds."""
    if not rounds or rounds <= 0:
        return None
    mk1, mk2, mk3, mk4, mk5 = (float(x) for x in mk)
    kr = kills / rounds / R_KPR
    sr = (rounds - died) / rounds / R_SURV
    mr = (mk1 + 4 * mk2 + 9 * mk3 + 16 * mk4 + 25 * mk5) / rounds / R_MK
    return (kr + 0.7 * sr + mr) / 2.7


def empty_facts() -> dict:
    """The zero block: what a side (or a match) with no rounds holds."""
    return {
        "rounds": 0,
        "kast_rounds": 0,
        # the KAST components, counted apart (a round can hold several)
        "kast_k": 0,
        "kast_a": 0,
        "kast_s": 0,
        "kast_t": 0,
        "died_rounds": 0,
        "rounds_won": 0,
        "assists": 0,
        "flash_assists": 0,
        "mk": [0, 0, 0, 0, 0, 0],
        "clutches": {str(x): [0, 0] for x in range(1, 6)},
    }


def _all_deaths(demo) -> pd.DataFrame:
    """Every death of the live rounds with its 1-based round, sorted by tick."""
    d = demo.deaths
    need = {"tick", "user_steamid", "attacker_steamid", "total_rounds_played"}
    if not len(d) or not need <= set(d.columns):
        return pd.DataFrame(columns=["tick", "round", "victim", "killer"])
    out = pd.DataFrame(
        {
            "tick": pd.to_numeric(d["tick"], errors="coerce"),
            "round": d["total_rounds_played"].map(_safe_int) + 1,
            "victim": d["user_steamid"].astype(str),
            "killer": d["attacker_steamid"].astype(str),
        }
    )
    if "is_warmup_period" in d.columns:
        out = out[~d["is_warmup_period"].fillna(False).astype(bool).to_numpy()]
    return out.dropna(subset=["tick"]).sort_values("tick").reset_index(drop=True)


def _clutch_x(roster: dict, side: str, me: str, deaths: pd.DataFrame) -> int:
    """How many enemies were alive when I became my side's last player (0: no clutch)."""
    mates = {s for s, sd in roster.items() if sd == side and s != me}
    enemies = {s for s, sd in roster.items() if sd in _SIDES and sd != side}
    if not enemies:
        return 0
    if not mates:
        return len(enemies)  # alone from the start
    for v in deaths["victim"]:
        if v == me:
            return 0  # died before being the last one
        mates.discard(v)
        enemies.discard(v)
        if not enemies:
            return 0
        if not mates:
            return len(enemies)
    return 0


def _traded(me: str, side: str, my_death, deaths: pd.DataFrame, demo, rnd: int,
            win: int) -> bool:
    """My killer died to a teammate of mine within the trade window."""
    killer, t0 = my_death["killer"], int(my_death["tick"])
    if not killer or killer == me or killer in ("<NA>", "nan", "None"):
        return False
    later = deaths[
        (deaths["victim"] == killer)
        & (deaths["tick"] > t0)
        & (deaths["tick"] <= t0 + win)
    ]
    return any(
        k != me and demo.side_at(rnd, k) == side for k in later["killer"]
    )


def _prep(demo) -> tuple:
    """What every player's facts read: the rounds, the deaths and enemy kills by round."""
    rounds = sorted(int(r) for r in (demo.round_windows or {}))
    alld = _all_deaths(demo)
    ek = _enemy_kill_rows(demo)
    if len(ek):
        ek = ek.assign(
            _round=ek["round_idx"].astype(int) + 1,
            _killer=ek["attacker_steamid"].astype(str),
            _assist=(
                ek["assister_steamid"].astype(str)
                if "assister_steamid" in ek.columns
                else ""
            ),
            _flash=(
                ek["assistedflash"].fillna(False).astype(bool)
                if "assistedflash" in ek.columns
                else False
            ),
        )
    win = int(TRADE_S * demo.tickrate)
    by_round_d = dict(tuple(alld.groupby("round"))) if len(alld) else {}
    by_round_k = dict(tuple(ek.groupby("_round"))) if len(ek) else {}
    return rounds, by_round_d, by_round_k, alld.iloc[:0], win


def round_facts(demo, me_sid: str, winners: dict, keep=None, _pre=None) -> dict:
    """The match block plus {"CT": block, "T": block} (see empty_facts) for one player.
    ``winners``: core.openings.round_winners(demo) - {round: "CT" / "T"}. ``keep``:
    keep(round, sid) -> bool, the rounds to count (core.openings._round_side_keep)."""
    out = empty_facts()
    sides = {s: empty_facts() for s in _SIDES}
    rounds, by_round_d, by_round_k, empty_d, win = _pre or _prep(demo)
    for rnd in rounds:
        if keep is not None and not keep(rnd, me_sid):
            continue
        side = demo.side_at(rnd, me_sid)
        blocks = [out] + ([sides[side]] if side in sides else [])
        rk = by_round_k.get(rnd)
        rd = by_round_d.get(rnd, empty_d)
        kills = int((rk["_killer"] == me_sid).sum()) if rk is not None else 0
        helped = (rk["_assist"] == me_sid) if rk is not None else None
        # the scoreboard's assists leave the flash-only ones out; KAST counts both
        flash = int((helped & rk["_flash"]).sum()) if rk is not None else 0
        assists = int(helped.sum()) - flash if rk is not None else 0
        mine = rd[rd["victim"] == me_sid]
        died = len(mine) > 0
        traded = died and _traded(me_sid, side, mine.iloc[0], rd, demo, rnd, win)
        roster = {
            str(s): sd for s, sd in (demo.sides.get(rnd) or {}).items() if sd in _SIDES
        }
        cx = _clutch_x(roster, side, me_sid, rd) if me_sid in roster else 0
        won = winners.get(rnd) == side and side in _SIDES
        for b in blocks:
            b["rounds"] += 1
            b["kast_rounds"] += int(
                kills > 0 or assists > 0 or flash > 0 or not died or traded
            )
            b["kast_k"] += int(kills > 0)
            b["kast_a"] += int(assists > 0 or flash > 0)
            b["kast_s"] += int(not died)
            b["kast_t"] += int(died and traded)
            b["died_rounds"] += int(died)
            b["rounds_won"] += int(won)
            b["assists"] += assists
            b["flash_assists"] += flash
            b["mk"][min(kills, 5)] += 1
            if cx:
                cell = b["clutches"][str(min(cx, 5))]
                cell[0] += 1
                cell[1] += int(won)
    out["sides"] = sides
    return out


def players_facts(demo, sids, winners: dict, keep=None) -> dict:
    """{sid: round_facts block} for several players (the shared frames built once)."""
    pre = _prep(demo)
    return {str(s): round_facts(demo, str(s), winners, keep, _pre=pre) for s in sids}
