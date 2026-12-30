import numpy as np
import pandas as pd

from core import dashagg as dsg


def test_vectorized_causes_match_the_row_rules():
    rng = np.random.default_rng(7)
    n = 400
    flag = lambda p: pd.array(rng.choice([True, False, None], n, p=p), dtype="boolean")  # noqa: E731
    lost = pd.DataFrame({
        "res": "death",
        "lc": flag([0.1, 0.8, 0.1]), "fl": flag([0.1, 0.8, 0.1]),
        "sl": flag([0.1, 0.8, 0.1]), "rk": flag([0.2, 0.7, 0.1]),
        "first": rng.choice(["me", "opp", "same", None], n),
        "err": np.where(rng.random(n) < 0.2, np.nan, rng.uniform(0, 12, n)),
        "spd": np.where(rng.random(n) < 0.2, np.nan, rng.uniform(0, 300, n)),
    })
    expected = [dsg.cause_of(row) for _, row in lost.iterrows()]
    assert list(dsg._causes(lost)) == expected
    assert list(dsg._causes(lost.drop(columns=["lc", "rk", "err"]))) == [
        dsg.cause_of(row) for _, row in lost.drop(columns=["lc", "rk", "err"]).iterrows()
    ]
