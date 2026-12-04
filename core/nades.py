"""The utility (grenade) frames of a parsed demo: throws, blinds, utility damage and the
grenades a player still carried when he died. load_demo builds them next to the gun
frames; core.utility turns them into per-player numbers.

Every frame carries the 1-based ``round`` of its tick (core.model.round_of_tick):
rows outside the played rounds (warmup, knife round, between restarts) are dropped,
so the frames need no warmup / pre-live pass of their own."""

from __future__ import annotations

import pandas as pd

from core.ids import fix_ids
from core.model import NA, norm_weapon, round_of_tick

__all__ = [
    "KINDS",
    "NADE_PRICE",
    "blind_rows",
    "held_at_death",
    "nade_throws",
    "util_damage",
]

# what a thrown grenade counts as (weapon_fire's item): the incendiary is the CT
# molotov, one kind for both
NADE_KIND = {
    "flashbang": "flash",
    "smokegrenade": "smoke",
    "hegrenade": "he",
    "molotov": "molotov",
    "incgrenade": "molotov",
    "decoy": "decoy",
}
KINDS = ("flash", "smoke", "he", "molotov", "decoy")

# the damage of a grenade (player_hurt's weapon): the explosion or the fire
DMG_KIND = {"hegrenade": "he", "inferno": "fire", "molotov": "fire", "incgrenade": "fire"}

# the inventory names (parse_ticks "inventory") -> kind and price; the incendiary
# keeps its own price
INV_KIND = {
    "Flashbang": "flash",
    "Smoke Grenade": "smoke",
    "High Explosive Grenade": "he",
    "Molotov": "molotov",
    "Incendiary Grenade": "incendiary",
    "Decoy Grenade": "decoy",
}
NADE_PRICE = {
    "flash": 200,
    "smoke": 300,
    "he": 300,
    "molotov": 400,
    "incendiary": 500,
    "decoy": 50,
}
_HELD = ("flash", "smoke", "he", "molotov", "decoy")


def _with_round(df: pd.DataFrame, windows: dict) -> pd.DataFrame:
    """``df`` with the round of every tick; rows outside the played rounds dropped."""
    if not len(df) or "tick" not in df.columns or not windows:
        return df.iloc[:0].assign(round=pd.Series(dtype="int64"))
    rd = df["tick"].map(lambda t: round_of_tick(windows, t))
    out = df[rd.notna()].copy()
    out["round"] = rd[rd.notna()].astype("int64")
    return out


def _sid(s: pd.Series) -> pd.Series:
    return s.astype(str)


def nade_throws(fires: pd.DataFrame, windows: dict) -> pd.DataFrame:
    """Every grenade thrown: tick, round, sid, kind (see NADE_KIND). ``fires``: the
    weapon_fire rows with the steamids already fixed."""
    cols = ["tick", "round", "sid", "kind"]
    if not len(fires) or not {"tick", "user_steamid", "weapon"} <= set(fires.columns):
        return pd.DataFrame(columns=cols)
    kind = fires["weapon"].map(norm_weapon).map(NADE_KIND)
    got = fires[kind.notna()]
    out = pd.DataFrame(
        {
            "tick": pd.to_numeric(got["tick"], errors="coerce"),
            "sid": _sid(got["user_steamid"]),
            "kind": kind[kind.notna()],
        }
    ).dropna(subset=["tick"])
    out = out[out["sid"] != str(NA)]
    out["tick"] = out["tick"].astype("int64")
    return _with_round(out, windows)[cols].reset_index(drop=True)


def util_damage(hurts: pd.DataFrame, windows: dict) -> pd.DataFrame:
    """Every grenade hurt (explosion, fire): tick, round, attacker, victim, dmg (health,
    overkill already capped), kind he / fire. Self damage left out; team damage stays
    (core.utility tells it apart by the round's sides)."""
    cols = ["tick", "round", "attacker", "victim", "dmg", "kind"]
    need = {"tick", "attacker_steamid", "user_steamid", "weapon", "dmg_health"}
    if not len(hurts) or not need <= set(hurts.columns):
        return pd.DataFrame(columns=cols)
    kind = hurts["weapon"].map(norm_weapon).map(DMG_KIND)
    got = hurts[kind.notna()]
    out = pd.DataFrame(
        {
            "tick": pd.to_numeric(got["tick"], errors="coerce"),
            "attacker": _sid(got["attacker_steamid"]),
            "victim": _sid(got["user_steamid"]),
            "dmg": pd.to_numeric(got["dmg_health"], errors="coerce").fillna(0.0),
            "kind": kind[kind.notna()],
        }
    ).dropna(subset=["tick"])
    na = str(NA)
    out = out[(out["attacker"] != na) & (out["victim"] != na)]
    out = out[out["attacker"] != out["victim"]]
    out["tick"] = out["tick"].astype("int64")
    return _with_round(out, windows)[cols].reset_index(drop=True)


def blind_rows(blinds: pd.DataFrame | None, windows: dict) -> pd.DataFrame:
    """Every player_blind: tick, round, attacker (the thrower), victim, dur (seconds),
    entity (the flashbang: one throw blinds several players). Steamids fixed."""
    cols = ["tick", "round", "attacker", "victim", "dur", "entity"]
    need = {"tick", "attacker_steamid", "user_steamid", "blind_duration"}
    if blinds is None or not len(blinds) or not need <= set(blinds.columns):
        return pd.DataFrame(columns=cols)
    out = pd.DataFrame(
        {
            "tick": pd.to_numeric(blinds["tick"], errors="coerce"),
            "attacker": _sid(blinds["attacker_steamid"]),
            "victim": _sid(blinds["user_steamid"]),
            "dur": pd.to_numeric(blinds["blind_duration"], errors="coerce"),
            "entity": (
                pd.to_numeric(blinds["entityid"], errors="coerce")
                if "entityid" in blinds.columns
                else float("nan")
            ),
        }
    ).dropna(subset=["tick", "dur"])
    na = str(NA)
    out = out[(out["attacker"] != na) & (out["victim"] != na)]
    out["tick"] = out["tick"].astype("int64")
    return _with_round(out, windows)[cols].reset_index(drop=True)


def held_at_death(p, deaths: pd.DataFrame, flookup, name_to_sid, windows: dict):
    """The grenades every player still carried when he died (unused utility): tick,
    round, sid, one count per kind of _HELD, incendiary, value ($). Read a tick before
    the death; None when the parser cannot read inventories (unknown, not "none")."""
    if not len(deaths) or not {"tick", "user_steamid"} <= set(deaths.columns):
        return None
    dd = pd.DataFrame(
        {
            "tick": pd.to_numeric(deaths["tick"], errors="coerce"),
            "sid": _sid(deaths["user_steamid"]),
        }
    ).dropna(subset=["tick"])
    dd = dd[dd["sid"] != str(NA)]
    dd["tick"] = dd["tick"].astype("int64")
    dd = _with_round(dd, windows)
    if not len(dd):
        return None
    ticks = sorted({max(0, int(t) - 1) for t in dd["tick"]})
    try:
        inv = p.parse_ticks(["inventory"], ticks=ticks)
    except Exception:  # noqa: BLE001 - old parser / prop unavailable
        return None
    if inv is None or not len(inv) or not {"inventory", "steamid", "tick"} <= set(inv.columns):
        return None
    inv = inv.copy()
    inv["sid"] = fix_ids(
        inv["steamid"], flookup, inv["name"] if "name" in inv.columns else None, name_to_sid
    ).astype(str)
    held = {
        (int(t), s): lst
        for t, s, lst in zip(inv["tick"], inv["sid"], inv["inventory"], strict=True)
    }
    rows = []
    for t, rnd, sid in zip(dd["tick"], dd["round"], dd["sid"], strict=True):
        lst = held.get((max(0, int(t) - 1), sid))
        if lst is None:
            continue
        cnt = dict.fromkeys(_HELD + ("incendiary",), 0)
        for item in lst:
            k = INV_KIND.get(str(item))
            if k:
                cnt[k] += 1
        value = sum(NADE_PRICE[k] * n for k, n in cnt.items())
        rows.append({"tick": int(t), "round": int(rnd), "sid": sid, **cnt, "value": value})
    cols = ["tick", "round", "sid", *_HELD, "incendiary", "value"]
    return pd.DataFrame(rows, columns=cols)
