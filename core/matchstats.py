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
the match and inside each side block."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import pandas as pd

import store
from core.loader import PARSE_VERSION
from core.duels import build_duels, duels_for
from core.impact import impact_stats
from core.openings import _enemy_kill_rows, round_winners
from core.roundstats import empty_facts, round_facts
from core.shots import hurts_table, shots_table
from core.summary import player_summary

__all__ = [
    "cached_stats", "compute", "drop_cached", "ensure", "played_at_of", "read_cached",
    "resolve_me", "write_cached", "STATS_VERSION",
]

# the schema version inside the JSON: a bump drops every older cache (read_cached returns
# None, the summary is recomputed on demand). The file NAME also carries the loader's
# PARSE_VERSION, so a parsing-code change invalidates the caches as well.
STATS_VERSION = 3

# fixed thresholds: the cache must not follow the analysis sliders
_WINDOW_S = 3.0
_THR = 40
_SAFE = 500
_STRICT = 1500
# counter-strafe: a shot counts as stopped at or under ~34% of a rifle's run speed (the
# CS2 accurate-walk cap the stat sites use, ~73-82 u/s), whatever the distance
_CS_SPEED = 80.0


def resolve_me(demo, entry: dict, accounts: dict) -> str | None:
    """Who "me" is: the pick remembered for THIS match, else the accounts' SteamID64, if
    that player is in the demo. None: the UI asks."""
    players = set(demo.players["sid"])
    me = entry.get("me_sid")
    if me and me in players:
        return me
    sid64 = str(accounts.get("steam_id64") or "").strip()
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
            os.path.getmtime(store.demo_path(entry)), tz=timezone.utc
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


def _side_blocks(demo, me_sid, de, op, osides, shots, hurts, duels_me) -> dict:
    """The CT and T blocks: every metric of the summary, restricted to the rounds I
    played on that side. Opening duels follow impact's rule: the round's first enemy
    kill (an attempt when I was the killer or the victim, a win when the killer)."""
    blocks = {"CT": _empty_block(), "T": _empty_block()}
    for s in ("CT", "T"):
        blocks[s]["rounds"] = sum(
            1
            for r in demo.sides
            if isinstance(r, int) and r >= 1 and demo.side_at(r, me_sid) == s
        )
    if len(de):
        sides = _sides_of(demo, de)
        mine, died = de["attacker_steamid"] == me_sid, de["user_steamid"] == me_sid
        for s in ("CT", "T"):
            blocks[s]["kills"] = int((mine & (sides["k"] == s)).sum())
            blocks[s]["deaths"] = int((died & (sides["v"] == s)).sum())
    if len(op):
        for s in ("CT", "T"):
            won = (op["attacker_steamid"] == me_sid) & (osides["k"] == s)
            lost = (op["user_steamid"] == me_sid) & (osides["v"] == s)
            blocks[s]["open_wins"] = int(won.sum())
            blocks[s]["open_attempts"] = int((won | lost).sum())
    if len(shots) and "side" in shots.columns:
        my = shots[shots["sid"] == me_sid]
        for s in ("CT", "T"):
            part = my[my["side"] == s]
            blocks[s]["shots"] = int(len(part))
            if len(part):
                blocks[s]["hits"] = int(part["hit"].sum())
                if "first_shot" in part.columns:
                    fsh = part[part["first_shot"]]
                    blocks[s]["first_shots"] = int(len(fsh))
                    blocks[s]["first_hits"] = int(fsh["hit"].sum())
                blocks[s]["speed_shots"], blocks[s]["still_shots"] = _still_counts(part)
    if len(hurts) and {"side", "dmg_health"} <= set(hurts.columns):
        my = hurts[hurts["attacker_steamid"] == me_sid]
        dmg = pd.to_numeric(my["dmg_health"], errors="coerce")
        side = my["side"]
        for s in ("CT", "T"):
            n = blocks[s]["rounds"]
            if n:
                blocks[s]["adr"] = round(float(dmg[side == s].sum()) / n, 1)
    if len(duels_me) and "my_side" in duels_me.columns:
        for s in ("CT", "T"):
            kills = duels_me[
                (duels_me["my_side"] == s) & (duels_me["result"] == "kill")
            ]
            blocks[s]["hs_kills"] = int(kills["headshot"].sum()) if len(kills) else 0
    return blocks


def _weapon_blocks(my_shots: pd.DataFrame, duels_me) -> dict:
    """One block per weapon I used: shots / hits / first shots / first hits (the shot
    rows) and kills / deaths / HS kills (the duels). Vectorized groupbys."""
    out: dict[str, dict] = {}
    my = my_shots
    if len(my) and "weapon" in my.columns:
        g = my.groupby("weapon").agg(shots=("tick", "size"), hits=("hit", "sum"))
        if "first_shot" in my.columns:
            fsh = my[my["first_shot"]]
            g["first_shots"] = my.groupby("weapon")["first_shot"].sum()
            g["first_hits"] = fsh.groupby("weapon")["hit"].sum() if len(fsh) else 0
        for w in g.index:
            out[str(w)] = {
                "shots": int(g.at[w, "shots"]),
                "hits": int(g.at[w, "hits"]),
                "first_shots": int(g.at[w, "first_shots"])
                if "first_shots" in g.columns
                else 0,
                "first_hits": int(g.at[w, "first_hits"])
                if "first_hits" in g.columns
                else 0,
            }
    if len(duels_me) and "weapon" in duels_me.columns:
        d = duels_me.assign(_k=duels_me["result"] == "kill")
        g = d.groupby("weapon").agg(
            kills=("_k", "sum"), duels=("_k", "size"), hs_kills=("headshot", "sum")
        )
        for w in g.index:
            cell = out.setdefault(
                str(w), {"shots": 0, "hits": 0, "first_shots": 0, "first_hits": 0}
            )
            cell["kills"] = int(g.at[w, "kills"])
            cell["deaths"] = int(g.at[w, "duels"]) - cell["kills"]
            cell["hs_kills"] = int(g.at[w, "hs_kills"])
    return out


# the compact per-duel row of the cache: short keys, NaN -> absent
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
    ("spd", "my_speed"),
    ("sh", "my_shots"),
)


def _duel_rows(duels_me: pd.DataFrame, opening_keys: set[tuple[int, int]]) -> list[dict]:
    """One compact JSON row per duel (kills and deaths; gun duels only - build_duels
    already dropped the rest). `op` marks the round's opening duel by its kill tick.
    Runs once per cache write, never in a page run."""
    if not len(duels_me):
        return []
    src = duels_me.reset_index(drop=True)
    out = []
    for i in range(len(src)):
        row = {}
        for short, col in _DUEL_FIELDS:
            if col not in src.columns:
                continue
            v = src.at[i, col]
            if v is None or (isinstance(v, float) and pd.isna(v)):
                continue
            row[short] = v.item() if hasattr(v, "item") else v
        if "first" in src.columns and src.at[i, "first"] in ("me", "opponent"):
            row["first"] = "me" if src.at[i, "first"] == "me" else "opp"
        if "headshot" in src.columns:
            row["hs"] = bool(src.at[i, "headshot"])
        try:
            row["op"] = (int(src.at[i, "round"]), int(src.at[i, "tick"])) in opening_keys
        except (TypeError, ValueError):
            row["op"] = False
        out.append(row)
    return out


def compute(demo, me_sid: str, played_at: datetime | None = None) -> dict:
    """The summary of one player's match from the parsed demo."""
    shots = shots_table(demo)
    duels = build_duels(demo, _WINDOW_S)
    hurts = hurts_table(demo, shots)
    summary = player_summary(
        demo, duels, shots, _THR, _SAFE, _STRICT, hurts=hurts, facts=False
    )
    row = summary[summary["sid"] == me_sid]
    impact = impact_stats(demo)
    irow = impact[impact["sid"] == me_sid]
    duels_me = duels_for(duels, me_sid)
    de = _enemy_kill_rows(demo)
    # the first enemy kill of every round: the opening duels
    op = de.groupby("round_idx", sort=True).head(1) if len(de) else de
    osides = _sides_of(demo, op) if len(op) else op
    opening_keys = {
        (int(r) + 1, int(t)) for r, t in zip(op["round_idx"], op["tick"], strict=True)
    } if len(op) else set()

    def _cell(col, cast=float):
        if not len(row) or col not in row.columns:
            return None
        v = row[col].iloc[0]
        try:
            v = cast(v)
        except (TypeError, ValueError):
            return None
        return None if pd.isna(v) else v

    # the score from the round winners, counted from my side of the field
    winners = round_winners(demo)
    mine = theirs = 0
    for r, w in winners.items():
        if w == demo.side_at(r, me_sid):
            mine += 1
        else:
            theirs += 1
    rounds = len(demo.round_windows) or None
    score = [mine, theirs] if winners else None
    result = None
    if winners:
        result = "win" if mine > theirs else "loss" if mine < theirs else "tie"

    # ADR: my enemy gun damage (hurts is enemy-only already) per round
    adr = None
    if rounds and len(hurts) and "dmg_health" in hurts.columns:
        dmg = pd.to_numeric(
            hurts.loc[hurts["attacker_steamid"] == me_sid, "dmg_health"],
            errors="coerce",
        ).sum()
        adr = round(float(dmg) / rounds, 1)

    def _impact(col, cast=float):
        if not len(irow) or col not in irow.columns:
            return None
        v = irow[col].iloc[0]
        try:
            v = cast(v)
        except (TypeError, ValueError):
            return None
        return None if pd.isna(v) else v

    my_shots = shots[shots["sid"] == me_sid] if len(shots) else shots.iloc[:0]
    fsh = (
        my_shots[my_shots["first_shot"]]
        if len(my_shots) and "first_shot" in my_shots.columns
        else my_shots.iloc[:0]
    )
    my_kills = (
        duels_me[duels_me["result"] == "kill"] if len(duels_me) else duels_me.iloc[:0]
    )
    imp_attempts, imp_wins = _impact("open_attempts", int), _impact("open_wins", int)
    facts = round_facts(demo, me_sid, winners)
    side_facts = facts.pop("sides")
    sides = _side_blocks(demo, me_sid, de, op, osides, my_shots, hurts, duels_me)
    for s, b in sides.items():
        for k, v in side_facts[s].items():
            if k != "rounds":  # the side's rounds stay the side map's count
                b[k] = v
    speed_shots, still_shots = _still_counts(my_shots)
    return {
        "version": STATS_VERSION,
        "map": demo.header.get("map_name") or None,
        "rounds": rounds,
        "score": score,
        "result": result,
        "kills": _cell("kills", int),
        "deaths": _cell("deaths", int),
        "kd": _cell("kd_ratio"),
        "adr": adr,
        "hs_pct": _cell("hs_kills"),
        "accuracy": _cell("accuracy"),
        "open_win_pct": _impact("open_rate"),
        # v2 ------------------------------------------------------------
        "me_sid": me_sid,
        "me_name": (demo.names or {}).get(me_sid) or None,
        "played_at": played_at.isoformat() if played_at else None,
        # raw counts, so cross-match aggregates stay weighted (not a mean of percents)
        "shots": int(len(my_shots)),
        "hits": int(my_shots["hit"].sum()) if len(my_shots) else 0,
        "hs_kills": int(my_kills["headshot"].sum()) if len(my_kills) else 0,
        "open_attempts": imp_attempts if imp_attempts is not None else 0,
        "open_wins": imp_wins if imp_wins is not None else 0,
        "first_shots": int(len(fsh)),
        "first_hits": int(fsh["hit"].sum()) if len(fsh) else 0,
        "first_shot": _cell("first_shot"),
        "aim_err": _cell("aim_err"),
        "duration": _cell("duration"),
        "trade_kills": _impact("trade_kills", int),
        "traded_deaths": _impact("traded_deaths", int),
        # v3 ------------------------------------------------------------
        "speed_shots": speed_shots,
        "still_shots": still_shots,
        **{k: v for k, v in facts.items() if k != "rounds"},
        "sides": sides,
        "weapons": _weapon_blocks(my_shots, duels_me),
        "duels": _duel_rows(duels_me, opening_keys),
    }


def read_cached(path: str) -> dict | None:
    """The cached summary of a demo file (None when missing, stale or of another
    schema version - the caller recomputes on demand)."""
    stats = store.read_matchstats(path, PARSE_VERSION)
    if not stats or stats.get("version") != STATS_VERSION:
        return None
    return stats


def write_cached(path: str, stats: dict) -> bool:
    """Cache a demo's summary; older code versions are dropped."""
    return store.write_matchstats(path, PARSE_VERSION, stats)


def ensure(demo, entry: dict, me_sid: str) -> None:
    """Compute and cache the summary unless it is there for this very player."""
    path = store.demo_path(entry)
    if (read_cached(path) or {}).get("me_sid") != me_sid:
        write_cached(path, compute(demo, me_sid, played_at=played_at_of(entry)))


def drop_cached(path: str) -> bool:
    """Forget a demo's cached summary (the "me" changed and the numbers
    must be recomputed for the new player); True when a cache file went."""
    return store.drop_matchstats(path, PARSE_VERSION)


def cached_stats(entry: dict) -> dict | None:
    """The stats_of callable of core.build_rows: the cached summary of a
    library entry, with the date and score parsed back from JSON."""
    stats = read_cached(store.demo_path(entry))
    if not stats:
        return None
    iso = stats.get("played_at")
    if isinstance(iso, str):
        try:
            stats["played_at"] = datetime.fromisoformat(iso)
        except ValueError:
            stats["played_at"] = None
    return stats


def cache_mtime(path: str) -> float:
    """When the cached summary of a demo file was last written (0 when there is none) -
    the Dashboard's cache key part, so a recomputed match invalidates its aggregates."""
    key = store.parse_key(path)
    if not key:
        return 0.0
    try:
        return os.path.getmtime(
            os.path.join(store.matchstats_dir(), f"{key}-{PARSE_VERSION}.json")
        )
    except OSError:
        return 0.0
