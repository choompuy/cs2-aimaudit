"""Utility (grenades): the parser frames of core.nades, the per-player rules of
core.utility, and the Utility tab on a fake match."""

import numpy as np
import pandas as pd

import app_driver as ad
import core
from core.nades import blind_rows, held_at_death, nade_throws, util_damage
from core.utility import FLASH_MIN_S, utility_table
from fakes import S1, make_match, make_match_sides

WINDOWS = {1: (0, 1000), 2: (2000, 3000)}


def test_nade_frames_keep_played_rounds_and_kinds():
    fires = pd.DataFrame(
        {
            "tick": [10, 20, 30, 1500, 2100],
            "user_steamid": ["A", "A", "B", "A", "B"],
            "weapon": ["weapon_flashbang", "weapon_ak47", "weapon_incgrenade", "weapon_hegrenade", "weapon_decoy"],
        }
    )
    nd = nade_throws(fires, WINDOWS)
    # the rifle is no grenade; the HE between the rounds is dropped
    assert list(nd["kind"]) == ["flash", "molotov", "decoy"]
    assert list(nd["round"]) == [1, 1, 2]

    hurts = pd.DataFrame(
        {
            "tick": [100, 110, 120, 2200],
            "attacker_steamid": ["A", "A", "A", "B"],
            "user_steamid": ["X", "A", "X", "A"],
            "weapon": ["hegrenade", "hegrenade", "ak47", "inferno"],
            "dmg_health": [40, 12, 27, 8],
        }
    )
    uh = util_damage(hurts, WINDOWS)
    # self damage and the gun hit left out; the fire is "fire"
    assert list(zip(uh["attacker"], uh["victim"], uh["kind"], uh["dmg"], strict=True)) == [
        ("A", "X", "he", 40), ("B", "A", "fire", 8)
    ]

    bl = blind_rows(
        pd.DataFrame(
            {
                "tick": [100, 1500],
                "attacker_steamid": ["A", "A"],
                "user_steamid": ["X", "X"],
                "blind_duration": [2.0, 3.0],
                "entityid": [7, 8],
            }
        ),
        WINDOWS,
    )
    assert list(bl["dur"]) == [2.0] and list(bl["entity"]) == [7]
    # an old parser without attacker_steamid: no blinds rather than wrong ones
    assert not len(blind_rows(pd.DataFrame({"tick": [1], "user_steamid": ["X"], "blind_duration": [1.0]}), WINDOWS))


def test_held_at_death_reads_the_inventory_a_tick_before():
    # steamids as the parser gives them: deaths fixed already, the tick rows raw floats
    deaths = pd.DataFrame({"tick": [500, 2500], "user_steamid": ["111", "222"]})
    lookup = {111.0: ["111"], 222.0: ["222"]}

    class P:
        def parse_ticks(self, props, ticks=None):
            assert ticks == [499, 2499]
            return pd.DataFrame(
                {
                    "tick": [499, 2499],
                    "steamid": [111.0, 222.0],
                    "inventory": [
                        ["AK-47", "Flashbang", "Flashbang", "Smoke Grenade", "Incendiary Grenade"],
                        ["Glock-18"],
                    ],
                }
            )

    h = held_at_death(P(), deaths, lookup, {}, WINDOWS)
    a = h[h["sid"] == "111"].iloc[0]
    assert (a["flash"], a["smoke"], a["incendiary"], a["value"]) == (2, 1, 1, 2 * 200 + 300 + 500)
    assert h[h["sid"] == "222"].iloc[0]["value"] == 0

    class Old:
        def parse_ticks(self, props, ticks=None):
            raise RuntimeError("unknown prop")

    assert held_at_death(Old(), deaths, lookup, {}, WINDOWS) is None


def _demo(held="default"):
    """Two rounds, A/B CT and X/Y T in round 1, the sides swapped in round 2."""
    r1 = {"A": "CT", "B": "CT", "X": "T", "Y": "T"}
    r2 = {s: ("T" if v == "CT" else "CT") for s, v in r1.items()}
    deaths = pd.DataFrame(
        {
            "tick": [500, 2500],
            "total_rounds_played": [0, 1],
            "attacker_steamid": ["B", "A"],
            "user_steamid": ["Y", "X"],
            "assister_steamid": ["A", "<NA>"],
            "assistedflash": [True, False],
        }
    )
    nades = pd.DataFrame(
        {
            "tick": [50, 60, 2050, 70, 2070],
            "round": [1, 1, 2, 1, 2],
            "sid": ["A", "A", "A", "X", "X"],
            "kind": ["flash", "he", "flash", "smoke", "molotov"],
        }
    )
    blinds = pd.DataFrame(
        [
            (100, 1, "A", "X", 2.0),   # enemy: counts
            (100, 1, "A", "Y", FLASH_MIN_S - 0.1),  # too short
            (100, 1, "A", "A", 3.0),   # himself: nobody's
            (100, 1, "A", "B", 1.0),   # a teammate
            (600, 1, "A", "Y", 1.5),   # Y died at 500: no flash
            (2100, 2, "A", "X", 1.0),  # after the swap: still an enemy
        ],
        columns=["tick", "round", "attacker", "victim", "dur"],
    ).assign(entity=1)
    util_hurts = pd.DataFrame(
        [
            (60, 1, "A", "X", 40.0, "he"),
            (60, 1, "A", "B", 10.0, "he"),     # team damage
            (2070, 2, "X", "A", 20.0, "fire"),  # X is CT now, A is T: enemy
        ],
        columns=["tick", "round", "attacker", "victim", "dmg", "kind"],
    )
    if held == "default":
        held = pd.DataFrame(
            [
                (500, 1, "Y", 1, 1, 0, 0, 0, 0, 500),
                (2500, 2, "X", 0, 0, 0, 0, 0, 0, 0),
            ],
            columns=["tick", "round", "sid", "flash", "smoke", "he", "molotov", "decoy", "incendiary", "value"],
        )

    class _Demo:
        players = pd.DataFrame({"sid": list(r1)})
        round_windows = WINDOWS
        sides = {1: r1, 2: r2}
        teams = dict(r1)

        def side_at(self, r, sid):
            return self.sides.get(int(r), {}).get(sid) or self.teams.get(sid, "?")

    d = _Demo()
    d.deaths, d.nades, d.blinds, d.util_hurts, d.held = deaths, nades, blinds, util_hurts, held
    return d


def _row(df, sid):
    return df[df["sid"] == sid].iloc[0]


def test_utility_table_rules():
    ut = utility_table(_demo())
    a, x, y = _row(ut, "A"), _row(ut, "X"), _row(ut, "Y")
    assert (a["thrown"], a["flash"], a["he"], a["rounds"]) == (3, 2, 1, 2)
    assert (a["enemies_flashed"], a["enemy_blind_s"]) == (2, 3.0)
    assert (a["team_flashed"], a["team_blind_s"]) == (1, 1.0)
    assert a["flash_assists"] == 1
    assert (a["he_dmg"], a["util_dmg"], a["team_util_dmg"]) == (40.0, 40.0, 10.0)
    assert (x["fire_dmg"], x["thrown"], x["smoke"], x["molotov"]) == (20.0, 2, 1, 1)
    assert (y["deaths_held"], y["unused"], y["unused_value"]) == (1, 2, 500)
    assert (x["deaths_held"], x["unused"]) == (1, 0)
    assert (a["deaths_held"], a["unused"]) == (0, 0)


def test_utility_table_follows_side_filter_and_unknown_held():
    ct = utility_table(_demo(), core.Filters(side="CT"))
    a, x = _row(ct, "A"), _row(ct, "X")
    # A was CT in round 1 only, X in round 2 only
    assert (a["rounds"], a["thrown"], a["enemies_flashed"], a["flash_assists"], a["he_dmg"]) == (1, 2, 1, 1, 40.0)
    assert (x["rounds"], x["thrown"], x["molotov"], x["fire_dmg"]) == (1, 1, 1, 20.0)
    # the held inventory unknown (old parser): NaN, not "nothing left"
    nh = utility_table(_demo(held=None))
    assert nh[["deaths_held", "unused", "unused_value"]].isna().all().all()
    # a demo parsed before the utility frames: empty, the page says so
    d = _demo()
    d.nades = None
    assert not core.utility_known(d) and not len(utility_table(d))


def test_utility_tab_draws_both_teams():
    m = make_match()
    ev = m["events"]
    fires = ev["weapon_fire"]
    extra = fires.iloc[[2]].copy()
    extra["tick"], extra["weapon"] = 105, "weapon_flashbang"
    ev["weapon_fire"] = pd.concat([fires, extra], ignore_index=True)
    at = ad.open_demo(m, "utility.dem", me=S1)
    ad.goto(at, "utility")
    assert not at.exception, ad.err_of(at)
    keys = [k for k in ad.RAWS if k.startswith("ut_grid_")]
    assert sorted(keys) == ["ut_grid_CT", "ut_grid_T"], keys
    rows = ad.RAWS[keys[0]]
    assert {"u_thrown", "u_ef", "u_unused"} <= set(rows)
    allp = np.concatenate([np.asarray(ad.RAWS[k]["u_flash"]) for k in keys])
    assert allp.sum() == 1, "the one flashbang thrown in round 1"
    # the shooting numbers keep ignoring the grenade
    ad.goto(at, "overview")
    assert sum(ad.RAWS["ov_all"]["shots"]) == 6


def test_utility_tab_has_only_rounds_and_side_filters():
    """Grenades are no gun numbers: the weapon and distance filters are neither drawn
    nor applied on the Utility tab, and its Reset leaves them to the other tabs."""
    at = ad.open_demo(make_match_sides(), "utility_flt.dem", me=S1)
    ad.set_chips(at, "flt_weapons", ["ak47"])
    ad.goto(at, "utility")
    assert not at.exception, ad.err_of(at)
    for kind, k in (("pills", "flt_preset"), ("segmented_control", "flt_side")):
        assert ad.widget(at, kind, k) is not None, f"{k} in the bar"
    assert ad.widget(at, "selectbox", "flt_dist") is None, "no distance filter"
    assert ad.widget(at, "pills", "flt_classes") is None, "no weapons filter"
    assert at.button(key="flt_reset").disabled, "the hidden weapon pick is nothing to reset here"
    ad.act(at, "side CT", lambda: ad.ctl(at, "segmented_control", "flt_side").set_value("CT").run())
    ad.act(at, "reset", lambda: at.button(key="flt_reset").click().run())
    assert ad.ss_get(at, "flt_side") == "all"
    assert ad.ss_get(at, "flt_weapons") == ["ak47"], "the other tabs keep their weapon pick"
    ad.goto(at, "overview")
    assert ad.widget(at, "selectbox", "flt_dist") is not None
