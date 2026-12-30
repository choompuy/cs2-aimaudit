"""FACEIT match identity, skill levels and ELO for imported demo files."""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import hashlib
import json
import os
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import store

# FACEIT match ids look like "1-bb13fd78-e183-4d37-8a4b-ceed67da5265": keep the "N-" prefix.
_MATCH_ID = re.compile(
    r"(?<![0-9a-z])((?:\d+-)?[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})(?![0-9a-f])",
    re.IGNORECASE,
)
_FACEIT_SERVER = re.compile(r"faceit", re.IGNORECASE)
_API = "https://open.faceit.com/data/v4"
_GAMES = ("cs2", "csgo")
# Match data is immutable, so the first answer is kept forever: it freezes the
# players' ELO at roughly match time instead of drifting to today's rating,
# and a match that later disappears from FACEIT stays viewable.


def _match_id(demo_id: str) -> str | None:
    entry = store.get_demo(demo_id) or {}
    linked = entry.get("match") or {}
    if linked.get("provider") == "faceit" and linked.get("match_id"):
        return str(linked["match_id"])
    for value in (entry.get("orig"), entry.get("file"), entry.get("name")):
        if value:
            match = _MATCH_ID.search(str(value))
            if match:
                return match.group(1)
    return None


@lru_cache(maxsize=128)
def _get(path: str, api_key: str):
    request = Request(
        f"{_API}{path}",
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
    )
    try:
        with urlopen(request, timeout=8) as response:  # noqa: S310 - fixed FACEIT API host
            return json.loads(response.read())
    except (HTTPError, URLError, TimeoutError, OSError, ValueError):
        return None


def _game_stats(profile: dict) -> dict:
    games = profile.get("games")
    if not isinstance(games, dict):
        return {}
    for name in _GAMES:
        stats = games.get(name)
        if isinstance(stats, dict):
            return stats
    for stats in games.values():  # a game id we do not know yet: take the only entry
        if isinstance(stats, dict):
            return stats
    return {}


def _num(value) -> int | float | None:
    try:
        return int(value) if isinstance(value, int) or str(value).isdigit() else float(value)
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=64)
def _match_teams(match_id: str, api_key: str) -> tuple[dict, ...]:
    """Per faction: team rating stats + (faceit player_id, steam id, level) slots."""
    data = _get(f"/matches/{match_id}", api_key)
    teams = (data or {}).get("teams")
    if isinstance(teams, dict):
        teams = list(teams.values())
    if not isinstance(teams, list):
        return ()

    out: list[dict] = []
    for team in teams:
        if not isinstance(team, dict):
            continue
        stats = team.get("stats") if isinstance(team.get("stats"), dict) else {}
        skill = stats.get("skillLevel") if isinstance(stats.get("skillLevel"), dict) else {}
        roster = team.get("roster") or team.get("players") or []
        slots: list[tuple[str, str, int | None]] = []
        if isinstance(roster, list):
            for slot in roster:
                if not isinstance(slot, dict):
                    continue
                player = slot.get("player")
                player = player if isinstance(player, dict) else slot
                player_id = str(slot.get("player_id") or player.get("player_id") or "")
                if not player_id:
                    continue
                sid = str(
                    slot.get("game_player_id") or player.get("game_player_id") or "",
                )
                level = _num(slot.get("game_skill_level", player.get("skill_level")))
                slots.append((player_id, sid, int(level) if level is not None else None))
        out.append({
            "name": str(team.get("name") or ""),
            "rating": _num(stats.get("rating")),
            "win_probability": _num(stats.get("winProbability")),
            "skill_level": _num(skill.get("average")),
            "roster": tuple(slots),
        })
    return tuple(out)


@lru_cache(maxsize=256)
def _profile(player_id: str, api_key: str) -> dict | None:
    data = _get(f"/players/{player_id}", api_key)
    if not isinstance(data, dict):
        return None
    stats = _game_stats(data)
    try:
        elo = int(stats.get("faceit_elo"))
    except (TypeError, ValueError):
        elo = None
    try:
        level = int(stats.get("skill_level"))
    except (TypeError, ValueError):
        level = None
    steam = str(data.get("steam_id_64") or "")
    return {"steam_id_64": steam, "level": level, "elo": elo}


def rank_icons(levels: set[int]) -> dict[int, str]:
    result: dict[int, str] = {}
    base = os.path.join(store.data_dir(), "ranks", "faceit")
    for level in levels:
        try:
            with open(os.path.join(base, f"{level}.svg"), "rb") as file:
                result[level] = "data:image/svg+xml;base64," + base64.b64encode(file.read()).decode("ascii")
        except OSError:
            continue
    return result


def _cache_path(match_id: str) -> Path:
    folder = Path(store.data_dir()) / "cache" / "faceit"
    return folder / (hashlib.sha256(match_id.encode()).hexdigest()[:24] + ".json")


def _cache_read(match_id: str) -> dict | None:
    try:
        data = store.read_json(str(_cache_path(match_id)))
    except Exception:  # noqa: BLE001 - a broken cache file is just a miss
        return None
    if not isinstance(data, dict) or not isinstance(data.get("players"), dict):
        return None
    # v2 added faction names for team labels; older files refetch once.
    if data.get("v") != 2:
        return None
    return data


def _cache_write(match_id: str, players: dict[str, dict], factions: list[dict]) -> None:
    try:
        path = _cache_path(match_id)
        os.makedirs(path.parent, exist_ok=True)
        store.write_json(
            str(path),
            {"v": 2, "fetched_at": time.time(), "players": players, "factions": factions},
        )
    except OSError:
        pass  # an unwritable cache must not break the match page


def _fetch_players(match_id: str, api_key: str) -> tuple[dict[str, dict], list[dict]]:
    """SteamID64 -> {level, elo} plus per-faction team stats and member sids."""
    teams = _match_teams(match_id, api_key)
    flat = [(ti, slot) for ti, team in enumerate(teams) for slot in team["roster"]]
    if not flat:
        return {}, []
    with ThreadPoolExecutor(max_workers=min(10, len(flat))) as pool:
        profiles = list(pool.map(lambda item: _profile(item[1][0], api_key), flat))
    players: dict[str, dict] = {}
    factions = [
        {
            "name": t["name"],
            "rating": t["rating"],
            "win_probability": t["win_probability"],
            "sids": [],
        }
        for t in teams
    ]
    for (ti, (_, roster_sid, roster_level)), profile in zip(flat, profiles):
        if profile is None:
            # no profile (rate limit, deleted account): the roster still
            # carries the match-time level keyed by the game's player id.
            if roster_sid:
                factions[ti]["sids"].append(roster_sid)
            if roster_sid and roster_level is not None and 0 <= roster_level <= 11:
                players[roster_sid] = {"level": roster_level}
            continue
        sid = profile["steam_id_64"] or roster_sid
        if not sid:
            continue
        factions[ti]["sids"].append(sid)
        # the roster's game_skill_level is the level at match time; the
        # profile's skill_level is the current one — the match page wants
        # the former, the profile only fills in when the roster lacks it.
        level = roster_level
        if level is None or not 0 <= level <= 11:
            level = profile["level"]
        entry: dict = {}
        if level is not None and 0 <= level <= 11:
            entry["level"] = level
        if profile["elo"] is not None:
            entry["elo"] = profile["elo"]
        if entry:
            players[sid] = entry
    return players, factions


def demo_match_id(demo_id: str) -> str | None:
    """FACEIT match id linked to a demo (filename UUID or library binding)."""
    return _match_id(demo_id)


def match_info(
    demo_id: str,
    player_sids: list[str],
    server_name: str | None = None,
    player_teams: dict[str, str] | None = None,
) -> dict | None:
    """FACEIT levels and ELO for a demo, matched to demo SteamID64s.

    The demo filename retains the FACEIT match UUID (or the library entry is
    bound to the match by the importer); `server_name` from the demo header
    ("FACEIT.com ...") marks a FACEIT demo even when the filename has none.
    A developer API key is optional: without it the match is detected but no
    levels/ELO are requested. API answers are cached on disk for _CACHE_TTL.
    """
    match_id = _match_id(demo_id)
    is_faceit_server = bool(server_name and _FACEIT_SERVER.search(server_name))
    if not match_id and not is_faceit_server:
        return None
    from sources.faceit import api_key as _api_key

    api_key = _api_key()
    wanted = set(player_sids)
    players: dict[str, dict] = {}
    factions: list[dict] = []
    if match_id and api_key:
        cached = _cache_read(match_id)
        if cached is None:
            players, factions = _fetch_players(match_id, api_key)
            _cache_write(match_id, players, factions)
        else:
            players = cached["players"]
            factions = cached.get("factions") or []
    if not factions and match_id and api_key:
        # a cache file written before team ratings existed: the roster's
        # game player ids are enough to map factions onto demo sides.
        factions = [
            {
                "name": t.get("name") or "",
                "rating": t["rating"],
                "win_probability": t["win_probability"],
                "sids": [sid for _, sid, _ in t["roster"] if sid],
            }
            for t in _match_teams(match_id, api_key)
        ]
    # a FACEIT faction maps to a demo side (T/CT) when all its resolved
    # players sit on the same one; the faction's stats.rating is the team's
    # FACEIT rating shown on the match page.
    team_rating: dict[str, dict] = {}
    team_names: dict[str, str] = {}
    for faction in factions:
        sides = {
            player_teams[sid]
            for sid in faction.get("sids") or []
            if player_teams and sid in player_teams
        }
        if len(sides) == 1:
            side = next(iter(sides))
            team_rating[side] = {
                "rating": faction.get("rating"),
                "win_probability": faction.get("win_probability"),
            }
            if faction.get("name"):
                team_names[side] = faction["name"]
    levels = {
        sid: entry["level"]
        for sid, entry in players.items()
        if sid in wanted and "level" in entry
    }
    elo = {
        sid: entry["elo"]
        for sid, entry in players.items()
        if sid in wanted and "elo" in entry
    }
    return {
        "match_id": match_id or "",
        "configured": bool(api_key),
        "unlinked": not match_id,
        "levels": levels,
        "elo": elo,
        "team_rating": team_rating,
        "team_names": team_names,
        "rank_icons": rank_icons(set(levels.values())),
    }
