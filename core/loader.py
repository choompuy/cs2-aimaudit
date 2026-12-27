"""load_demo (the phases live in core/phases.py), state.json and the parsed-demo cache."""

from __future__ import annotations

import hashlib
import importlib.metadata
import math
import os
import re

import numpy as np
import pandas as pd
from demoparser2 import DemoParser

import store
from core.ids import fix_ids
from core.duel_detail import DUEL_WINDOW_S, sight_ticks
from core.model import NA, SIDE_PROPS, TEAMS, Demo, _round_col, _safe_int
from core.nades import blind_rows, held_at_death, nade_throws, util_damage
from core.phases import (
    _build_rounds,
    _drop_warmup,
    _exclude_preliminary,
    _filter_gun_events,
    _parse_events_frames,
    _parse_mouse,
    _parse_players,
    _parse_tick_table,
    _parse_totals,
    _round_by_window,
)

__all__ = ["load_demo", "load_demo_cached", "load_state", "save_state"]


# ------------------------------------------------------------ app state
def load_state() -> dict:
    """Load the local state file; {} when missing or unreadable."""
    return store.read_json(store.state_path())


def save_state(d: dict) -> None:
    """Atomically save the state file; silent when the data folder is read-only."""
    store.write_json(store.state_path(), d)


def _parse_ranks(parser, flookup, name_to_sid) -> dict:
    """Last reported matchmaking rank per player, when the demo includes it."""
    try:
        rows = parser.parse_event("rank_update")
    except Exception:  # noqa: BLE001 - optional event on older demos
        return {}
    if not isinstance(rows, pd.DataFrame) or rows.empty or "user_steamid" not in rows:
        return {}
    rows = rows.copy()
    rows["sid"] = fix_ids(
        rows["user_steamid"], flookup,
        rows["user_name"] if "user_name" in rows else None, name_to_sid,
    )
    ranks = {}
    for row in rows.sort_values("tick" if "tick" in rows else "sid").to_dict("records"):
        sid = row["sid"]
        if sid in (NA, None):
            continue
        try:
            kind = int(row["rank_type_id"])
            old, new = int(row["rank_old"]), int(row["rank_new"])
            change = float(row.get("rank_change") or 0)
            wins = int(row.get("num_wins") or 0)
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if kind not in (11, 12) or new <= 0 or not math.isfinite(change):
            continue
        ranks[str(sid)] = {"type": kind, "old": old, "new": new, "change": change,
                           "wins": wins}
    return ranks


def _parse_round_sides(
    parser, frames: list[pd.DataFrame], flookup: dict, name_to_sid: dict
) -> dict[int, dict[str, str]]:
    """{round: {sid: side}} from team_num at one tick per round: parse_player_info's team
    is the one at the END of the match. {} when the prop is unavailable."""

    per_round: dict[int, int] = {}  # round(1-based) -> representative tick
    for df in frames:
        if (
            not len(df)
            or "total_rounds_played" not in df.columns
            or "tick" not in df.columns
        ):
            continue
        r = _round_col(df)
        tk = pd.to_numeric(df["tick"], errors="coerce")
        ok = (r >= 0) & tk.notna()
        for ri, tick in zip(r[ok], tk[ok], strict=True):
            ri = int(ri) + 1
            t = int(tick)
            if ri not in per_round or t < per_round[ri]:
                per_round[ri] = t
    if not per_round:
        return {}
    try:
        sd = parser.parse_ticks(SIDE_PROPS, ticks=sorted(per_round.values()))
    except Exception:  # noqa: BLE001 - unknown prop on old parser versions
        return {}
    if sd is None or "team_num" not in getattr(sd, "columns", []) or not len(sd):
        return {}
    sd = sd.copy()
    sd["steamid"] = fix_ids(
        sd["steamid"],
        flookup,
        sd["name"] if "name" in sd.columns else None,
        name_to_sid,
    )
    tick_to_round = {t: r for r, t in per_round.items()}
    out: dict[int, dict[str, str]] = {}
    for row in sd.itertuples(index=False):
        ri = tick_to_round.get(int(row.tick))
        sid = getattr(row, "steamid", NA)
        if ri is None or sid in (NA, None):
            continue
        side = TEAMS.get(_safe_int(row.team_num), "?")
        out.setdefault(ri, {})[sid] = side
    return out


def load_demo(path: str, progress=None) -> Demo:
    """Parse a demo into the Demo container, phase by phase."""
    say = progress or (lambda *a, **k: None)
    p = DemoParser(path)

    say("players")
    players, flookup, name_to_sid, header = _parse_players(p)

    say("events")
    ev, deaths, fires, hurts = _parse_events_frames(p, flookup, name_to_sid)

    deaths, fires, hurts, warmup_rows = _drop_warmup(deaths, fires, hurts)
    (
        deaths,
        fires,
        hurts,
        excluded,
        live_start,
        fe_rows,
    ) = _exclude_preliminary(ev, deaths, fires, hurts, warmup_rows)
    fires, hurts, nade_fires, nade_hurts = _filter_gun_events(
        players, deaths, fires, hurts
    )
    blinds_raw = ev.get("player_blind")

    td, _ticks_list, tickrate = _parse_tick_table(
        p, fires, flookup, name_to_sid, header, say, blinds=blinds_raw
    )
    mouse = _parse_mouse(p, fires, flookup, name_to_sid)
    totals = _parse_totals(p, deaths, fires, hurts, flookup, name_to_sid)
    round_windows, round_info = _build_rounds(
        p, deaths, fires, hurts, fe_rows, live_start, tickrate
    )
    _round_by_window(round_windows, deaths, fires, hurts)
    # per-round sides (halftime swap), see _parse_round_sides
    sides = _parse_round_sides(p, [deaths, fires, hurts], flookup, name_to_sid)
    # the utility frames (core.nades): only the ticks of the played rounds count
    nades = nade_throws(nade_fires, round_windows)
    util_hurts = util_damage(nade_hurts, round_windows)
    blinds = blind_rows(blinds_raw, round_windows)
    held = held_at_death(p, deaths, flookup, name_to_sid, round_windows)
    sight = _parse_sight(p, deaths, flookup, name_to_sid, tickrate)
    return Demo(
        path,
        header,
        players,
        deaths,
        fires,
        hurts,
        td,
        excluded,
        tickrate,
        sides,
        totals=totals,
        mouse=mouse,
        round_windows=round_windows,
        round_info=round_info,
        nades=nades,
        util_hurts=util_hurts,
        blinds=blinds,
        held=held,
        ranks=_parse_ranks(p, flookup, name_to_sid),
        sight=sight,
    )


def _parse_sight(p, deaths, flookup, name_to_sid, tickrate: int) -> dict:
    """When the two sides of each kill had each other in view before it:
    (death tick, observer, target) -> ticks. Empty when the demo lacks the property."""
    if not len(deaths) or not {"tick", "attacker_steamid", "user_steamid"} <= set(deaths.columns):
        return {}
    pairs: dict[int, list[tuple[str, str]]] = {}
    for tick, attacker, victim in zip(deaths["tick"], deaths["attacker_steamid"], deaths["user_steamid"], strict=True):
        pairs.setdefault(int(tick), []).append((str(attacker), str(victim)))
    wanted = sight_ticks(pairs, tickrate)
    if not wanted:
        return {}
    try:
        state = p.parse_ticks(["approximate_spotted_by"], ticks=wanted)
    except Exception:  # noqa: BLE001 - old parser / prop unavailable
        return {}
    if state is None or not len(state) or "approximate_spotted_by" not in state.columns:
        return {}
    ids = fix_ids(state["steamid"], flookup, state["name"] if "name" in state.columns else None, name_to_sid)
    spotters: dict[tuple[int, str], set[str]] = {}
    for tick, sid, by in zip(state["tick"], ids, state["approximate_spotted_by"], strict=True):
        if isinstance(by, (list, tuple, set, np.ndarray)) and len(by):
            spotters[(int(tick), str(sid))] = {str(int(x)) for x in by}
    window = int(DUEL_WINDOW_S * tickrate)
    sight: dict[tuple[int, str, str], list[int]] = {}
    for death, duels in pairs.items():
        ticks = [t for t in wanted if death - window <= t <= death]
        for attacker, victim in duels:
            for observer, target in ((attacker, victim), (victim, attacker)):
                seen = [t for t in ticks if observer in spotters.get((t, target), ())]
                if seen:
                    sight[(death, observer, target)] = seen
    return sight


def _parse_version() -> str:
    """The demoparser2 version plus a hash of the core package: a cached parse is never
    used after the parser or the parsing code changed."""
    try:
        h = hashlib.sha1()
        import glob as _glob

        for _f in sorted(_glob.glob(os.path.join(os.path.dirname(__file__), "*.py"))):
            with open(_f, "rb") as fh:
                h.update(os.path.basename(_f).encode())
                h.update(fh.read())
        code = h.hexdigest()[:8]
    except OSError:
        code = "nocode"
    try:
        dp = importlib.metadata.version("demoparser2")
    except importlib.metadata.PackageNotFoundError:
        dp = "x"
    return re.sub(r"[^\w.\-]", "_", f"f1-{dp}-{code}")


PARSE_VERSION = _parse_version()


def load_demo_cached(path: str, progress=None) -> tuple[Demo, bool]:
    """load_demo through the disk cache: (demo, from_cache). Only library demos are cached;
    any problem with the cache means parsing again."""
    cached = store.read_parsed(path, PARSE_VERSION)
    if isinstance(cached, Demo):
        return cached, True
    demo = load_demo(path, progress=progress)
    store.write_parsed(path, PARSE_VERSION, demo)
    return demo, False
