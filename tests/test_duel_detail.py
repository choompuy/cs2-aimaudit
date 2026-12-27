"""The per-duel breakdown: when the opponent came into view and what followed."""

from types import SimpleNamespace

import pandas as pd

from core.duel_detail import duel_details, spotted_since
from core.loader import _parse_sight


def test_the_contact_is_the_unbroken_run_before_the_shot():
    seen = [400, 404, 408, 900, 904, 912, 920]
    assert spotted_since(seen, 920, 700) == 900  # the earlier glimpse is another contact
    assert spotted_since(seen, 1000, 700) is None  # lost long before the shot
    assert spotted_since([704, 708], 708, 700) is None  # already in view as the window opened


def test_both_sides_of_a_duel_are_broken_down():
    row = {
        "round": 1, "tick": 1000, "result": "kill", "opponent": "2", "weapon": "ak47", "opp_weapon": "awp",
        "headshot": True, "distance": 12.34, "first": "me", "my_first_tick": 940, "opp_first_tick": float("nan"),
        "my_err": 1.26, "opp_err": float("nan"), "my_speed": 12.0, "opp_speed": float("nan"),
        "my_shots_raw": 3, "opp_shots_raw": 0,
    }
    demo = SimpleNamespace(tickrate=64, sight={(1000, "1", "2"): list(range(924, 1001, 4))})
    shots = pd.DataFrame([{"sid": "1", "tick": 940, "stop": "stopped", "counter_strafe": True}])
    hurts = pd.DataFrame([{"tick": 956, "attacker_steamid": "1", "user_steamid": "2", "dmg_health": 140}])
    [duel] = duel_details(demo, "1", pd.DataFrame([row]), shots, hurts)
    assert duel["me"] == {
        "reaction_ms": 250, "damage_ms": 500, "aim_err": 1.3, "speed": 12.0, "stop": "stopped",
        "counter_strafe": True, "shots": 3, "hits": 1, "damage": 100,
    }
    assert duel["them"]["reaction_ms"] is None and duel["them"]["hits"] == 0


def test_visibility_is_read_around_each_death():
    class Parser:
        def parse_ticks(self, props, ticks):
            rows = [{"tick": t, "steamid": "2", "approximate_spotted_by": [1] if t >= 980 else []} for t in ticks]
            return pd.DataFrame(rows)

    deaths = pd.DataFrame([{"tick": 1000, "attacker_steamid": "1", "user_steamid": "2"}])
    sight = _parse_sight(Parser(), deaths, {1.0: ["1"], 2.0: ["2"]}, {}, 64)
    assert sight[(1000, "1", "2")][0] == 980 and (1000, "2", "1") not in sight
