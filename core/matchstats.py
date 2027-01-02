"""The per-match summary cache behind the Matches table and the Dashboard: one small JSON
per demo, keyed like the parsed cache, so neither the table nor the Dashboard parses demos.

Schema version 2 (STATS_VERSION) adds what the cross-match Dashboard needs: the player's
name, the first-shot numbers, trade counts, per-side blocks (CT/T), per-weapon blocks and
one compact row per duel. These are the SAME metrics the single-match views compute
(core.summary / core.impact / core.duels), only cached; a version bump makes every older
cache read as missing, so the entries are recomputed on demand (the Dashboard's background
queue does exactly that).

Schema version 3 adds the round-level facts of core/roundstats (KAST rounds, rounds died
and won, assists, flash assists, 0-5 kill rounds, 1v1-1v5 clutches) and the
counter-strafe counts (shots with a known speed, and those fired at or under _CS_SPEED), for
the match and inside each side block.

Schema version 4 (the Dashboard rework) adds, on top:
- the duel rows grow: the signed aim bias (dyaw / dpitch), on-head, the opponent's duel
 weapon, round_sec, the flags (low-conf / noscope / smoke / blind / wallbang), MY first
 shot's outcome and state (hit, flashed, slowed, risky), the trade flags of both sides,
 whether the bomb was planted before the duel, where the duel started (my / their
 position) and how far the nearest living teammate stood at the duel's last shot (the
 isolation-at-death measure);
- the weapons blocks grow: median aim error, moving / risky share, median distance and
 speed, the per-bullet-index accuracy ladder (1..15) and the spray length histogram;
- match-level: HS% of hits, the hitgroup table (hits + damage), the stop-quality counts
 (stopped, an active counter-strafe among them, standing, moving), flashed / slowed shot
 counts, the flick and settle lists (per first shot) and MY utility row
 (core.utility - the Dashboard's Utility tab).

Schema version 5 (the dashboard bug-fix pass):
- the duel rows keep `first` for "simultaneous" / "none" too (v4 stored only me/opp,
 so those duels silently vanished from the "who fired first" table);
- `low_conf` is the tight LC_DEG cone of core.duels (units-to-tens percent of
 duels, not ~9 of 10);
- the utility row carries `unused_values`: the $ held at every death with a
 readable inventory, so the unused-utility histogram sums to the deaths;
- `tickrate` is cached per match: the settle-time histogram reads its tick bin.

Schema version 6: `low_conf` counts only living enemies closer to the crosshair
than the opponent, and needs half of the duel's shots ambiguous (core.duels).

Schema version 7 (the per-map positions page) adds to the duel rows: the kill
tick (`t`), the opponent's SteamID (`o`), the heights of both positions (`kz`,
`vz`), the place names of both sides (`pl`, `opl` - the same last_place_name
the match map reads), and the hitgroup split of the damage each side dealt in
the duel window (`hg` mine on them, `ihg` theirs on me: {zone: [hits, damage]},
the core.duel_detail window rule)."""

from __future__ import annotations

import os
from datetime import datetime, UTC

import numpy as np
import pandas as pd

import store
from core.loader import PARSE_VERSION
from core.duels import build_duels, duels_for
from core.impact import impact_stats
from core.openings import _enemy_kill_rows, round_winners
from core.roundstats import empty_facts, round_facts
from core.shots import add_risk, add_stop_quality, hurts_table, shots_table
from core.summary import (
    hitgroup_counts,
    hitgroup_damage,
    player_summary,
)
from core.utility import utility_known, utility_table

__all__ = [
    "cached_stats", "compute", "drop_cached", "ensure", "played_at_of", "read_cached",
    "resolve_me", "write_cached", "STATS_VERSION",
]

STATS_VERSION = 7

_WINDOW_S = 3.0
_THR = 40
_SAFE = 500
_STRICT = 1500
_CS_SPEED = 80.0


def resolve_me(demo, entry: dict, accounts: dict) -> str | None:
    """Who "me" is: the pick remembered for THIS match, else the accounts' SteamID64, if
 that player is in the demo. None: the UI asks."""
    players = set(demo.players["sid"])
    me = entry.get("me_sid")
    if me and me in players:
        return me
    from sources.accounts import active_steam_id64

    sid64 = str(accounts.get("steam_id64") or "").strip() or active_steam_id64()
    if sid64 and sid64 in players:
        return sid64
    return None


def played_at_of(entry: dict) -> datetime | None:
    """When the match was: the provider's time, else the file's mtime."""
    m = entry.get("match") if isinstance(entry.get("match"), dict) else {}
    iso = m.get("played_at")
    if isinstance(iso, str):
        try:
            return datetime.fromisoformat(iso)
        except ValueError:
            pass
    try:
        return datetime.fromtimestamp(
            os.path.getmtime(store.demo_path(entry)), tz=UTC
        )
    except OSError:
        return None


# ------------------------------------------------------------- v2 additions
def _sides_of(demo, de: pd.DataFrame) -> pd.DataFrame:
    """The side each kill's killer and victim played that round (columns "k" / "v";
 "" when unknown)."""
    rd = de["round_idx"].astype(int) + 1
    k = [demo.side_at(int(r), s) for r, s in zip(rd, de["attacker_steamid"], strict=True)]
    v = [demo.side_at(int(r), s) for r, s in zip(rd, de["user_steamid"], strict=True)]
    return pd.DataFrame({"k": k, "v": v}, index=de.index)


def _empty_block() -> dict:
    return {
        "rounds": 0,
        "kills": 0,
        "deaths": 0,
        "shots": 0,
        "hits": 0,
        "first_shots": 0,
        "first_hits": 0,
        "adr": None,
        "hs_kills": 0,
        "open_attempts": 0,
        "open_wins": 0,
        "speed_shots": 0,
        "still_shots": 0,
        **empty_facts(),
    }


def _still_counts(shots: pd.DataFrame) -> tuple[int, int]:
    """(shots with a known speed, those fired at or under _CS_SPEED): the counter-strafe
 share - did I stop before shooting."""
    if not len(shots) or "speed" not in shots.columns:
        return 0, 0
    sp = pd.to_numeric(shots["speed"], errors="coerce")
    known = sp.notna()
    return int(known.sum()), int((known & (sp <= _CS_SPEED)).sum())


_SIDES = ("CT", "T")


def _fill_kills_deaths(blocks, demo, me_sid, de) -> None:
    sides = _sides_of(demo, de)
    mine, died = de["attacker_steamid"] == me_sid, de["user_steamid"] == me_sid
    for s in _SIDES:
        blocks[s]["kills"] = int((mine & (sides["k"] == s)).sum())
        blocks[s]["deaths"] = int((died & (sides["v"] == s)).sum())


def _fill_openings(blocks, me_sid, op, osides) -> None:
    for s in _SIDES:
        won = (op["attacker_steamid"] == me_sid) & (osides["k"] == s)
        lost = (op["user_steamid"] == me_sid) & (osides["v"] == s)
        blocks[s]["open_wins"] = int(won.sum())
        blocks[s]["open_attempts"] = int((won | lost).sum())


def _fill_shots(blocks, me_sid, shots) -> None:
    my = shots[shots["sid"] == me_sid]
    for s in _SIDES:
        part = my[my["side"] == s]
        blocks[s]["shots"] = int(len(part))
        if not len(part):
            continue
        blocks[s]["hits"] = int(part["hit"].sum())
        if "first_shot" in part.columns:
            fsh = part[part["first_shot"]]
            blocks[s]["first_shots"] = int(len(fsh))
            blocks[s]["first_hits"] = int(fsh["hit"].sum())
        blocks[s]["speed_shots"], blocks[s]["still_shots"] = _still_counts(part)


def _fill_adr(blocks, me_sid, hurts) -> None:
    my = hurts[hurts["attacker_steamid"] == me_sid]
    dmg = pd.to_numeric(my["dmg_health"], errors="coerce")
    side = my["side"]
    for s in _SIDES:
        n = blocks[s]["rounds"]
        if n:
            blocks[s]["adr"] = round(float(dmg[side == s].sum()) / n, 1)


def _fill_hs_kills(blocks, duels_me) -> None:
    for s in _SIDES:
        kills = duels_me[(duels_me["my_side"] == s) & (duels_me["result"] == "kill")]
        blocks[s]["hs_kills"] = int(kills["headshot"].sum()) if len(kills) else 0


def _side_blocks(demo, me_sid, de, op, osides, shots, hurts, duels_me) -> dict:
    """The CT and T blocks: every metric of the summary, restricted to the rounds I
 played on that side. Opening duels follow impact's rule: the round's first enemy
 kill (an attempt when I was the killer or the victim, a win when the killer)."""
    blocks = {s: _empty_block() for s in _SIDES}
    for s in _SIDES:
        blocks[s]["rounds"] = sum(
            1
            for r in demo.sides
            if isinstance(r, int) and r >= 1 and demo.side_at(r, me_sid) == s
        )
    if len(de):
        _fill_kills_deaths(blocks, demo, me_sid, de)
    if len(op):
        _fill_openings(blocks, me_sid, op, osides)
    if len(shots) and "side" in shots.columns:
        _fill_shots(blocks, me_sid, shots)
    if len(hurts) and {"side", "dmg_health"} <= set(hurts.columns):
        _fill_adr(blocks, me_sid, hurts)
    if len(duels_me) and "my_side" in duels_me.columns:
        _fill_hs_kills(blocks, duels_me)
    return blocks


_BULLET_MAX = 15


def _bullet_blocks(my_shots: pd.DataFrame) -> dict[str, dict]:
    """Per weapon: the per-bullet-index accuracy ladder `bul` ([[shots, hits], ...]
 for the 1st..15th bullet, 15 folds 15+ in) and the spray length histogram `spr`
 (counts of series of length 1..15, 15 = 15+). A series breaks at a first shot
 (the ~0.35 s pause rule of core.model._first_shot_arr)."""
    out: dict[str, dict] = {}
    if not len(my_shots) or "weapon" not in my_shots.columns:
        return out
    s = my_shots.sort_values("tick", kind="stable").reset_index(drop=True)
    series_break = s["first_shot"].fillna(False).astype(bool).to_numpy()
    idx = np.zeros(len(s), dtype=int)
    n = 0
    for i in range(len(s)):
        if series_break[i] or i == 0:
            n = 1
        else:
            n += 1
        idx[i] = min(n, _BULLET_MAX)
    s["_b"] = idx
    for w, g in s.groupby("weapon"):
        bul = [[0, 0] for _ in range(_BULLET_MAX)]
        for b, gg in g.groupby("_b"):
            bul[int(b) - 1] = [int(len(gg)), int(gg["hit"].sum())]
        lengths = g.groupby(
            np.cumsum(g["first_shot"].fillna(False).astype(bool).to_numpy())
        ).size()
        spr = [0] * _BULLET_MAX
        for ln in lengths:
            spr[min(int(ln), _BULLET_MAX) - 1] += 1
        out[str(w)] = {"bul": bul, "spr": spr}
    return out


def _new_weapon_cell() -> dict:
    return {"shots": 0, "hits": 0, "first_shots": 0, "first_hits": 0}


def _shot_cells(out: dict, my: pd.DataFrame, bullets: dict) -> None:
    g = my.groupby("weapon").agg(
        shots=("tick", "size"), hits=("hit", "sum"),
        med_d=("dist", "median"), med_s=("speed", "median"),
    )
    if "first_shot" in my.columns:
        fsh = my[my["first_shot"]]
        g["first_shots"] = my.groupby("weapon")["first_shot"].sum()
        # a weapon with no first shot that hit has no group: that is 0, not NaN
        g["first_hits"] = fsh.groupby("weapon")["hit"].sum().reindex(g.index, fill_value=0) if len(fsh) else 0
    if "speed" in my.columns:
        g["mov"] = my.groupby("weapon")["speed"].agg(
            lambda x: float((pd.to_numeric(x, errors="coerce") > _THR).mean() * 100)
        )
    if "risky" in my.columns:
        g["rsk"] = my.groupby("weapon")["risky"].mean() * 100
    for w in g.index:
        cell = out.setdefault(str(w), _new_weapon_cell())
        cell["shots"] = int(g.at[w, "shots"])
        cell["hits"] = int(g.at[w, "hits"])
        cell["first_shots"] = int(g.at[w, "first_shots"]) if "first_shots" in g.columns else 0
        cell["first_hits"] = int(g.at[w, "first_hits"]) if "first_hits" in g.columns else 0
        for k in ("med_d", "med_s", "mov", "rsk"):
            if k in g.columns and pd.notna(g.at[w, k]):
                cell[k] = round(float(g.at[w, k]), 1)
        if str(w) in bullets:
            cell.update(bullets[str(w)])


def _duel_cells(out: dict, duels_me: pd.DataFrame) -> None:
    d = duels_me.assign(_k=duels_me["result"] == "kill")
    g = d.groupby("weapon").agg(
        kills=("_k", "sum"), duels=("_k", "size"), hs_kills=("headshot", "sum")
    )
    if "my_err" in d.columns:
        g["err_med"] = d.groupby("weapon")["my_err"].median()
    for w in g.index:
        cell = out.setdefault(str(w), _new_weapon_cell())
        cell["kills"] = int(g.at[w, "kills"])
        cell["deaths"] = int(g.at[w, "duels"]) - cell["kills"]
        cell["hs_kills"] = int(g.at[w, "hs_kills"])
        if "err_med" in g.columns and pd.notna(g.at[w, "err_med"]):
            cell["err_med"] = round(float(g.at[w, "err_med"]), 1)


def _weapon_blocks(my_shots: pd.DataFrame, duels_me) -> dict:
    """One block per weapon I used: shots / hits / first shots / first hits (the shot
 rows) and kills / deaths / HS kills (the duels), plus the v4 aim / discipline
 numbers (median aim error, moving / risky share, median distance and speed, the
 bullet ladder and the spray lengths). Vectorized groupbys."""
    out: dict[str, dict] = {}
    if len(my_shots) and "weapon" in my_shots.columns:
        _shot_cells(out, my_shots, _bullet_blocks(my_shots))
    if len(duels_me) and "weapon" in duels_me.columns:
        _duel_cells(out, duels_me)
    return out


_DUEL_FIELDS = (
    ("r", "round"),
    ("res", "result"),
    ("w", "weapon"),
    ("c", "weapon_class"),
    ("s", "my_side"),
    ("d", "distance"),
    ("dur", "duration_s"),
    ("err", "my_err"),
    ("errhw", "my_err_hw"),
    ("dy", "my_dyaw"),
    ("dp", "my_dpitch"),
    ("spd", "my_speed"),
    ("sh", "my_shots"),
    ("rsec", "round_sec"),
    ("ow", "opp_weapon"),
    # v7: the per-map page needs the kill tick, who it was and where everyone stood
    ("t", "tick"),
    ("o", "opponent"),
    ("pl", "my_zone"),
    ("opl", "opp_zone"),
)
_DUEL_BOOLS = (
    ("hs", "headshot"),
    ("oh", "my_would_head"),
    ("fh", "my_first_hit"),
    ("lc", "low_conf"),
    ("ns", "noscope"),
    ("ts", "thrusmoke"),
    ("ab", "attackerblind"),
    ("pn", "penetrated"),
    ("fl", "flashed_first"),
    ("sl", "slowed_first"),
    ("rk", "risky_first"),
    ("tr", "trade_kill"),
    ("td", "traded_death"),
    ("bp", "bomb_planted"),
)


class _DuelExtras:
    """The v4 per-duel lookups one cache write builds once: my first shot's state
 (flashed / slowed / risky), the trade flags, the bomb-plant times, where the
 duel started and how alone I was at its last shot."""

    def __init__(self, demo, me_sid: str, de: pd.DataFrame, shots: pd.DataFrame,
                 hurts: pd.DataFrame | None = None):
        self.tickrate = demo.tickrate
        self.teams = dict(getattr(demo, "teams", {}) or {})
        self.my_team = self.teams.get(me_sid)
        self.my_shot = self._index_my_shots(shots, me_sid)
        self.kills_of = self._index_kills(de)
        self.plant_at = self._index_plants(demo)
        self.hits_of = self._index_hits(hurts)
        # the snapshot everyone is on.
        self.rows = dict(getattr(demo, "rows", {}) or {})
        # the living teammates per tick
        self.mates_at = self._index_mates(demo, me_sid)

    def _index_my_shots(self, shots: pd.DataFrame, me_sid: str) -> dict[int, dict]:
        out: dict[int, dict] = {}
        if len(shots) and "sid" in shots.columns:
            for r in shots[shots["sid"] == me_sid].itertuples(index=False):
                out[int(r.tick)] = {
                    "hit": bool(r.hit),
                    "fl": self._tri(getattr(r, "flashed", None)),
                    "sl": self._tri(getattr(r, "slowed", None)),
                    "rk": self._tri(getattr(r, "risky", None)),
                }
        return out

    @staticmethod
    def _index_kills(de: pd.DataFrame) -> dict[tuple[int, str], list[tuple[int, str]]]:
        out: dict[tuple[int, str], list[tuple[int, str]]] = {}
        if len(de):
            for r in de.itertuples():
                out.setdefault((int(r.round_idx) + 1, str(r.attacker_steamid)), []).append(
                    (int(r.tick), str(r.user_steamid))
                )
        return out

    @staticmethod
    def _index_plants(demo) -> dict[int, int]:
        out: dict[int, int] = {}
        for rnd, info in (getattr(demo, "round_info", None) or {}).items():
            for tick, kind, _sid in (info or {}).get("bomb") or ():
                if kind == "plant":
                    out[int(rnd)] = int(tick)
        return out

    @staticmethod
    def _index_hits(hurts: pd.DataFrame | None) -> dict:
        """(attacker, victim) -> [(tick, hitgroup, damage)] sorted by tick: the
        damage table of a duel window, the core.duel_detail pairing."""
        out: dict = {}
        if hurts is None or not len(hurts):
            return out
        need = {"tick", "attacker_steamid", "user_steamid", "hitgroup", "dmg_health"}
        if not need <= set(hurts.columns):
            return out
        for r in hurts.itertuples(index=False):
            hg = getattr(r, "hitgroup", None)
            if hg is None or (isinstance(hg, float) and pd.isna(hg)) or hg is pd.NA:
                hg = "other"
            dmg = getattr(r, "dmg_health", None)
            try:
                dmg = float(dmg)
            except (TypeError, ValueError):
                dmg = 0.0
            if pd.isna(dmg):
                dmg = 0.0
            key = (str(r.attacker_steamid), str(r.user_steamid))
            out.setdefault(key, []).append((int(r.tick), str(hg), dmg))
        for rows in out.values():
            rows.sort(key=lambda x: x[0])
        return out

    def _index_mates(self, demo, me_sid: str) -> dict[int, list[str]]:
        out: dict[int, list[str]] = {}
        if len(demo.ticks) and {"tick", "steamid", "is_alive"} <= set(demo.ticks.columns):
            td = demo.ticks[["tick", "steamid", "is_alive"]]
            for r in td.itertuples(index=False):
                sid = str(r.steamid)
                if sid == me_sid or self.teams.get(sid) != self.my_team:
                    continue
                if pd.isna(r.is_alive) or not bool(r.is_alive):
                    continue
                out.setdefault(int(r.tick), []).append(sid)
        return out

    @staticmethod
    def _tri(v) -> bool | None:
        """A pandas boolean (NA -> None): never let NA masquerade as False."""
        if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NA:
            return None
        return bool(v)

    def _pos(self, tick: int, sid: str):
        r = self.rows.get((int(tick), sid))
        if r is None:
            return None
        return (float(r.X), float(r.Y), float(r.Z))

    # ---------------------------------------------------------------- helpers
    def trade_flags(self, row) -> tuple[bool, bool]:
        """(my kill avenged a teammate, my death was avenged) of one duels_for row."""
        rnd = int(row["round"])
        tick = int(row["tick"])
        opp = str(row["opponent"])
        win = 5 * self.tickrate
        tr = td = False
        if row["result"] == "kill":
            for t0, victim in self.kills_of.get((rnd, opp), ()):
                if t0 < tick <= t0 + win and self.teams.get(victim) == self.my_team:
                    tr = True
                    break
        else:
            for t0, victim in self.kills_of.get((rnd, opp), ()):
                if tick < t0 <= tick + win and self.teams.get(victim) == self.my_team:
                    td = True
                    break
        return tr, td

    def iso_dist(self, row, me_sid: str) -> float:
        """Distance to the nearest living teammate at the duel's last fire tick
 (NaN without positions - the demo carries no tick data there)."""
        lf = row.get("last_fire_tick")
        try:
            lf = int(lf)
        except (TypeError, ValueError):
            return float("nan")
        me = self._pos(lf, me_sid)
        mates = self.mates_at.get(lf) or []
        if me is None or not mates:
            return float("nan")
        best = float("inf")
        for sid in mates:
            p = self._pos(lf, sid)
            if p is None:
                continue
            best = min(best, float(np.hypot(p[0] - me[0], p[1] - me[1])))
        return best if np.isfinite(best) else float("nan")

    def hit_split(self, attacker: str, victim: str, tick: int) -> dict:
        """{hitgroup: [hits, damage]} inside the duel window before `tick`
        (the same (death - window, death] rule core.duel_detail uses)."""
        rows = self.hits_of.get((attacker, victim))
        if not rows:
            return {}
        lo = tick - int(_WINDOW_S * self.tickrate)
        agg: dict[str, list[float]] = {}
        for t0, hg, dmg in rows:
            if t0 <= lo:
                continue
            if t0 > tick:
                break
            cell = agg.setdefault(hg, [0, 0.0])
            cell[0] += 1
            cell[1] += dmg
        return {hg: [int(h), round(d, 1)] for hg, (h, d) in agg.items()}

    def fill(self, src: pd.DataFrame, i: int, row: dict, me_sid: str) -> None:
        """The v4 short fields of one duels_for row (i: its integer position)."""
        tick = int(src.at[i, "tick"])
        me = str(me_sid)
        first_tick = src.at[i, "my_first_tick"]
        shot = {}
        if pd.notna(first_tick):
            shot = self.my_shot.get(int(first_tick)) or {}
        tr, td = self.trade_flags(src.loc[i])
        row["tr"], row["td"] = tr, td
        row["bp"] = self.plant_at.get(int(src.at[i, "round"]), 10**18) <= tick
        at = int(first_tick) if pd.notna(first_tick) else tick
        mine = self._pos(at, me)
        theirs = self._pos(at, str(src.at[i, "opponent"]))
        if mine is not None:
            row["kx"], row["ky"], row["kz"] = (round(v, 1) for v in mine)
        if theirs is not None:
            row["vx"], row["vy"], row["vz"] = (round(v, 1) for v in theirs)
        opp = str(src.at[i, "opponent"])
        hg = self.hit_split(me, opp, tick)
        if hg:
            row["hg"] = hg
        ihg = self.hit_split(opp, me, tick)
        if ihg:
            row["ihg"] = ihg
        iso = self.iso_dist(src.loc[i], me)
        if np.isfinite(iso):
            row["iso"] = round(float(iso), 1)
        row["fl"] = shot.get("fl")
        row["sl"] = shot.get("sl")
        row["rk"] = shot.get("rk")


def _settle_times(demo, shots: pd.DataFrame, me_sid: str) -> list[float]:
    """Settle time of every first shot, ms: the time from the last real mouse move
 inside the 16-tick window before the shot to the shot itself (the flick's
 'settling'). Shots whose whole window was still have nothing to settle, so
 they carry no value; no usercmd data -> an empty list."""
    if demo.mouse is None or not len(demo.mouse) or not len(shots):
        return []
    by_me = demo.mouse[demo.mouse["sid"] == me_sid]
    if not len(by_me):
        return []
    mag = {(int(r.tick)): float(r.mag) for r in by_me.itertuples(index=False)}
    out: list[float] = []
    my = shots[(shots["sid"] == me_sid) & shots["first_shot"]]
    for t in my["tick"].astype(int):
        moving = [x for x in range(int(t) - 16, int(t)) if mag.get(x, 0.0) >= 1.0]
        if not moving:
            continue
        out.append(round((int(t) - moving[-1]) / demo.tickrate * 1000.0, 0))
    return out


def _duel_row(src: pd.DataFrame, i: int, opening_keys: set[tuple[int, int]]) -> dict:
    row = {}
    for short, col in _DUEL_FIELDS:
        if col not in src.columns:
            continue
        v = src.at[i, col]
        if v is None or (isinstance(v, float) and pd.isna(v)):
            continue
        row[short] = v.item() if hasattr(v, "item") else v
    for short, col in _DUEL_BOOLS:
        if col not in src.columns:
            continue
        v = src.at[i, col]
        if v is None or v is pd.NA or (isinstance(v, float) and pd.isna(v)):
            continue  # tri-state: absent beats a false "no"
        row[short] = bool(v) if not hasattr(v, "item") else bool(v.item())
    if "first" in src.columns and src.at[i, "first"] in (
        "me", "opponent", "simultaneous", "none"
    ):
        first = src.at[i, "first"]
        row["first"] = "opp" if first == "opponent" else first
    try:
        row["op"] = (int(src.at[i, "round"]), int(src.at[i, "tick"])) in opening_keys
    except (TypeError, ValueError):
        row["op"] = False
    return row


def _duel_rows(
    duels_me: pd.DataFrame,
    opening_keys: set[tuple[int, int]],
    extras: _DuelExtras | None = None,
    me_sid: str = "",
) -> list[dict]:
    """One compact JSON row per duel (kills and deaths; gun duels only - build_duels
 already dropped the rest). `op` marks the round's opening duel by its kill tick.
 `extras` (v4) adds the flags, the aim bias, the positions and the isolation.
 Runs once per cache write, never in a page run."""
    if not len(duels_me):
        return []
    src = duels_me.reset_index(drop=True)
    out = []
    for i in range(len(src)):
        row = _duel_row(src, i, opening_keys)
        if extras is not None:
            extras.fill(src, i, row, me_sid)
        out.append(row)
    return out


def _reader(frame: pd.DataFrame):
    """cell(col, cast): the first row's value, None when absent / unparsable / NaN."""

    def cell(col, cast=float):
        if not len(frame) or col not in frame.columns:
            return None
        v = frame[col].iloc[0]
        try:
            v = cast(v)
        except (TypeError, ValueError):
            return None
        return None if pd.isna(v) else v

    return cell


def _score(demo, me_sid: str, winners: dict) -> tuple[int | None, list[int] | None, str | None]:
    """(rounds, [mine, theirs], win/loss/tie) from who won each round."""
    mine = sum(1 for r, w in winners.items() if w == demo.side_at(r, me_sid))
    theirs = len(winners) - mine
    rounds = len(demo.round_windows) or None
    if not winners:
        return rounds, None, None
    result = "win" if mine > theirs else "loss" if mine < theirs else "tie"
    return rounds, [mine, theirs], result


def _adr_of(hurts: pd.DataFrame, me_sid: str, rounds: int | None) -> float | None:
    if not (rounds and len(hurts) and "dmg_health" in hurts.columns):
        return None
    dmg = pd.to_numeric(
        hurts.loc[hurts["attacker_steamid"] == me_sid, "dmg_health"], errors="coerce"
    ).sum()
    return round(float(dmg) / rounds, 1)


def _hitgroup_blocks(demo, me_sid: str, hurts: pd.DataFrame) -> tuple[dict, float | None]:
    """({group: [hits, damage]}, head share of hits in %)."""
    hg_me = hitgroup_counts(demo, me_sid, hurts)
    if not len(hg_me):
        return {}, None
    hg_dmg = hitgroup_damage(demo, me_sid, hurts)
    groups = {
        str(k): [int(hg_me.get(k, 0)), int(round(float(hg_dmg.get(k, 0.0))))]
        for k in hg_me.index
    }
    return groups, round(100.0 * float(hg_me.get("head", 0)) / int(hg_me.sum()), 1)


def _stop_counts(my_shots: pd.DataFrame) -> dict:
    stops = {}
    if len(my_shots) and "stop" in my_shots.columns:
        stops = {k: int(v) for k, v in my_shots.groupby("stop").size().to_dict().items()}
    stops["counter"] = (
        int(my_shots[(my_shots["stop"] == "stopped")]["counter_strafe"].sum())
        if len(my_shots) and "counter_strafe" in my_shots.columns
        else 0
    )
    return stops


def _utility_row(demo, me_sid: str) -> dict:
    if not utility_known(demo):
        return {}
    u = utility_table(demo)
    if not (len(u) and me_sid in set(u["sid"])):
        return {}
    out = {}
    for k, v in u[u["sid"] == me_sid].iloc[0].to_dict().items():
        if k == "sid":
            continue
        if isinstance(v, (list, tuple)):  # v5: the per-death value list
            out[k] = [float(x) for x in v]
        elif pd.isna(v):
            out[k] = None
        else:
            out[k] = v
    return out


def _openings(demo) -> tuple:
    """Enemy kills, the first of every round, its sides and the (round, tick) keys."""
    de = _enemy_kill_rows(demo)
    if not len(de):
        return de, de, de, set()
    op = de.groupby("round_idx", sort=True).head(1)
    keys = {(int(r) + 1, int(t)) for r, t in zip(op["round_idx"], op["tick"], strict=True)}
    return de, op, _sides_of(demo, op), keys


def _shots_of(shots: pd.DataFrame, sid: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The player's shots and, of those, the first ones of a burst."""
    mine = shots[shots["sid"] == sid] if len(shots) else shots.iloc[:0]
    has_first = len(mine) and "first_shot" in mine.columns
    return mine, mine[mine["first_shot"]] if has_first else mine.iloc[:0]


def _count(cell, key: str) -> int:
    value = cell(key, int)
    return value if value is not None else 0


def _shot_totals(shots: pd.DataFrame, first: pd.DataFrame, duels: pd.DataFrame, impact_cell) -> dict:
    """The raw counts the cross-match percentages are summed from."""
    kills = duels[duels["result"] == "kill"] if len(duels) else duels.iloc[:0]
    return {
        "shots": int(len(shots)),
        "hits": int(shots["hit"].sum()) if len(shots) else 0,
        "hs_kills": int(kills["headshot"].sum()) if len(kills) else 0,
        "open_attempts": _count(impact_cell, "open_attempts"),
        "open_wins": _count(impact_cell, "open_wins"),
        "first_shots": int(len(first)),
        "first_hits": int(first["hit"].sum()) if len(first) else 0,
    }


def _movement_blocks(demo, me_sid: str, shots: pd.DataFrame, hurts: pd.DataFrame) -> dict:
    """Speed, hitgroup, counter-strafe and flashed / slowed counts."""
    speed_shots, still_shots = _still_counts(shots)
    hitgroups, hs_hits = _hitgroup_blocks(demo, me_sid, hurts)
    fl_known, fl_n = _flag_counts(shots, "flashed")
    sl_known, sl_n = _flag_counts(shots, "slowed")
    return {
        "speed_shots": speed_shots,
        "still_shots": still_shots,
        "hs_hits": hs_hits,
        "hitgroups": hitgroups,
        "stops": _stop_counts(shots),
        "fl_known": fl_known,
        "fl_shots": fl_n,
        "sl_known": sl_known,
        "sl_shots": sl_n,
    }


def compute(demo, me_sid: str, played_at: datetime | None = None) -> dict:
    """The summary of one player's match from the parsed demo."""
    shots = add_risk(add_stop_quality(shots_table(demo), _THR), _THR, _SAFE, _STRICT)
    duels = build_duels(demo, _WINDOW_S)
    hurts = hurts_table(demo, shots)
    summary = player_summary(
        demo, duels, shots, _THR, _SAFE, _STRICT, hurts=hurts, facts=False
    )
    impact = impact_stats(demo)
    cell = _reader(summary[summary["sid"] == me_sid])
    impact_cell = _reader(impact[impact["sid"] == me_sid])
    duels_me = duels_for(duels, me_sid)
    de, op, osides, opening_keys = _openings(demo)

    winners = round_winners(demo)
    rounds, score, result = _score(demo, me_sid, winners)

    my_shots, fsh = _shots_of(shots, me_sid)
    facts = round_facts(demo, me_sid, winners)
    side_facts = facts.pop("sides")
    sides = _side_blocks(demo, me_sid, de, op, osides, my_shots, hurts, duels_me)
    for s, b in sides.items():
        b.update({k: v for k, v in side_facts[s].items() if k != "rounds"})
    extras = _DuelExtras(demo, me_sid, de, shots, hurts)
    flick = [
        round(float(x), 1)
        for x in (fsh["flick_move"].dropna() if len(fsh) else [])
    ]
    return {
        "version": STATS_VERSION,
        "roster": {str(sid): str((demo.names or {}).get(sid) or sid) for sid in demo.players["sid"]},
        "map": demo.header.get("map_name") or None,
        "tickrate": float(demo.tickrate) if demo.tickrate else None,
        "rounds": rounds,
        "score": score,
        "result": result,
        "kills": cell("kills", int),
        "deaths": cell("deaths", int),
        "kd": cell("kd_ratio"),
        "adr": _adr_of(hurts, me_sid, rounds),
        "hs_pct": cell("hs_kills"),
        "accuracy": cell("accuracy"),
        "open_win_pct": impact_cell("open_rate"),
        "me_sid": me_sid,
        "me_name": (demo.names or {}).get(me_sid) or None,
        "played_at": played_at.isoformat() if played_at else None,
        **_shot_totals(my_shots, fsh, duels_me, impact_cell),
        "first_shot": cell("first_shot"),
        "aim_err": cell("aim_err"),
        "duration": cell("duration"),
        "trade_kills": impact_cell("trade_kills", int),
        "traded_deaths": impact_cell("traded_deaths", int),
        **_movement_blocks(demo, me_sid, my_shots, hurts),
        "flick": flick,
        "settle": _settle_times(demo, shots, me_sid),
        "util": _utility_row(demo, me_sid) or None,
        **{k: v for k, v in facts.items() if k != "rounds"},
        "sides": sides,
        "weapons": _weapon_blocks(my_shots, duels_me),
        "duels": _duel_rows(duels_me, opening_keys, extras, me_sid),
    }


def _flag_counts(shots: pd.DataFrame, col: str) -> tuple[int, int]:
    """(known, flagged) shots of a tri-state boolean column (NA counts as unknown)."""
    if not len(shots) or col not in shots.columns:
        return 0, 0
    v = shots[col]
    known = v.notna()
    return int(known.sum()), int(v.fillna(False).sum())


def read_cached(path: str, player: str = "") -> dict | None:
    """The cached summary of a demo file (None when missing, stale or of another
 schema version - the caller recomputes on demand)."""
    stats = store.read_matchstats(path, PARSE_VERSION, player)
    if not stats or stats.get("version") != STATS_VERSION:
        return None
    return stats


def write_cached(path: str, stats: dict, player: str = "") -> bool:
    """Cache a demo's summary; older code versions are dropped."""
    return store.write_matchstats(path, PARSE_VERSION, stats, player)


def ensure(demo, entry: dict, me_sid: str) -> None:
    """Compute and cache the summary unless it is there for this very player. The user's
    own summary is the main one; any other player's is kept beside it, so looking at
    somebody else never replaces the user's numbers."""
    path = store.demo_path(entry)
    if (read_cached(path) or {}).get("me_sid") == me_sid:
        return
    mine = resolve_me(demo, entry, store.read_accounts())
    beside = me_sid if mine and mine != me_sid else ""
    if beside and read_cached(path, beside):
        return
    write_cached(path, compute(demo, me_sid, played_at=played_at_of(entry)), beside)


def drop_cached(path: str) -> bool:
    """Forget a demo's cached summary (the "me" changed and the numbers
 must be recomputed for the new player); True when a cache file went."""
    return store.drop_matchstats(path, PARSE_VERSION)


def cached_stats(entry: dict, player: str = "") -> dict | None:
    """The stats_of callable of core.build_rows: the cached summary of a
    library entry, with the date and score parsed back from JSON. A linked demo whose
    file was deleted still reads the summary computed while it was there."""
    if entry.get("status") == "missing":
        stats = store.read_gone_matchstats(entry, PARSE_VERSION)
        if stats and stats.get("version") != STATS_VERSION:
            stats = None
    else:
        stats = read_cached(store.demo_path(entry))
        if player and (stats or {}).get("me_sid") != player:
            stats = read_cached(store.demo_path(entry), player) or stats
    if not stats:
        return None
    iso = stats.get("played_at")
    if isinstance(iso, str):
        try:
            stats["played_at"] = datetime.fromisoformat(iso)
        except ValueError:
            stats["played_at"] = None
    return stats


def cache_mtime(path: str, player: str = "") -> float:
    """When the cached summaries of a demo file were last written (0 when there is none) -
    the Dashboard's cache key part, so a recomputed match invalidates its aggregates."""
    key = store.parse_key(path)
    if not key:
        return 0.0
    newest = 0.0
    for name in (f"{key}-{PARSE_VERSION}.json", f"{key}-{PARSE_VERSION}.{player}.json" if player else ""):
        if name:
            try:
                newest = max(newest, os.path.getmtime(os.path.join(store.matchstats_dir(), name)))
            except OSError:
                pass
    return newest
