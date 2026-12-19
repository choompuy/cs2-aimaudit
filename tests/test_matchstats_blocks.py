import pandas as pd

from core import matchstats


def test_weapon_without_a_first_shot_hit_counts_zero():
    """A weapon whose first shots all missed has no first-hit group: 0, not a crash."""
    shots = pd.DataFrame({
        "tick": [1, 2, 3, 4],
        "weapon": ["ak47", "ak47", "awp", "awp"],
        "hit": [True, False, False, False],
        "first_shot": [True, False, True, False],
        "dist": [100.0, 120.0, 800.0, 900.0],
        "speed": [0.0, 10.0, 0.0, 0.0],
    })
    blocks = matchstats._weapon_blocks(shots, pd.DataFrame())
    assert blocks["ak47"]["first_hits"] == 1
    assert blocks["awp"]["first_shots"] == 1 and blocks["awp"]["first_hits"] == 0
