"""Global shot/duel filters and the round/half/pistol structure."""

from __future__ import annotations

import operator
from dataclasses import dataclass
from functools import reduce

import pandas as pd

from core.model import weapon_class

__all__ = [
    "Filters", "ROUNDS_PER_HALF", "apply_filters", "halves_from_sides", "pistol_rounds",
    "round_bounds",
]


@dataclass
class Filters:
    """Global filter applied to shots/duels/hurts before any metric."""

    weapons: set[str] | None = None  # exact weapon names (norm_weapon form)
    classes: set[str] | None = None  # rifle, sniper, smg, pistol, ...
    rounds: tuple[int, int] | None = None  # inclusive 1-based round range
    rounds_set: set[int] | None = None  # exact rounds (pistol rounds preset)
    side: str | None = None  # "T" / "CT" (the player's side in that round)
    results: set[str] | None = None  # {"kill", "death"} (duels_for frames)
    dist: tuple[float, float] | None = None  # inclusive distance range

    def empty(self) -> bool:
        return not any(
            (
                self.weapons,
                self.classes,
                self.rounds,
                self.rounds_set,
                self.side,
                self.results,
                self.dist,
            )
        )


# MR12 (current CS2): halves of 12 rounds, overtime starts at round 25.
ROUNDS_PER_HALF = 12


def _swap_bounds(sides: dict, rounds: list[int]) -> list[int]:
    """Rounds where (almost) every player swapped sides relative to the previous round."""
    bounds = []
    for prev, cur in zip(rounds, rounds[1:], strict=False):
        if cur != prev + 1:
            continue
        known = swapped = 0
        for sid, s_prev in sides[prev].items():
            s_cur = sides[cur].get(sid)
            if s_prev in ("T", "CT") and s_cur in ("T", "CT"):
                known += 1
                swapped += s_prev != s_cur
        if known >= 2 and swapped >= 0.75 * known:
            bounds.append(cur)
    return bounds


def halves_from_sides(sides: dict, n_rounds: int) -> list[tuple[int, int]]:
    """Inclusive (lo, hi) round ranges of the halves: a boundary is a round where (almost)
    every player swapped sides. [] when no full swap is found. Only consecutive known
    rounds are compared: across a gap the swap position is unknowable."""
    rounds = sorted(r for r in sides or () if isinstance(r, int) and r >= 1)
    bounds = _swap_bounds(sides, rounds) if rounds else []
    if not bounds:
        return []
    n = max(int(n_rounds), 1)
    out = []
    lo = rounds[0]
    for b in [*bounds, n + 1]:
        hi = min(b - 1, n)
        if lo <= hi:
            out.append((lo, hi))
        lo = b
    return out


def round_bounds(n_rounds: int, preset: str, halves=None) -> tuple[int, int]:
    """Inclusive round range of a preset ('all', 'first', 'second', 'ot') from `halves`,
    else MR12 (1-12, 13-24, 25+). Beyond the match: an empty range (lo > hi)."""

    n = max(int(n_rounds), 1)
    if halves:
        if preset == "first":
            lo, hi = halves[0]
        elif preset == "second" and len(halves) >= 2:
            lo, hi = halves[1]
        elif preset == "ot" and len(halves) >= 3:
            lo, hi = halves[2][0], n
        else:  # 'all' / anything unknown
            lo, hi = 1, n
        hi = max(lo, min(hi, n))
        return (lo, hi)
    if preset == "first":
        lo, hi = 1, ROUNDS_PER_HALF
    elif preset == "second":
        lo, hi = ROUNDS_PER_HALF + 1, 2 * ROUNDS_PER_HALF
    elif preset == "ot":
        lo, hi = 2 * ROUNDS_PER_HALF + 1, max(n, 2 * ROUNDS_PER_HALF + 1)
    else:  # 'all' / anything unknown
        lo, hi = 1, n
    hi = max(lo, min(hi, n))
    return (lo, hi)


def pistol_rounds(n_rounds: int, halves=None) -> set[int]:
    """First round of each half incl. overtime (MR12 without `halves`)."""
    if halves:
        return {lo for lo, hi in halves if lo <= max(int(n_rounds), 1)}
    return {
        r for r in range(1, max(int(n_rounds), 1) + 1) if (r - 1) % ROUNDS_PER_HALF == 0
    }


def _weapon_mask(df: pd.DataFrame, f: Filters) -> pd.Series | None:
    """Weapons and classes combine as a UNION."""
    if "weapon" not in df.columns or not len(df):
        return None
    parts: list[pd.Series] = []
    if f.weapons:
        parts.append(df["weapon"].isin(f.weapons))
    if f.classes:
        parts.append(df["weapon"].map(weapon_class).isin(f.classes))
    if not parts:
        return None
    return reduce(operator.or_, parts)


def _side_mask(df: pd.DataFrame, side: str) -> pd.Series | None:
    if "my_side" in df.columns:
        return df["my_side"] == side
    if {"killer_side", "victim_side"}.issubset(df.columns):
        return (df["killer_side"] == side) | (df["victim_side"] == side)
    if "side" in df.columns:
        return df["side"] == side
    return None


def _dist_mask(df: pd.DataFrame, dist: tuple[float, float]) -> pd.Series | None:
    dcol = next((c for c in ("dist", "distance") if c in df.columns), None)
    if dcol is None:
        return None
    d = pd.to_numeric(df[dcol], errors="coerce")
    return (d >= dist[0]) & (d <= dist[1])


def _masks(df: pd.DataFrame, f: Filters):
    """The filter's cuts in the order they are applied; a cut that does not apply to
    this frame's columns yields None."""
    yield _weapon_mask(df, f)
    if f.rounds is not None and "round" in df.columns:
        yield (df["round"] >= f.rounds[0]) & (df["round"] <= f.rounds[1])
    if f.rounds_set and "round" in df.columns:
        yield df["round"].isin(f.rounds_set)
    if f.side is not None:
        yield _side_mask(df, f.side)
    if f.results is not None and "result" in df.columns:
        yield df["result"].isin(f.results)
    if f.dist is not None:
        yield _dist_mask(df, f.dist)


def _cut(df: pd.DataFrame | None, f: Filters) -> pd.DataFrame | None:
    """The filters are row-wise, so every cut is a mask over the whole frame."""
    if df is None or not len(df):
        return df.copy() if df is not None else None
    masks = [m for m in _masks(df, f) if m is not None]
    return (df[reduce(operator.and_, masks)] if masks else df).copy()


def apply_filters(
    shots: pd.DataFrame,
    duels: pd.DataFrame,
    hurts: pd.DataFrame | None = None,
    f: Filters | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame | None]:
    """Cut shots / duels / hurts by the filter; None/empty selections do not constrain. Raw
    duels keep a row when EITHER role matches the side; hurts come from hurts_table."""

    if f is None or f.empty():
        return (
            shots.copy(),
            duels.copy() if duels is not None else pd.DataFrame(),
            hurts.copy() if hurts is not None else None,
        )
    return _cut(shots, f), _cut(duels, f), _cut(hurts, f)
