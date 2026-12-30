"""benchmarks.json: the user-editable reference bands next to the launcher.

The Dashboard's composite scores (Aim / Utility / Impact) and the tile grades
read their "weak / ok / good / excellent" bands from data/benchmarks.json -
NOT from the code. The file is created on the first Dashboard run from
DEFAULTS below; edit the numbers there and reload the page, no restart needed.

Every entry: {"best": "high" | "low", "bands": [great, ok, weak]} - from the
metric's good direction: the first value is "excellent", the second "ok", the
third "weak" (a share below weak / above weak is a 0). These are rough club
norms for matchmaking / FACEIT, NOT percentiles: no population data ships with
the app, so nothing here ever says "better than X% of players".
"""

from __future__ import annotations

from store.jsonio import read_json, write_json
from store.paths import data_dir, log_note

__all__ = ["DEFAULTS", "BENCH_VERSION", "read_benchmarks", "benchmarks_path"]


def benchmarks_path() -> str:
    """Where the editable benchmark bands live (data/benchmarks.json)."""
    import os

    return os.path.join(data_dir(), "benchmarks.json")


BENCH_VERSION = 2

DEFAULTS: dict[str, dict] = {
    # ---- core performance (rough club-level reference bands)
    "rating": {"best": "high", "bands": [1.40, 1.10, 0.90]},
    "kd": {"best": "high", "bands": [1.40, 1.00, 0.70]},
    "adr": {"best": "high", "bands": [90.0, 75.0, 60.0]},
    "win_rate": {"best": "high", "bands": [60.0, 50.0, 40.0]},
    "round_win": {"best": "high", "bands": [60.0, 50.0, 40.0]},
    "kpr": {"best": "high", "bands": [0.85, 0.70, 0.55]},
    # ---- aim
    "aim_err_deg": {"best": "low", "bands": [1.5, 3.0, 6.0]},
    "onhead_pct": {"best": "high", "bands": [35.0, 25.0, 15.0]},
    "first_acc_pct": {"best": "high", "bands": [40.0, 25.0, 15.0]},
    "accuracy_pct": {"best": "high", "bands": [28.0, 18.0, 10.0]},
    "cs_pct": {"best": "high", "bands": [70.0, 50.0, 30.0]},
    "hs_kills_pct": {"best": "high", "bands": [60.0, 40.0, 20.0]},
    # ---- utility
    "enemies_per_flash": {"best": "high", "bands": [1.2, 0.7, 0.3]},
    "blind_s_per_flash": {"best": "high", "bands": [2.2, 1.2, 0.5]},
    "team_flashed_per_match": {"best": "low", "bands": [1.0, 3.0, 6.0]},
    "unused_value_per_death": {"best": "low", "bands": [150.0, 400.0, 800.0]},
    "nades_per_round": {"best": "high", "bands": [1.2, 0.8, 0.4]},
    "util_dmg_per_round": {"best": "high", "bands": [10.0, 5.0, 2.0]},
    # ---- impact
    "open_wr_pct": {"best": "high", "bands": [55.0, 45.0, 35.0]},
    "traded_pct": {"best": "high", "bands": [40.0, 25.0, 12.0]},
    "kast_pct": {"best": "high", "bands": [78.0, 70.0, 62.0]},
    "clutch_pct": {"best": "high", "bands": [45.0, 30.0, 15.0]},
    "open_attempts_per_round": {"best": "high", "bands": [0.25, 0.15, 0.07]},
    # ---- movement / discipline
    "risky_pct": {"best": "low", "bands": [10.0, 25.0, 45.0]},
    "moving_pct": {"best": "low", "bands": [20.0, 40.0, 60.0]},
    "settle_ms": {"best": "low", "bands": [80.0, 150.0, 260.0]},
}


def read_benchmarks() -> dict:
    """The benchmark bands: the user's file where it exists, the defaults where
 it does not. A broken or partial file never breaks the app: the defaults
 fill the gaps, and an unreadable file is rewritten on the next Dashboard
 run."""
    got = read_json(benchmarks_path())
    if not got or not isinstance(got.get("metrics"), dict):
        got = {}
    metrics = {k: dict(v) for k, v in DEFAULTS.items()}
    user = got.get("metrics") or {}
    for k, v in user.items():
        if (
            k in metrics
            and isinstance(v, dict)
            and isinstance(v.get("bands"), (list, tuple))
            and len(v["bands"]) == 3
        ):
            metrics[k] = {"best": v.get("best") or DEFAULTS[k]["best"],
                          "bands": list(v["bands"])}
    # v1 shipped an outdated Rating 1.0 band. Upgrade only that untouched
    # default; preserve any user-edited thresholds without modification.
    old_rating = {"best": "high", "bands": [1.20, 0.90, 0.60]}
    try:
        old_version = int(got.get("version", 0))
    except (TypeError, ValueError):
        old_version = 0
    if old_version < 2 and user.get("rating") == old_rating:
        metrics["rating"] = dict(DEFAULTS["rating"])
    out = {"version": BENCH_VERSION, "metrics": metrics}
    if got != out:
        write_benchmarks(out)
    return out


def write_benchmarks(d: dict) -> bool:
    """(Re)write benchmarks.json; a failure only notes the log - the app runs
 on the defaults."""
    if not write_json(benchmarks_path(), d):
        log_note("benchmarks", "benchmarks.json write failed")
        return False
    return True
