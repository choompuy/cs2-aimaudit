"""Radar helpers, kill points and the tick-level timeline / duel / replay data."""

from __future__ import annotations

import os
import struct
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from demoparser2 import DemoParser
import store

from core.model import (
    ALIVE_PROPS,
    BTN_NAMED,
    BUTTONS,
    DUCK_DROP,
    Demo,
    EYE_STAND,
    HEAD_STAND,
    NA,
    POS,
    STATE_KEY_PROPS,
    TICKRATE,
    _decode_buttons,
    _safe_int,
    _speed_from_positions,
    _zone,
    norm_weapon,
)

from core.filters import apply_filters

from core.ids import _norm_alive, build_id_lookup, fix_ids
from core.openings import _enemy_kill_rows
from core.phases import _parse_ticks_tiered, tickrate_from_header

if TYPE_CHECKING:
    # for the annotations only
    from core.filters import Filters

__all__ = [
    "ECONOMY_PROPS", "KILL_POINT_COLS", "kill_points", "load_radar", "on_lower_level",
    "radar_roots", "duel_telemetry", "round_duels", "round_replay_data",
    "timeline_data", "world_to_radar",
]


def _timeline_speed(df: pd.DataFrame, tickrate: int = TICKRATE) -> pd.DataFrame:
    """`speed` over a contiguous tick window; gaps, teleports and dead rows are NaN."""

    df = df.copy()
    if "speed" not in df.columns:
        df["speed"] = np.nan
    if not len(df) or not {"X", "Y", "tick"}.issubset(df.columns):
        return df
    d = df.sort_values("tick", kind="stable")
    dt = d["tick"].astype(float).diff()
    v = _speed_from_positions(d, dt, d["X"].diff(), d["Y"].diff(), tickrate)
    if "is_alive" in d.columns:
        v = v.where(d["is_alive"].astype(bool))
    d["speed"] = v
    return d


# ------------------------------------------------------------ radar map
RADAR_SIZE = 1024  # awpy-data radars are square; calibration is for this size


def radar_roots() -> list[str]:
    """Folders that may hold radars, best first: $AIMAUDIT_RADAR_DIR, then the data folder.
    Nothing outside the app folder, nothing is downloaded."""
    roots: list[str] = []
    env = os.environ.get("AIMAUDIT_RADAR_DIR")
    if env:
        roots.append(os.path.abspath(os.path.expanduser(env)))
    roots.append(store.radars_dir())
    return roots


def _png_size(path: str) -> int | None:
    """Side length of a square PNG from its header, None when unreadable."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(24)
    except OSError:
        return None
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h = struct.unpack(">II", head[16:24])
    return int(w) if w == h and w > 0 else None


def _radar_png(root: str, name: str) -> str | None:
    """The radar PNG of `name` under a radar root (radars/ subfolder or the
    root itself)."""
    for sub in ("radars", ""):
        q = os.path.join(root, sub, f"{name}.png")
        if os.path.isfile(q):
            return q
    return None


def load_radar(map_name: str) -> dict | None:
    """Radar of a map: {"png", "lower_png", "size", "pos_x", "pos_y", "scale", "lower":
    (z_min, z_max) | None}, or None without calibration or image."""
    if not map_name:
        return None
    for root in radar_roots():
        meta = store.read_json(os.path.join(root, "map_data.json")).get(map_name)
        if not isinstance(meta, dict):
            continue
        try:
            pos_x, pos_y = float(meta["pos_x"]), float(meta["pos_y"])
            scale = float(meta["scale"])
        except (KeyError, TypeError, ValueError):
            continue
        if not scale > 0:
            continue

        png = _radar_png(root, map_name)
        if not png:
            continue
        lower_png, lower = _radar_png(root, f"{map_name}_lower"), None
        sec = (meta.get("verticalsections") or {}).get("lower")
        if lower_png and isinstance(sec, dict):
            try:
                lower = (float(sec["AltitudeMin"]), float(sec["AltitudeMax"]))
            except (KeyError, TypeError, ValueError):
                lower = None
        return {
            "png": png,
            "lower_png": lower_png if lower else None,
            "size": _png_size(png) or RADAR_SIZE,
            "pos_x": pos_x,
            "pos_y": pos_y,
            "scale": scale,
            "lower": lower,
        }
    return None


def world_to_radar(x, y, radar: dict):
    """World (X, Y) -> pixel (px, py) of the radar image, y down. Vectorised."""
    k = radar["size"] / RADAR_SIZE
    px = (np.asarray(x, dtype=float) - radar["pos_x"]) / radar["scale"] * k
    py = (radar["pos_y"] - np.asarray(y, dtype=float)) / radar["scale"] * k
    return px, py


def on_lower_level(z, radar: dict):
    """Boolean array: altitude is on the lower level of a two-level map."""
    z = np.asarray(z, dtype=float)
    if not radar or not radar.get("lower"):
        return np.zeros(z.shape, dtype=bool)
    lo, hi = radar["lower"]
    return (z >= lo) & (z < hi)


KILL_POINT_COLS = [
    "round",
    "tick",
    "result",
    "opponent",
    "weapon",
    "headshot",
    "distance",
    "zone",
    "my_side",
    "my_x",
    "my_y",
    "my_z",
    "opp_x",
    "opp_y",
    "opp_z",
]


def kill_points(demo: Demo, me: str, f: "Filters | None" = None) -> pd.DataFrame:
    """Every enemy kill and death of `me` with both positions, cut by the global filter.
    Rows without my position are dropped; an empty frame when the demo has no positions."""
    empty = pd.DataFrame(columns=KILL_POINT_COLS)
    de = _enemy_kill_rows(demo)
    need = {f"{who}_{ax}" for who in ("attacker", "user") for ax in ("X", "Y")}
    if not len(de) or not need <= set(de.columns):
        return empty
    de = de[(de["attacker_steamid"] == me) | (de["user_steamid"] == me)]
    if not len(de):
        return empty

    def _to_float(row, name):
        v = pd.to_numeric(getattr(row, name, np.nan), errors="coerce")
        return float(v) if pd.notna(v) else np.nan

    rows = []
    for r in de.itertuples():
        killed = r.attacker_steamid == me
        mine, theirs = ("attacker", "user") if killed else ("user", "attacker")
        mx, my = _to_float(r, f"{mine}_X"), _to_float(r, f"{mine}_Y")
        if np.isnan(mx) or np.isnan(my):
            continue
        mz, ox = _to_float(r, f"{mine}_Z"), _to_float(r, f"{theirs}_X")
        oy, oz = _to_float(r, f"{theirs}_Y"), _to_float(r, f"{theirs}_Z")
        rd = _safe_int(getattr(r, "round_idx", 0)) + 1
        dist = (
            float(
                np.sqrt((mx - ox) ** 2 + (my - oy) ** 2 + np.nan_to_num(mz - oz) ** 2)
            )
            if not (np.isnan(ox) or np.isnan(oy))
            else np.nan
        )
        rows.append(
            {
                "round": rd,
                "tick": int(r.tick),
                "result": "kill" if killed else "death",
                "opponent": r.user_steamid if killed else r.attacker_steamid,
                "weapon": norm_weapon(r.weapon) if hasattr(r, "weapon") else NA,
                "headshot": bool(getattr(r, "headshot", False)),
                "distance": dist,
                # where I stood: the game's own place name ("" when unknown)
                "zone": _zone(getattr(r, f"{mine}_last_place_name", None)),
                "my_side": demo.side_at(rd, me),
                "my_x": mx,
                "my_y": my,
                "my_z": mz,
                "opp_x": ox,
                "opp_y": oy,
                "opp_z": oz,
            }
        )
    out = pd.DataFrame(rows, columns=KILL_POINT_COLS)
    if f is not None and not f.empty() and len(out):
        _, out, _ = apply_filters(pd.DataFrame(), out, None, f)
    return out.reset_index(drop=True)


def timeline_data(
    path: str,
    me: str,
    tick: int,
    before_s: float = 3.0,
    after_s: float = 0.25,
    tickrate: int | None = None,
):
    """Tick-level data of one player around an event. Returns (df, missing_buttons)."""
    parser = DemoParser(path)
    if tickrate is None:
        try:
            tickrate = tickrate_from_header(parser.parse_header())
        except Exception:  # noqa: BLE001 - header is optional here
            tickrate = TICKRATE
    ticks = list(
        range(tick - int(before_s * tickrate), tick + int(after_s * tickrate) + 1)
    )
    df = _parse_ticks_tiered(
        parser,
        (
            POS + BTN_NAMED + ["buttons"] + STATE_KEY_PROPS + ALIVE_PROPS,
            POS + BTN_NAMED + ["buttons"] + ALIVE_PROPS,
            POS + ["buttons"] + ALIVE_PROPS,
            POS + ALIVE_PROPS,
            POS,
        ),
        ticks,
        players=[int(me)],
    )
    df = _decode_buttons(df)
    df = _norm_alive(df)
    df = _timeline_speed(df, tickrate)
    missing = [x for x in BUTTONS if x not in df.columns]
    return df.sort_values("tick").reset_index(drop=True), missing


# what the replay shows besides position / health
ECONOMY_PROPS = [
    "armor_value",
    "has_helmet",
    "has_defuser",
    "balance",
    "current_equip_value",
    "inventory",
    "is_defusing",
]
# the round's length in seconds (mp_roundtime: 1:55 in competitive), a game-rules prop
# that rides on every player row of the same parse
ROUND_TIME_PROP = "CCSGameRulesProxy.CCSGameRules.m_iRoundTime"


def _round_frames(parser, lo: int, hi: int, max_samples: int):
    """Every player's frames on the uniform grid (<= max_samples points,
    the UI interpolates): {sid: df}, the grid step, the key columns and the round's
    length in seconds (None when the parser cannot read it)."""
    step = max(1, -(-(hi - lo + 1) // max_samples))
    grid = list(range(lo, hi + 1, step))
    full = (
        POS
        + BTN_NAMED
        + ["buttons"]
        + STATE_KEY_PROPS
        + ALIVE_PROPS
        + ["health", "active_weapon_name", "flash_duration"]
        + ECONOMY_PROPS
    )
    df = _parse_ticks_tiered(
        parser,
        (
            full + [ROUND_TIME_PROP],
            full,
            POS
            + BTN_NAMED
            + ["buttons"]
            + ALIVE_PROPS
            + ["health", "active_weapon_name", "flash_duration"]
            + ECONOMY_PROPS,
            POS
            + BTN_NAMED
            + ["buttons"]
            + ALIVE_PROPS
            + ["health", "active_weapon_name", "flash_duration"],
            POS + BTN_NAMED + ["buttons"] + ALIVE_PROPS + ["health"],
            POS + BTN_NAMED + ["buttons"] + ALIVE_PROPS,
            POS + ALIVE_PROPS,
            POS,
        ),
        grid,
    )
    # exact SteamIDs (the raw column is float-rounded), like every tick frame
    flookup, name_to_sid = build_id_lookup(parser.parse_player_info())
    df["steamid"] = fix_ids(
        df["steamid"],
        flookup,
        df["name"] if "name" in df.columns else None,
        name_to_sid,
    )
    df = _norm_alive(_decode_buttons(df))
    round_s = None
    if ROUND_TIME_PROP in df.columns:
        rt = pd.to_numeric(df.pop(ROUND_TIME_PROP), errors="coerce").dropna()
        rt = rt[rt > 0]
        if len(rt):
            round_s = int(rt.mode().iloc[0])
    frames: dict[str, pd.DataFrame] = {}
    for sid, d in df.groupby("steamid", sort=False):
        frames[str(sid)] = (
            d.drop_duplicates("tick").sort_values("tick").reset_index(drop=True)
        )
    return frames, int(step), [k for k in BUTTONS if k in df.columns], round_s


def _round_events(demo: Demo, lo: int, hi: int):
    """Shots / kills / hits of the window; hits cover EVERY pair of the round."""
    fires, deaths, hurts = demo.fires, demo.deaths, demo.hurts
    out_shots: list[tuple[int, str, str]] = []
    s = _events_in_window(fires, lo, hi, {"tick", "weapon"})
    if s is not None:
        sid_col = "sid" if "sid" in fires.columns else "user_steamid"
        out_shots = [
            (int(r.tick), str(getattr(r, sid_col)), norm_weapon(r.weapon))
            for r in s.itertuples()
        ]
    out_kills: list[tuple[int, str, str, str, bool]] = []
    d = _events_in_window(deaths, lo, hi, {"tick", "attacker_steamid", "user_steamid"})
    if d is not None:
        for r in d.itertuples():
            out_kills.append(
                (
                    int(r.tick),
                    str(r.attacker_steamid),
                    str(r.user_steamid),
                    norm_weapon(getattr(r, "weapon", "") or ""),
                    bool(getattr(r, "headshot", False)),
                )
            )
    out_hits: list[tuple[int, str, str]] = []
    h = _events_in_window(hurts, lo, hi, {"tick", "attacker_steamid", "user_steamid"})
    if h is not None:
        for r in h.itertuples():
            a, u = str(r.attacker_steamid), str(r.user_steamid)
            out_hits.append((int(r.tick), a, u))
    return out_shots, out_kills, out_hits


def _kd_before(demo: Demo, lo: int) -> dict[str, list[int]]:
    """{sid: [enemy kills, deaths]} of the match BEFORE tick ``lo``."""
    out: dict[str, list[int]] = {}
    deaths = getattr(demo, "deaths", None)
    if deaths is None or deaths.empty or "tick" not in deaths.columns:
        return out
    teams = getattr(demo, "teams", None) or {}
    d = deaths[deaths["tick"] < int(lo)]
    for r in d.itertuples():
        a = str(getattr(r, "attacker_steamid", "") or "")
        v = str(getattr(r, "user_steamid", "") or "")
        if v:
            out.setdefault(v, [0, 0])[1] += 1
        if a and v and a != v and a in teams and teams.get(a) != teams.get(v):
            out.setdefault(a, [0, 0])[0] += 1
    return out


# seconds shown before the freeze ends / after the round is decided
REPLAY_LEAD_S = 2.0
REPLAY_TAIL_S = 5.0


def _replay_span(demo, round_no, windows, lo, hi, tickrate) -> tuple[int, int]:
    """The ticks the replay shows: a lead that never reaches into the round before, and one
    tail length that keeps every kill and bomb event plus a second."""
    t0 = lo - int(REPLAY_LEAD_S * tickrate)
    t0 = max([t0, 0, *(int(w[1]) + 1 for n, w in windows.items() if n != round_no and w[1] < lo)])
    info = (getattr(demo, "round_info", None) or {}).get(round_no) or {}
    if info.get("end") is None:
        return t0, hi
    t1 = int(info["end"]) + int(REPLAY_TAIL_S * tickrate)
    last = [int(b[0]) for b in info.get("bomb") or ()]
    kills = _events_in_window(demo.deaths, lo, hi, {"tick"})
    if kills is not None and len(kills):
        last.append(int(kills["tick"].max()))
    t1 = max([t1, *(x + tickrate for x in last)])
    return t0, min(hi, t1)


# ---- grenades on the replay: the flights (parse_grenades: the projectile entity's
# position on every tick) and what they did where they landed (the *_detonate /
# startburn events, ended by *_expired / inferno_expire)
_NADE_PROJECTILE = {
    "CFlashbangProjectile": "flash",
    "CSmokeGrenadeProjectile": "smoke",
    "CHEGrenadeProjectile": "he",
    "CMolotovProjectile": "molotov",  # the incendiary flies as one too
    "CDecoyProjectile": "decoy",
}
# effect kind: (start event, end event or None, seconds when the end is missing)
_NADE_FX = {
    "smoke": ("smokegrenade_detonate", "smokegrenade_expired", 20.0),
    "fire": ("inferno_startburn", "inferno_expire", 7.0),
    "flash": ("flashbang_detonate", None, 0.5),
    "he": ("hegrenade_detonate", None, 0.6),
    "decoy": ("decoy_started", "decoy_detonate", 15.0),
}
# the effect of a flying kind (_NADE_PROJECTILE -> _NADE_FX)
_FLY_FX = {"flash": "flash", "smoke": "smoke", "he": "he", "molotov": "fire", "decoy": "decoy"}
# a flight point every NADE_STEP ticks (the browser interpolates between them)
NADE_STEP = 4
_nade_memo: dict = {}


def _sid_col(df: pd.DataFrame, col: str, flookup, name_to_sid) -> pd.Series:
    names = df["name"] if "name" in df.columns else (
        df["user_name"] if "user_name" in df.columns else None
    )
    return fix_ids(df[col], flookup, names, name_to_sid).astype(str)


def _match_nades(path: str, tickrate: int) -> tuple[pd.DataFrame, list]:
    """(the projectile positions, the effects) of the whole match, parsed once per demo
    file: parse_grenades reads the whole demo (about a second and a half), so every
    round of the replay shares one pass. Empty when the parser cannot read them."""
    try:
        key = (os.path.realpath(path), os.path.getmtime(path))
    except OSError:
        key = (str(path), None)
    if key in _nade_memo:
        return _nade_memo[key]
    parser = DemoParser(path)
    flookup, name_to_sid = build_id_lookup(parser.parse_player_info())
    fly = pd.DataFrame(columns=["tick", "ent", "sid", "kind", "x", "y", "z"])
    try:
        g = parser.parse_grenades()
    except Exception:  # noqa: BLE001 - an old parser / a broken demo: no flights
        g = None
    need = {"grenade_type", "grenade_entity_id", "x", "y", "z", "tick", "steamid"}
    if g is not None and len(g) and need <= set(g.columns):
        kind = g["grenade_type"].map(_NADE_PROJECTILE)
        g = g[kind.notna() & g["x"].notna() & g["y"].notna()]
        if len(g):
            fly = pd.DataFrame(
                {
                    "tick": g["tick"].astype("int64"),
                    "ent": g["grenade_entity_id"].astype("int64"),
                    "sid": _sid_col(g, "steamid", flookup, name_to_sid),
                    "kind": kind[g.index],
                    "x": g["x"].astype(float),
                    "y": g["y"].astype(float),
                    "z": g["z"].astype(float),
                }
            ).sort_values(["ent", "tick"]).reset_index(drop=True)
    fx: list = []
    names = sorted({e for a, b, _ in _NADE_FX.values() for e in (a, b) if e})
    try:
        ev = dict(parser.parse_events(names))
    except Exception:  # noqa: BLE001
        ev = {}
    for kind, (start, end, life_s) in _NADE_FX.items():
        a = ev.get(start)
        if a is None or not len(a) or not {"tick", "x", "y"} <= set(a.columns):
            continue
        a = a.sort_values("tick")
        sids = (
            _sid_col(a, "user_steamid", flookup, name_to_sid)
            if "user_steamid" in a.columns else pd.Series(str(NA), index=a.index)
        )
        b = ev.get(end) if end else None
        ends: dict = {}
        if b is not None and len(b) and {"tick", "entityid"} <= set(b.columns):
            for e, grp in b.groupby("entityid"):
                ends[e] = sorted(int(x) for x in grp["tick"])
        for r, sid in zip(a.itertuples(index=False), sids, strict=True):
            t0 = int(r.tick)
            later = [x for x in ends.get(getattr(r, "entityid", None), ()) if x >= t0]
            t1 = later[0] if later else t0 + int(life_s * tickrate)
            z = getattr(r, "z", np.nan)
            fx.append((kind, sid, t0, t1, float(r.x), float(r.y), float(z)))
    _nade_memo.clear()  # one demo at a time: the replay shows one match
    _nade_memo[key] = (fly, fx)
    return fly, fx


def _round_nades(path: str, lo: int, hi: int, tickrate: int) -> dict:
    """The grenades of the replay window: "fly" [(kind, sid, ticks, xs, ys, zs)] every
    NADE_STEP ticks and the landing point, "fx" [(kind, sid, start, end, x, y, z)]."""
    fly, fx = _match_nades(path, tickrate)
    out_fly = []
    f = fly[fly["tick"].between(lo, hi)] if len(fly) else fly
    pops: dict = {}  # (fx kind, sid) -> the ticks its grenades went off
    for kind, sid, t0, *_ in fx:
        pops.setdefault((kind, sid), []).append(t0)
    for _ent, g in f.groupby("ent", sort=False):
        # an entity id comes back for a later grenade: a gap starts a new flight
        part = (g["tick"].diff().fillna(1) > 2 * NADE_STEP).cumsum()
        for _p, h in g.groupby(part, sort=False):
            # the projectile stays where it landed until the effect ends: the flight
            # ends where it went off (its event), else where it stopped moving
            kind, sid = str(h["kind"].iloc[0]), str(h["sid"].iloc[0])
            a, b = int(h["tick"].iloc[0]), int(h["tick"].iloc[-1])
            went = [x for x in pops.get((_FLY_FX[kind], sid), ()) if a <= x <= b + NADE_STEP]
            if went:
                h = h[h["tick"] <= min(went)]
            else:
                moved = np.hypot(h["x"].diff(), h["y"].diff()).fillna(0.0) > 0.5
                if moved.any():
                    h = h[h["tick"] <= int(h["tick"][moved].max())]
            if len(h) < 2:
                continue
            keep = np.zeros(len(h), dtype=bool)
            keep[::NADE_STEP] = True
            keep[-1] = True
            h = h[keep]
            out_fly.append(
                (
                    str(h["kind"].iloc[0]), str(h["sid"].iloc[0]),
                    h["tick"].astype(int).tolist(),
                    h["x"].round(0).astype(int).tolist(),
                    h["y"].round(0).astype(int).tolist(),
                    h["z"].round(0).astype(int).tolist(),
                )
            )
    out_fx = [r for r in fx if r[2] <= hi and r[3] >= lo]
    return {"fly": out_fly, "fx": out_fx}


def round_replay_data(
    demo: Demo,
    round_no: int,
    *,
    max_samples: int = 2400,
    max_s: float = 180.0,
):
    """Tick-level data of the WHOLE round for the 2D replay (ui.roundrep.round_payload).

    Frames ({sid: df}) are sampled on a uniform grid (<= max_samples points) and ffilled
    per player; ``start`` is the end of the freeze; ECONOMY_PROPS ride along when the
    parser has them. Raises ValueError("no_round_data") for a round that cannot be
    placed."""
    windows = getattr(demo, "round_windows", None) or {}
    round_no = int(round_no)
    if round_no not in windows:
        raise ValueError("no_round_data")
    lo, hi = int(windows[round_no][0]), int(windows[round_no][1])
    tickrate = int(getattr(demo, "tickrate", None) or TICKRATE)
    hi = min(hi, lo + int(max_s * tickrate))
    if hi <= lo:
        raise ValueError("no_round_data")

    t0, hi = _replay_span(demo, round_no, windows, lo, hi, tickrate)
    frames, step, keys, round_s = _round_frames(DemoParser(demo.path), t0, hi, max_samples)
    # no lead where the demo has nothing before the round (whole steps: same grid)
    seen = [int(f["tick"].min()) for f in frames.values() if len(f)]
    if seen:
        t0 += max(0, (min(lo, *seen) - t0) // step) * step
    out_shots, out_kills, out_hits = _round_events(demo, lo, hi)
    return {
        "t0": int(t0),
        "t1": int(hi),
        "start": int(lo),
        "step": step,
        "tickrate": int(tickrate),
        "round": round_no,
        "frames": frames,
        "keys": keys,
        "shots": out_shots,
        "kills": out_kills,
        "hits": out_hits,
        "kd0": _kd_before(demo, lo),
        "nades": _round_nades(demo.path, t0, hi, tickrate),
        "round_s": round_s,
        "info": dict((getattr(demo, "round_info", None) or {}).get(round_no) or {}),
    }


def _events_in_window(events, lo: int, hi: int, need: set):
    """An event frame cut to [lo, hi]; None when absent or columns are missing."""
    if events is None or not len(events) or not need <= set(events.columns):
        return None
    return events[events["tick"].between(lo, hi)]


def _row_rnd(r, name: str, nd: int = 1):
    """A row column as a finite float rounded to nd, else None."""
    v = getattr(r, name, None)
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if not np.isfinite(f) else round(f, nd)


def _row_tick(r, name: str):
    v = getattr(r, name, None)
    return None if v is None or pd.isna(v) else int(v)


def _row_flag(r, name: str) -> bool:
    """A duel modifier column (noscope, thrusmoke, ...): False when the
    column is missing (an older demo) or NaN, never bool(NaN)."""
    v = getattr(r, name, None)
    try:
        return False if v is None or pd.isna(v) else bool(v)
    except (TypeError, ValueError):  # noqa: BLE001 - garbage: not a flag
        return False


def _duel_entry(r, t0: int, t1: int, tk: int, tr: int) -> dict:
    """One round_duels entry: the duel's window bracket, the duelists and
    the per-duelist numbers measured at each side's first shot."""
    kft, vft = _row_tick(r, "killer_first_tick"), _row_tick(r, "victim_first_tick")
    firsts = [x for x in (kft, vft) if x is not None]
    start = min(firsts) if firsts else tk - tr
    a = max(t0, start - int(0.75 * tr))
    return {
        "a": a,
        # a one-second tail keeps the kill and the body drop inside the segment
        "b": min(t1, max(tk + tr, a)),
        "tick": tk,
        "killer": str(r.killer),
        "victim": str(r.victim),
        "weapon": str(r.weapon),
        "hs": bool(r.headshot),
        "dur": _row_rnd(r, "duration_s", 2),
        "dist": _row_rnd(r, "distance", 0),
        "first": str(getattr(r, "first", "") or ""),
        # kill modifiers, when the demo carries them
        "ns": _row_flag(r, "noscope"),
        "sm": _row_flag(r, "thrusmoke"),
        "bl": _row_flag(r, "attackerblind"),
        "wb": _row_flag(r, "penetrated"),
        "kft": kft,
        "vft": vft,
        "ksp": _row_rnd(r, "killer_speed", 0),
        "vsp": _row_rnd(r, "victim_speed", 0),
        "kerr": _row_rnd(r, "killer_err", 1),
        "verr": _row_rnd(r, "victim_err", 1),
        "kshots": _row_rnd(r, "killer_shots", 0),
        "vshots": _row_rnd(r, "victim_shots", 0),
    }


def round_duels(
    duels: pd.DataFrame, window: tuple[int, int], tickrate: int
) -> list[dict]:
    """EVERY gun duel inside a round window, earliest first.

    A duel belongs to the window that holds its kill tick. ``a``/``b`` bracket the
    segment the replay locks to (first shot minus a pre-roll .. kill plus tail); k* / v*
    are the killer's / victim's numbers at their first shots."""
    if duels is None or not len(duels) or "tick" not in duels.columns:
        return []
    t0, t1 = int(window[0]), int(window[1])
    d = duels[duels["tick"].between(t0, t1)].sort_values("tick", kind="stable")
    tr = max(int(tickrate), 1)
    return [_duel_entry(r, t0, t1, int(r.tick), tr) for r in d.itertuples(index=False)]


def _wrap180(a: np.ndarray) -> np.ndarray:
    """Angle difference wrapped into [-180, 180) (the shortest way round)."""
    return (a + 180.0) % 360.0 - 180.0


def _telemetry_prep(f: pd.DataFrame, ticks: np.ndarray, step: int) -> pd.DataFrame:
    """One player's frame rows on the telemetry grid, with one extra
    sample before the window (speed / turn are deltas)."""
    g = f.drop_duplicates("tick").set_index("tick").sort_index()
    keep = np.concatenate(([ticks[0] - step], ticks))
    return g.reindex(keep)


def _telemetry_series(me: pd.DataFrame, foe: pd.DataFrame, dt_s: float) -> dict:
    """One duelist's series: speed, turn (deg/s), angle to the enemy's head, distance."""
    x, y = me["X"].to_numpy(float), me["Y"].to_numpy(float)
    sp = np.hypot(np.diff(x), np.diff(y)) / dt_s
    yaw = me["yaw"].to_numpy(float)
    pit = me["pitch"].to_numpy(float)
    dyaw = _wrap180(np.diff(yaw))
    dpit = np.diff(pit)
    tn = np.hypot(dyaw * np.cos(np.radians(pit[1:])), dpit) / dt_s
    alive = (
        me["is_alive"].astype(float).fillna(1.0).to_numpy()[1:] > 0
        if "is_alive" in me.columns
        else np.ones(len(sp), bool)
    )
    sp = np.where(alive & (sp <= 600.0), sp, np.nan)
    tn = np.where(alive, tn, np.nan)
    # crosshair -> enemy head
    z = me["Z"].to_numpy(float)[1:] if "Z" in me.columns else np.zeros(len(sp))
    zf = foe["Z"].to_numpy(float)[1:] if "Z" in foe.columns else np.zeros(len(sp))
    duck_me = (
        np.nan_to_num(me["DUCK"].to_numpy(float)[1:]) > 0 if "DUCK" in me.columns else 0
    )
    duck_foe = (
        np.nan_to_num(foe["DUCK"].to_numpy(float)[1:]) > 0 if "DUCK" in foe.columns else 0
    )
    eye = z + EYE_STAND - DUCK_DROP * duck_me
    head = zf + HEAD_STAND - DUCK_DROP * duck_foe
    vx = foe["X"].to_numpy(float)[1:] - x[1:]
    vy = foe["Y"].to_numpy(float)[1:] - y[1:]
    vz = head - eye
    n = np.sqrt(vx * vx + vy * vy + vz * vz)
    p, yw = np.radians(pit[1:]), np.radians(yaw[1:])
    view = np.stack([np.cos(p) * np.cos(yw), np.cos(p) * np.sin(yw), -np.sin(p)])
    with np.errstate(invalid="ignore", divide="ignore"):
        cosang = (view[0] * vx + view[1] * vy + view[2] * vz) / n
    er = np.degrees(np.arccos(np.clip(cosang, -1, 1)))
    er = np.where(alive & (n > 0), er, np.nan)
    return {"sp": sp, "tn": tn, "er": er, "dist": n}


def _telemetry_list(arr, nd: int) -> list:
    """A series as a JSON-friendly list (None for NaN)."""
    return [
        None if not np.isfinite(v) else (int(round(v)) if nd == 0 else round(float(v), nd))
        for v in arr
    ]


def duel_telemetry(
    fa: pd.DataFrame,
    fb: pd.DataFrame,
    window: tuple[int, int],
    t0: int,
    step: int,
    tickrate: int,
) -> dict:
    """Live aim numbers of one duel, one value per replay sample inside ``window``
    (``t0``/``step`` are the replay grid).

    ``err`` is the pre-recoil crosshair: punch is not in these frames. Returns {"i0",
    "a"/"b": {"sp", "tn", "er"}, "d"} (None for NaN) or {}."""
    step = max(int(step), 1)
    if fa is None or fb is None or not len(fa) or not len(fb):
        return {}
    lo, hi = int(window[0]), int(window[1])
    # a window outside what was sampled has nothing to show
    if hi < max(fa["tick"].min(), fb["tick"].min()) or lo > min(fa["tick"].max(), fb["tick"].max()):
        return {}
    i0 = max(0, -(-(lo - int(t0)) // step))
    i1 = (hi - int(t0)) // step
    if i1 < i0:
        return {}
    ticks = int(t0) + np.arange(i0, i1 + 1) * step

    a, b = _telemetry_prep(fa, ticks, step), _telemetry_prep(fb, ticks, step)
    dt_s = step / max(int(tickrate), 1)
    sa, sb = _telemetry_series(a, b, dt_s), _telemetry_series(b, a, dt_s)
    return {
        "i0": int(i0),
        "a": {"sp": _telemetry_list(sa["sp"], 0), "tn": _telemetry_list(sa["tn"], 0), "er": _telemetry_list(sa["er"], 1)},
        "b": {"sp": _telemetry_list(sb["sp"], 0), "tn": _telemetry_list(sb["tn"], 0), "er": _telemetry_list(sb["er"], 1)},
        "d": _telemetry_list(sa["dist"], 0),
    }
