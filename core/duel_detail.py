"""One player's duels in detail: what each side did in the seconds before the kill.

Reaction and time to damage count from the moment the opponent came into view, as the
game marks it (approximate_spotted_by). The mark is coarse, so both are estimates."""

from __future__ import annotations

import numpy as np
import pandas as pd

DUEL_WINDOW_S = 3.0  # the duel window of core.duels
SIGHT_STEP = 4  # ticks between visibility samples
_GAP = 16  # a shorter loss of sight does not end the glimpse
_STALE = 32  # seen longer ago than this before the shot: not the same contact


def sight_ticks(death_ticks, tickrate: int, window_s: float = DUEL_WINDOW_S) -> list[int]:
    """The ticks visibility is read at: every few ticks of the window before each death."""
    window = int(window_s * tickrate)
    return sorted({t for death in death_ticks for t in range(max(int(death) - window, 0), int(death) + 1, SIGHT_STEP)})


def spotted_since(seen: list[int], at: int, window_start: int) -> int | None:
    """The tick the contact that was running at `at` began; None when there was none, or
    when it was already running as the window opened (nothing to react to)."""
    before = [t for t in seen if t <= at]
    if not before or at - before[-1] > _STALE:
        return None
    since = before[-1]
    for tick in reversed(before[:-1]):
        if since - tick > _GAP:
            break
        since = tick
    return None if since <= window_start + SIGHT_STEP else since


def _ms(start: int | None, end, tickrate: int) -> int | None:
    if start is None or end is None or pd.isna(end) or end < start:
        return None
    return round((float(end) - start) / tickrate * 1000)


def _number(value, digits: int = 1) -> float | None:
    return None if value is None or pd.isna(value) else round(float(value), digits)


def _side(demo, row, prefix: str, me: str, them: str, shots_at: dict, hurts: pd.DataFrame, window_s: float) -> dict:
    """What `me` did against `them` in the duel that ended at row["tick"]."""
    rate = demo.tickrate
    death = int(row["tick"])
    window = int(window_s * rate)
    first = row.get(f"{prefix}_first_tick")
    first = None if first is None or pd.isna(first) else int(first)
    hits = hurts[(hurts["attacker"] == me) & (hurts["victim"] == them) & (hurts["tick"] > death - window) & (hurts["tick"] <= death)]
    first_hit = int(hits["tick"].min()) if len(hits) else None
    shot = shots_at.get((me, first))
    seen = demo.sight.get((death, me, them), [])
    since = spotted_since(seen, first if first is not None else death, death - window)
    return {
        "reaction_ms": _ms(since, first, rate),
        "damage_ms": _ms(since, first_hit, rate),
        "aim_err": _number(row.get(f"{prefix}_err")),
        "speed": _number(row.get(f"{prefix}_speed"), 0),
        "stop": (shot or {}).get("stop") or None,
        "counter_strafe": bool(shot["counter_strafe"]) if shot and pd.notna(shot.get("counter_strafe")) else None,
        "shots": int(row.get(f"{prefix}_shots_raw") or 0),
        "hits": len(hits),
        "damage": int(min(hits["damage"].sum(), 100)) if len(hits) else 0,
    }


def duel_details(
    demo, player: str, duels: pd.DataFrame, shots: pd.DataFrame, hurts: pd.DataFrame, window_s: float = DUEL_WINDOW_S
) -> list[dict]:
    """One row per duel of `player` (a core.duels_for frame), both sides side by side."""
    if not player or not len(duels):
        return []
    shots_at = {(str(s["sid"]), int(s["tick"])): s for s in shots.to_dict("records")} if len(shots) else {}
    dealt = pd.DataFrame(
        {
            "tick": pd.to_numeric(hurts.get("tick"), errors="coerce"),
            "attacker": hurts.get("attacker_steamid", pd.Series(dtype=str)).astype(str),
            "victim": hurts.get("user_steamid", pd.Series(dtype=str)).astype(str),
            "damage": pd.to_numeric(hurts.get("dmg_health"), errors="coerce"),
        }
    )
    out = []
    for row in duels.to_dict("records"):
        opponent = str(row["opponent"])
        out.append(
            {
                "round": int(row["round"]),
                "tick": int(row["tick"]),
                "result": row["result"],
                "opponent": opponent,
                "weapon": row.get("weapon"),
                "opp_weapon": row.get("opp_weapon"),
                "headshot": bool(row.get("headshot")),
                "distance": _number(row.get("distance"), 0),
                "first": row.get("first"),
                "place": row.get("opp_zone") or None,
                "flags": [name for name in ("noscope", "thrusmoke", "attackerblind", "penetrated") if _flag(row.get(name))],
                "me": _side(demo, row, "my", player, opponent, shots_at, dealt, window_s),
                "them": _side(demo, row, "opp", opponent, player, shots_at, dealt, window_s),
            }
        )
    return out


def _flag(value) -> bool:
    return bool(value) and not (isinstance(value, float) and np.isnan(value))
