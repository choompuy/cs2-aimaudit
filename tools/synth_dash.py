"""A dev-only generator of synthetic Dashboard data (a seeded RNG), so every
graph can be checked without a single real demo.

What it does:
- writes N placeholder .dem files into data/demos/ and registers them in the
 library (like a manual add);
- writes a v4 matchstats cache per match with plausible numbers: duels with
 aim errors, bias, flags, positions, utility blocks, bullet ladders - enough
 for all eight tabs;
- `--clean` removes exactly what it created (it tags its own entries in
 library.json via the file names it wrote, demo names start with `synth_`).

It is DEV-ONLY: run it when you develop the Dashboard, run `--clean` when
done. The queue never touches the placeholders (their caches are present and
current); nothing lands in %TEMP% and nothing leaves the machine. NOTE: the
cache file names embed the parser's code version - after changing anything
under core/, re-run the tool so the caches match again (otherwise the queue
tries to re-parse the placeholders and reports errors).

Usage:
    python tools\\synth_dash.py --matches 40 --seed 7
    python tools\\synth_dash.py --clean
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import datetime, timedelta, UTC
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import store  # noqa: E402
from core.matchstats import STATS_VERSION  # noqa: E402

MAPS = ("de_mirage", "de_dust2", "de_inferno", "de_nuke", "de_ancient",
        "de_anubis", "de_vertigo")
WEAPONS = (("ak47", "rifle"), ("m4a4", "rifle"), ("awp", "sniper"),
           ("deagle", "pistol"), ("glock", "pistol"), ("mp9", "smg"))
SID = "76561111111111111"
N_ROUNDS = 24
BANDS = (("close", 0, 500), ("mid", 500, 1500), ("long", 1500, 4000))
KINDS = ("competitive", "premier", "faceit")


def _synth_duel(rng: random.Random, r: int) -> dict:
    """One duel row of round r."""
    w, cls = rng.choice(WEAPONS)
    band = rng.choices(("close", "mid", "long"), (0.4, 0.45, 0.15))[0]
    lo, hi = next((lo, hi) for name, lo, hi in BANDS if name == band)
    d = rng.uniform(lo, hi)
    err = max(0.15, rng.gauss(2.6 + (0.9 if band == "long" else 0.0), 1.4))
    dyaw = rng.gauss(0.6, 1.1)      # a systematic drift to the left
    dpitch = rng.gauss(1.3, 0.9)    # ...and below the head
    kill = rng.random() < 0.30 + 0.12 * (err < 2.0) - 0.08 * (d > 1500)
    return {
        "r": r, "res": "kill" if kill else "death", "w": w, "c": cls,
        "s": rng.choice(("CT", "T")), "d": round(d, 1),
        "dur": round(abs(rng.gauss(0.45, 0.18)) + 0.05, 2),
        "err": round(err, 2), "errhw": round(err / 1.3, 2),
        "dy": round(dyaw, 2), "dp": round(dpitch, 2),
        "spd": round(abs(rng.gauss(60, 90)), 1),
        "sh": rng.randint(1, 9),
        "rsec": round(rng.uniform(2, 105), 1),
        "ow": rng.choice((WEAPONS[0][0], "")),
        "first": rng.choices(
            ("me", "opp", "simultaneous", "none"), (45, 45, 6, 4)
        )[0],
        "hs": rng.random() < 0.45,
        "oh": rng.random() < 0.28,
        "op": rng.random() < 0.25, "lc": rng.random() < 0.06,
        "ns": rng.random() < 0.03, "ts": rng.random() < 0.05,
        "ab": rng.random() < 0.04, "pn": rng.random() < 0.06,
        "fh": rng.random() < 0.32, "fl": rng.random() < 0.05,
        "sl": rng.random() < 0.05, "rk": rng.random() < 0.14,
        "tr": rng.random() < 0.10, "td": rng.random() < 0.22,
        "bp": rng.random() < 0.25,
        "kx": round(rng.uniform(-1500, 1500), 1),
        "ky": round(rng.uniform(-1500, 1500), 1),
        "vx": round(rng.uniform(-1500, 1500), 1),
        "vy": round(rng.uniform(-1500, 1500), 1),
        "iso": round(abs(rng.gauss(600, 450)), 1),
    }


def _synth_headline(rng: random.Random, when: datetime, idx: int, kills: int, deaths: int) -> dict:
    return {
        "version": STATS_VERSION,
        "map": MAPS[idx % len(MAPS)],
        "tickrate": rng.choice((64.0, 64.0, 128.0)),
        "rounds": N_ROUNDS,
        "score": [13, 11],
        "result": rng.choice(("win", "loss", "win", "win")),
        "kills": kills, "deaths": deaths, "kd": round(kills / max(1, deaths), 2),
        "adr": round(rng.gauss(78, 12), 1),
        "hs_pct": round(rng.gauss(44, 8), 1),
        "accuracy": round(rng.gauss(23, 3), 1),
        "open_win_pct": round(rng.gauss(49, 8), 1),
        "me_sid": SID, "me_name": "Synthetic",
        "played_at": when.isoformat(),
        "shots": int(rng.gauss(240, 30)),
        "hits": int(rng.gauss(240 * 0.23, 10)),
        "hs_kills": int(kills * 0.45),
        "open_attempts": int(rng.gauss(11, 2)),
        "open_wins": int(rng.gauss(5.2, 1.5)),
        "first_shots": int(rng.gauss(60, 8)),
        "first_hits": int(rng.gauss(60 * 0.27, 4)),
        "aim_err": round(rng.gauss(2.6, 0.4), 1),
        "duration": round(rng.gauss(0.45, 0.05), 2),
        "trade_kills": int(rng.gauss(3, 1)),
        "traded_deaths": int(rng.gauss(3.2, 1)),
    }


def _synth_aim(rng: random.Random) -> dict:
    """Movement, hitgroup, flash / slow and flick numbers."""
    return {
        "speed_shots": int(rng.gauss(230, 25)),
        "still_shots": int(rng.gauss(230 * 0.55, 15)),
        "hs_hits": round(rng.gauss(30, 5), 1),
        "hitgroups": {
            "head": [int(rng.gauss(30, 5)), int(rng.gauss(115, 20))],
            "chest": [int(rng.gauss(28, 5)), int(rng.gauss(84, 15))],
            "stomach": [int(rng.gauss(14, 3)), int(rng.gauss(59, 10))],
            "left_arm": [int(rng.gauss(7, 2)), int(rng.gauss(14, 4))],
            "right_arm": [int(rng.gauss(8, 2)), int(rng.gauss(16, 4))],
            "left_leg": [int(rng.gauss(6, 2)), int(rng.gauss(21, 5))],
            "right_leg": [int(rng.gauss(6, 2)), int(rng.gauss(21, 5))],
            "neck": [int(rng.gauss(3, 1)), int(rng.gauss(10, 3))],
        },
        "stops": {"stopped": int(rng.gauss(28, 5)),
                  "standing": int(rng.gauss(96, 8)),
                  "moving": int(rng.gauss(102, 9)), "counter": int(rng.gauss(17, 4))},
        "fl_known": int(rng.gauss(230, 20)), "fl_shots": int(rng.gauss(9, 3)),
        "sl_known": int(rng.gauss(230, 20)), "sl_shots": int(rng.gauss(11, 3)),
        "flick": [round(abs(rng.gauss(22, 14)), 1) for _ in range(55)],
        "settle": [round(abs(rng.gauss(140, 70)) + 20, 0) for _ in range(40)],
    }


def _synth_round_facts(rng: random.Random) -> dict:
    """KAST, assists, multi-kills and clutches."""
    return {
        "kast_rounds": int(rng.gauss(17.5, 1.6)),
        "kast_k": int(rng.gauss(15.5, 1.8)),
        "kast_a": int(rng.gauss(5.5, 1.2)),
        "kast_s": int(rng.gauss(9.5, 1.2)),
        "kast_t": int(rng.gauss(3.2, 0.8)),
        "died_rounds": N_ROUNDS - int(rng.gauss(9.5, 1.2)),
        "rounds_won": int(rng.gauss(12.5, 1.8)),
        "assists": int(rng.gauss(4.5, 1.2)),
        "flash_assists": int(rng.gauss(2.2, 1.0)),
        "mk": [0, int(rng.gauss(9, 1.5)), int(rng.gauss(5, 1.2)),
               int(rng.gauss(1.2, 0.8)), 0, 0],
        "clutches": {str(x): [int(rng.gauss(1.5, 1)) if x < 3 else 0,
                              int(rng.gauss(0.5, 0.5)) if x < 3 else 0]
                     for x in range(1, 6)},
    }


def _synth_sides(kills: int, deaths: int) -> dict:
    side_ct = N_ROUNDS // 2
    return {
        "CT": {"rounds": side_ct, "kills": kills // 2,
               "deaths": deaths // 2, "shots": 110, "hits": 26,
               "first_shots": 30, "first_hits": 9, "adr": 76.0,
               "hs_kills": 3, "open_attempts": 5, "open_wins": 3,
               "kast_rounds": 9, "died_rounds": 7, "rounds_won": 7,
               "assists": 2, "flash_assists": 1, "speed_shots": 110,
               "still_shots": 62, "kast_k": 7, "kast_a": 3, "kast_s": 5,
               "kast_t": 2, "mk": [0, 5, 2, 0, 0, 0],
               "clutches": {str(x): [0, 0] for x in range(1, 6)}},
        "T": {"rounds": side_ct, "kills": kills - kills // 2,
              "deaths": deaths - deaths // 2, "shots": 120, "hits": 28,
              "first_shots": 32, "first_hits": 10, "adr": 80.0,
              "hs_kills": 4, "open_attempts": 6, "open_wins": 2,
              "kast_rounds": 9, "died_rounds": 8, "rounds_won": 5,
              "assists": 3, "flash_assists": 1, "speed_shots": 120,
              "still_shots": 66, "kast_k": 8, "kast_a": 2, "kast_s": 4,
              "kast_t": 2, "mk": [0, 4, 3, 1, 0, 0],
              "clutches": {str(x): [1 if x == 1 else 0, 1 if x == 1 else 0]
                           for x in range(1, 6)}},
    }


def _synth_weapons(rng: random.Random) -> dict:
    return {
        w: {
            "shots": int(rng.gauss(90 if cls == "rifle" else 30, 12)),
            "hits": int(rng.gauss(20 if cls == "rifle" else 7, 4)),
            "first_shots": int(rng.gauss(22 if cls == "rifle" else 8, 3)),
            "first_hits": int(rng.gauss(6 if cls == "rifle" else 2, 1.4)),
            "kills": int(rng.gauss(7 if cls == "rifle" else 3, 1.5)),
            "deaths": int(rng.gauss(6 if cls == "rifle" else 2, 1.2)),
            "hs_kills": int(rng.gauss(3, 1)),
            "err_med": round(rng.gauss(2.4 if cls != "sniper" else 4.1, 0.5), 1),
            "mov": round(rng.gauss(35, 8), 1),
            "rsk": round(rng.gauss(18, 6), 1),
            "med_d": round(rng.gauss(900, 250), 0),
            "med_s": round(abs(rng.gauss(90, 60)), 0),
            "bul": [[max(1, int(rng.gauss(22 - i * 1.3, 4))),
                     max(0, int((22 - i * 1.3) * rng.uniform(0.12, 0.34)))]
                    for i in range(15)],
            "spr": [max(0, int(rng.gauss(18 - i * 1.1, 3))) for i in range(15)],
        }
        for w, cls in WEAPONS
    }


def _synth_util(rng: random.Random, kills: int) -> dict:
    return {
        "rounds": N_ROUNDS, "flash": int(rng.gauss(10, 2)),
        "smoke": int(rng.gauss(5, 1.5)), "he": int(rng.gauss(3, 1)),
        "molotov": int(rng.gauss(3, 1)), "decoy": int(rng.gauss(1, 0.7)),
        "thrown": 0, "enemies_flashed": int(rng.gauss(6.5, 2)),
        "enemy_blind_s": round(rng.gauss(13, 3), 1),
        "team_flashed": int(rng.gauss(2, 1)), "team_blind_s": round(rng.gauss(3, 1), 1),
        "flash_assists": int(rng.gauss(1.6, 0.8)),
        "he_dmg": round(rng.gauss(30, 12), 1),
        "fire_dmg": round(rng.gauss(45, 15), 1), "util_dmg": 0.0,
        "team_util_dmg": round(rng.gauss(8, 4), 1),
        "deaths_held": int(rng.gauss(12, 2)), "unused": int(rng.gauss(9, 2)),
        "unused_value": int(rng.gauss(450, 150)), "kills": kills,
        "assists": int(rng.gauss(4.5, 1.2)),
    }


def _synth_match(rng: random.Random, when: datetime, idx: int) -> dict:
    """One plausible v4 summary: the numbers move around the benchmark bands so
    the scores, the trends and the insights all have something to say."""
    kills = int(rng.gauss(15.5, 2.5))
    deaths = int(rng.gauss(14.5, 2.5))
    duels = [_synth_duel(rng, r) for r in range(1, N_ROUNDS + 1) if rng.random() >= 0.45]
    return {
        **_synth_headline(rng, when, idx, kills, deaths),
        **_synth_aim(rng),
        **_synth_round_facts(rng),
        "sides": _synth_sides(kills, deaths),
        "weapons": _synth_weapons(rng),
        "duels": duels,
        "util": _synth_util(rng, kills),
    }


def _fill_derived(stats: dict, rng: random.Random) -> dict:
    """The cross-field sums the real compute() keeps consistent."""
    u = stats["util"]
    u["thrown"] = u["flash"] + u["smoke"] + u["he"] + u["molotov"] + u["decoy"]
    u["util_dmg"] = u["he_dmg"] + u["fire_dmg"]
    u["unused_values"] = [
        rng.choice((0, 0, 200, 300, 300, 400, 500, 700))
        for _ in range(u["deaths_held"])
    ]
    return stats


def generate(n: int, seed: int) -> None:
    rng = random.Random(seed)
    demos = Path(store.demos_dir())
    start = datetime.now(UTC) - timedelta(days=40)
    for i in range(n):
        when = start + timedelta(days=i * 40 / n, hours=rng.randint(15, 23),
                                minutes=rng.randint(0, 59))
        stats = _fill_derived(_synth_match(rng, when, i), rng)
        name = f"synth_{i:02d}_{stats['map'][3:]}.dem"
        path = demos / name
        path.write_bytes(f"synthetic dev demo {name} seed={seed}".encode())
        entry = store.add_demo(str(path))
        if entry is None:
            raise SystemExit(f"could not add {path}")
        from core.loader import PARSE_VERSION

        store.write_matchstats(store.demo_path(entry), PARSE_VERSION, stats)
        print(f"  {name} -> {entry['id']}")
    print(f"{n} synthetic matches in {store.data_dir()} (player {SID})")


def clean() -> None:
    """Remove every synth_* entry this tool created (library, demo, cache)."""
    gone = 0
    for e in list(store.list_demos()):
        if e.get("name", "").startswith("synth_"):
            store.delete_demo(e["id"])
            gone += 1
    print(f"removed {gone} synthetic matches")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--matches", type=int, default=40)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--clean", action="store_true",
                    help="remove everything this tool created")
    args = ap.parse_args()
    if args.clean:
        clean()
        return
    generate(args.matches, args.seed)


if __name__ == "__main__":
    main()
