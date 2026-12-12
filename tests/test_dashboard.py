"""The Dashboard: the v2 match-summary schema, the pure aggregates (empty / one match /
small samples / side filters), the recompute queue and the page smoke test."""


import numpy as np
import pytest

import core
import core.aggregate as agg
import store
from fakes import S1, make_match, register_demo

# ------------------------------------------------------- the v2 cache schema


def _stats_of_entry(entry, me=S1):
    """Compute + cache the v2 summary of a library entry, like the queue does."""
    e = store.get_demo(entry["id"]) or entry
    path = core.decompressed_demo(store.demo_path(e), tag=e["id"][:8])
    demo, _ = core.load_demo_cached(path)
    core.matchstats.ensure(demo, e, me)
    return core.matchstats.read_cached(store.demo_path(e))


def test_matchstats_v2(demo):
    did = register_demo(make_match(), "ms_v2.dem")
    entry = store.get_demo(did)
    stats = _stats_of_entry(entry)
    assert stats["version"] == core.matchstats.STATS_VERSION
    assert stats["me_sid"] == S1 and stats["me_name"] == "Alpha"
    assert stats["shots"] == 3 and stats["hits"] == 1
    assert stats["hs_kills"] == 1 and stats["open_attempts"] == 1
    # the per-side blocks
    assert stats["sides"]["T"]["kills"] == 1 and stats["sides"]["T"]["hs_kills"] == 1
    assert stats["sides"]["T"]["open_attempts"] == 1
    assert stats["sides"]["CT"]["kills"] == 0
    # the per-weapon block
    w = stats["weapons"]["ak47"]
    assert (w["shots"], w["hits"], w["kills"], w["deaths"], w["hs_kills"]) == (3, 1, 1, 0, 1)
    d = stats["duels"]
    assert len(d) == 1 and d[0]["res"] == "kill" and d[0]["op"] is True
    assert d[0]["w"] == "ak47" and d[0]["s"] == "T" and d[0]["hs"] is True
    assert stats["mk"] == [1, 1, 0, 0, 0, 0] and stats["kast_rounds"] == 2
    assert stats["died_rounds"] == 0 and stats["assists"] == 0
    assert (stats["speed_shots"], stats["still_shots"]) == (3, 2)
    assert stats["sides"]["T"]["mk"][1] == 1 and "clutches" in stats["sides"]["CT"]


def test_matchstats_version_invalidates():
    """An old-schema cache reads as missing, so the summary is recomputed."""
    did = register_demo(make_match(), "ms_v1.dem")
    entry = store.get_demo(did)
    path = store.demo_path(entry)
    store.write_matchstats(path, core.loader.PARSE_VERSION, {"version": 1, "me_sid": S1})
    assert core.matchstats.read_cached(path) is None, "v1 cache must not be used"
    stats = _stats_of_entry(entry)
    assert core.matchstats.read_cached(path)["version"] == stats["version"]


# --------------------------------------------------------- pure aggregates
_CLUTCH = {"1": [2, 1], "2": [1, 0], "3": [0, 0], "4": [0, 0], "5": [1, 0]}


def _v3_side(rounds, won, mk):
    return {"kast_rounds": rounds - 3, "died_rounds": 6, "rounds_won": won,
            "assists": 2, "flash_assists": 0, "speed_shots": 80, "still_shots": 60,
            "mk": mk, "clutches": _CLUTCH}


def _mk_stats(i, map_, result, kills, deaths, hs, open_wins=1, open_attempts=2,
              sides=None, weapons=None, duels=None):
    return {
        "version": 3, "map": map_, "rounds": 24, "score": [13, 11],
        "kast_rounds": 18, "died_rounds": 12, "rounds_won": 13, "assists": 4,
        "flash_assists": 1, "speed_shots": 160, "still_shots": 120,
        "kast_k": 10, "kast_a": 5, "kast_s": 12, "kast_t": 3,
        "mk": [6, 10, 5, 2, 1, 0], "clutches": _CLUTCH,
        "result": result, "kills": kills, "deaths": deaths,
        "kd": kills / max(1, deaths), "adr": 70.0 + i, "hs_pct": hs,
        "accuracy": 30.0, "open_win_pct": 50.0, "me_sid": S1, "me_name": "Alpha",
        "played_at": f"2026-11-{i + 1:02d}T12:00:00+00:00",
        "shots": 190, "hits": 55, "hs_kills": int(kills * hs / 100),
        "open_attempts": open_attempts, "open_wins": open_wins,
        "first_shots": 20, "first_hits": 8, "first_shot": 55.0,
        "aim_err": 3.0, "duration": 0.4, "trade_kills": 2, "traded_deaths": 3,
        "sides": sides or {
            "CT": {"rounds": 12, "kills": kills // 2, "deaths": deaths,
                   "shots": 100, "hits": 30, "first_shots": 10, "first_hits": 4,
                   "adr": 75.0, "hs_kills": 1, "open_attempts": 1, "open_wins": 1,
                   **_v3_side(12, 8, [3, 5, 3, 1, 0, 0])},
            "T": {"rounds": 12, "kills": kills - kills // 2, "deaths": deaths,
                  "shots": 90, "hits": 25, "first_shots": 10, "first_hits": 4,
                  "adr": 65.0, "hs_kills": 1, "open_attempts": 1, "open_wins": 0,
                  **_v3_side(12, 5, [3, 5, 2, 1, 1, 0])},
        },
        "weapons": weapons or {
            "ak47": {"shots": 150, "hits": 45, "first_shots": 12, "first_hits": 5,
                     "kills": kills, "deaths": deaths, "hs_kills": 1},
            "deagle": {"shots": 20, "hits": 4, "first_shots": 5, "first_hits": 1,
                       "kills": 1, "deaths": 2, "hs_kills": 1},
        },
        "duels": duels if duels is not None else [
            {"r": j, "res": "kill" if j % 2 == 0 else "death", "w": "ak47",
             "c": "rifle", "s": "CT" if j % 3 else "T", "d": 300.0 + j * 200,
             "dur": 0.3 + j * 0.05, "err": 2.0 + j * 0.2, "errhw": 1.5,
             "spd": 60.0, "sh": 3, "first": "me" if j % 3 else "opp",
             "hs": j % 4 == 0, "op": j == 0}
            for j in range(6)
        ],
    }


def _lib(n, maps=None):
    """n synthetic matches as (entries, stats_by_id)."""
    maps = maps or ["de_mirage", "de_dust2", "de_mirage", "de_nuke"]
    entries, stats = [], {}
    for i in range(n):
        eid = f"d{i:03d}"
        result = "win" if i % 3 else "loss"
        kills, deaths = 18 + i, 16 - i
        entries.append(
            {"id": eid, "name": f"m{i}", "map": maps[i % len(maps)], "status": "ok",
             "added": "2026-11-01T00:00:00+00:00", "match": {}}
        )
        stats[eid] = _mk_stats(i, maps[i % len(maps)], result, kills, deaths, 48.0)
    return entries, stats


def _frames_of(n, me=S1, maps=None):
    entries, stats = _lib(n, maps)
    return entries, agg.build_frames(entries, me, lambda e: stats.get(e["id"]))


def test_build_frames_empty():
    frames = agg.build_frames([], S1, lambda e: None)
    assert not len(frames.matches) and not len(frames.duels)
    v = agg.apply_view(frames)
    s = agg.summarize(v)
    assert s["n"] == 0 and np.isnan(s["cur"]["kd"])
    assert agg.insights(v, s) == [] and agg.by_map(v).empty
    assert agg.best_worst(v) == {"map": (None, None), "side": (None, None),
                                 "weapon": (None, None)}
    assert agg.distribution(v, "err")["n"] == 0
    assert agg.trend(v, "kd").empty


def test_build_frames_missing_and_pending():
    entries = [
        {"id": "ok1", "name": "a", "status": "ok", "map": "de_mirage", "match": {}},
        {"id": "gone", "name": "b", "status": "missing", "path": "x.dem", "match": {}},
    ]
    frames = agg.build_frames(entries, S1, lambda e: None)
    assert frames.pending == ["ok1"] and frames.missing == ["gone"]


def test_one_match():
    entries, frames = _frames_of(1)
    v = agg.apply_view(frames)
    s = agg.summarize(v)
    assert s["n"] == 1 and s["n_prev"] == 0
    assert s["cur"]["kd"] == pytest.approx(18 / 16)
    assert s["cur"]["win_rate"] == 0.0  # match 0 is a loss
    assert np.isnan(s["prev"]["kd"])
    ins = agg.insights(v, s)
    assert ins and all(i["low"] for i in ins if i["kind"] != "weapon")


def test_side_filter():
    entries, frames = _frames_of(4)
    v_all = agg.apply_view(frames)
    s_all = agg.summarize(v_all)
    v_ct = agg.apply_view(frames, side="CT")
    s_ct = agg.summarize(v_ct)
    tot_kills_ct = sum(int(x) for x in v_ct.matches["kills"])
    assert tot_kills_ct == sum(
        e_k // 2 for e_k in (18, 19, 20, 21)
    )
    assert s_ct["cur"]["kd"] < s_all["cur"]["kd"]  # CT halves are weaker here
    assert set(v_ct.duels["s"]) == {"CT"}
    assert set(v_all.duels["s"]) <= {"CT", "T"}
    sides = agg.by_side(v_all)
    assert set(sides["side"]) == {"CT", "T"}
    assert int(sides.loc[sides["side"] == "CT", "kills"].iloc[0]) == tot_kills_ct


def test_window_delta():
    entries, frames = _frames_of(10)
    v = agg.apply_view(frames, last_n=5)
    s = agg.summarize(v)
    assert s["n"] == 5 and s["n_prev"] == 5
    prev_kills = sum(18 + i for i in range(5))
    cur_kills = sum(23 + i for i in range(5))
    prev_deaths = sum(16 - i for i in range(5))
    cur_deaths = sum(11 - i for i in range(5))
    assert s["cur"]["kd"] == pytest.approx(cur_kills / cur_deaths)
    assert s["prev"]["kd"] == pytest.approx(prev_kills / prev_deaths)
    s_all = agg.summarize(agg.apply_view(frames))
    assert s_all["n_prev"] == 0


def test_trend_and_distribution():
    entries, frames = _frames_of(12)
    v = agg.apply_view(frames)
    tr = agg.trend(v, "kd", 5)
    assert len(tr) == 12 and tr["value"].iloc[0] == pytest.approx(18 / 16)
    assert tr["value"].iloc[0] <= tr["roll"].iloc[-1] <= tr["value"].iloc[-1]
    # the corridor covers the values
    assert (tr["lo"] <= tr["value"]).all() and (tr["hi"] >= tr["value"]).all()
    d = agg.distribution(v, "err")
    assert d["n"] == 12 * 6
    assert d["p25"] <= d["median"] <= d["p75"]
    assert d["median"] == pytest.approx(float(np.median([2.0 + j * 0.2 for j in range(6)] * 12)))


def test_breakdowns():
    entries, frames = _frames_of(4)
    v = agg.apply_view(frames)
    maps = agg.by_map(v)
    assert set(maps["map"]) == {"de_mirage", "de_dust2", "de_nuke"}
    mir = maps[maps["map"] == "de_mirage"].iloc[0]
    assert mir["n"] == 2 and len(mir["kd_series"]) == 2
    weapons = agg.by_weapon(v)
    assert "ak47" in set(weapons["weapon"]) and "deagle" in set(weapons["weapon"])
    ak = weapons[weapons["weapon"] == "ak47"].iloc[0]
    assert int(ak["duels"]) == sum(18 + i for i in range(4)) + sum(16 - i for i in range(4))
    bands = agg.by_band(v)
    assert set(bands["band"]) <= {"close", "mid", "long"}
    types = agg.by_duel_type(v)
    assert set(types["type"]) == {"opening", "other", "trades"}
    assert int(types.loc[types["type"] == "opening", "duels"].iloc[0]) == 4
    assert int(types.loc[types["type"] == "trades", "duels"].iloc[0]) == 8


def test_insights_rules():
    """Below the thresholds: grey notes, not verdicts; the sizes are in the kw."""
    entries, frames = _frames_of(12)
    v = agg.apply_view(frames, last_n=6)
    s = agg.summarize(v)
    ins = agg.insights(v, s)
    assert ins, "a 6-vs-6 window on 12 matches has trends"
    trend = next(i for i in ins if i["kind"] == "trend")
    assert trend["kw"]["n"] == 6 and trend["kw"]["n_prev"] == 6
    assert trend["good"] in (True, False) and trend["hint"].startswith("dhint_")
    small = agg.insights(agg.apply_view(frames, last_n=2), agg.summarize(
        agg.apply_view(frames, last_n=2)))
    assert all(i["low"] for i in small if i["kind"] == "trend")
    entries, frames = _frames_of(4)
    v4 = agg.apply_view(frames)
    ins4 = agg.insights(v4, agg.summarize(v4))
    verdicts = [i for i in ins4 if not i["low"]]
    greys = [i for i in ins4 if i["low"]]
    assert all(i["kw"]["n"] >= (agg.MIN_N_MATCHES if i["kind"] == "map" else agg.MIN_N_DUELS)
               for i in verdicts)
    assert greys, "n=2 maps and n=24 weapon duels stay grey / low"


def test_best_worst():
    entries, frames = _frames_of(8)
    v = agg.apply_view(frames)
    bw = agg.best_worst(v)
    assert bw["weapon"][0]["label"] == "ak47" and bw["weapon"][1]["label"] == "deagle"
    assert bw["weapon"][1]["n"] == 8 * 3
    # one candidate only: no "worst"
    entries, frames = _frames_of(1)
    bw = agg.best_worst(agg.apply_view(frames))
    assert bw["map"][1] is None


def _rating10(kills, died, rounds, mk):
    """HLTV Rating 1.0 written out, the reference for the aggregate."""
    rmk = (mk[1] + 4 * mk[2] + 9 * mk[3] + 16 * mk[4] + 25 * mk[5]) / rounds
    return (kills / rounds / 0.679 + 0.7 * (rounds - died) / rounds / 0.317
            + rmk / 1.277) / 2.7


def test_round_level_metrics():
    """v3: Rating 1.0, KAST, KPR, clutches, multi-kills over summed counts."""
    entries, frames = _frames_of(3)
    v = agg.apply_view(frames)
    s = agg.summarize(v)
    kills = sum(18 + i for i in range(3))
    mk = [x * 3 for x in (6, 10, 5, 2, 1, 0)]
    assert s["cur"]["rating"] == pytest.approx(_rating10(kills, 36, 72, mk))
    assert s["cur"]["kast"] == pytest.approx(100 * 54 / 72)
    assert s["cur"]["kpr"] == pytest.approx(kills / 72)
    assert s["cur"]["mk_pct"] == pytest.approx(100 * (15 + 6 + 3) / 72)
    assert s["cur"]["clutch_pct"] == pytest.approx(100 * 3 / 12)
    assert s["cur"]["cs_pct"] == pytest.approx(75.0)
    assert s["cur"]["round_win"] == pytest.approx(100 * 39 / 72)
    cl = agg.clutches(v)
    assert list(cl["att"]) == [6, 3, 0, 0, 3] and list(cl["won"]) == [3, 0, 0, 0, 0]
    mkb = agg.multikills(v)
    assert mkb["rounds"] == 72 and mkb["k"] == {1: 30, 2: 15, 3: 6, 4: 3, 5: 0}
    tr = agg.trend(v, "rating", 1)
    assert tr["value"].iloc[0] == pytest.approx(_rating10(18, 12, 24, [6, 10, 5, 2, 1, 0]))
    sides = agg.by_side(v).set_index("side")
    assert sides.loc["CT", "round_win"] == pytest.approx(100 * 8 / 12)
    assert sides.loc["T", "clutch_att"] == 12
    assert sides.loc["CT", "rating"] == pytest.approx(
        _rating10(sum((18 + i) // 2 for i in range(3)), 18, 36, [9, 15, 9, 3, 0, 0])
    )
    s_ct = agg.summarize(agg.apply_view(frames, side="CT"))
    assert s_ct["cur"]["kast"] == pytest.approx(100 * 27 / 36)
    # the maps' halves
    maps = agg.by_map(v).set_index("map")
    assert maps.loc["de_mirage", "ct_round_win"] == pytest.approx(100 * 8 / 12)


def test_form_and_records():
    entries, frames = _frames_of(7)
    v = agg.apply_view(frames)
    f = agg.form(v, n=5)
    assert [x["result"] for x in f["last"]] == ["win", "loss", "win", "win", "loss"]
    assert (f["w"], f["l"], f["t"]) == (4, 3, 0)
    assert f["streak"] == ("loss", 1) and f["best_streak"] == 2
    rec = {r["id"]: r for r in agg.records(v)}
    assert rec["kills"]["value"] == 24 and rec["kills"]["demo_id"] == "d006"
    assert rec["adr"]["value"] == 76.0
    assert rec["win_streak"]["value"] == 2
    assert agg.records(agg.apply_view(frames, maps=("de_none",))) == []


def test_round_facts_rules():
    """core.roundstats on a hand-made 5-round match: KAST (kill / assist / survive /
 trade), the 0-5 kill rounds, a won 1v1 clutch and the rounds won."""
    import pandas as pd

    from core.roundstats import players_facts, round_facts

    me, b, c, x, y = "A", "B", "C", "X", "Y"
    rows = []  # (round, tick, killer, victim, assister)

    def kill(r, t, k, v_, a=None):
        rows.append((r, r * 10_000 + t, k, v_, a))

    kill(1, 100, me, x)
    kill(1, 200, y, b)
    kill(1, 300, y, c)
    kill(1, 400, me, y)
    kill(2, 100, x, me)
    kill(2, 164, b, x)
    kill(3, 100, b, x, a=me)     # r3: an assist, then died untraded
    kill(3, 150, y, me)
    kill(4, 50, x, me)           # r4: nothing - not KAST
    kill(5, 100, me, x)          # r5: a 2K, survived
    kill(5, 200, me, y)
    deaths = pd.DataFrame(
        {
            "total_rounds_played": [r - 1 for r, *_ in rows],
            "tick": [t for _r, t, *_ in rows],
            "attacker_steamid": [k for _r, _t, k, *_ in rows],
            "user_steamid": [v_ for _r, _t, _k, v_, _a in rows],
            "assister_steamid": [a or "<NA>" for *_, a in rows],
            "assistedflash": [False] * len(rows),
        }
    )
    teams = {me: "CT", b: "CT", c: "CT", x: "T", y: "T"}

    class _Demo:
        tickrate = 64
        round_windows = {r: (0, 0) for r in range(1, 6)}
        sides = {r: dict(teams) for r in range(1, 6)}

        def __init__(self):
            self.deaths = deaths
            self.teams = teams

        def side_at(self, r, sid):
            return self.sides.get(int(r), {}).get(sid) or teams.get(sid, "?")

    winners = {1: "CT", 2: "T", 3: "CT", 4: "T", 5: "CT"}
    f = round_facts(_Demo(), me, winners)
    assert f["rounds"] == 5 and f["kast_rounds"] == 4 and f["died_rounds"] == 3
    assert f["mk"] == [3, 0, 2, 0, 0, 0]
    assert f["clutches"]["1"] == [1, 1] and f["clutches"]["2"] == [0, 0]
    assert f["assists"] == 1 and f["rounds_won"] == 3
    assert f["sides"]["CT"]["kast_rounds"] == 4 and f["sides"]["T"]["rounds"] == 0
    g = round_facts(_Demo(), me, winners, keep=lambda r, _s: r >= 3)
    assert g["rounds"] == 3 and g["kast_rounds"] == 2 and g["mk"] == [2, 0, 1, 0, 0, 0]
    both = players_facts(_Demo(), [me, b], winners)
    assert both[me]["kast_rounds"] == 4 and both[b]["mk"] == [3, 2, 0, 0, 0, 0]


def test_overview_scoreboard_columns(demo, shots, duels):
    """player_summary carries the scoreboard's round columns for every player (the
 Overview table): Rating 1.0, KAST, ADR, assists, 2K+ rounds, clutches - and they
 follow the Side filter like the K/D."""
    from core.roundstats import rating1

    sm = core.player_summary(demo, duels, shots, 40).set_index("sid")
    for col in ("rating", "kast", "adr", "assists", "mk_multi", "clutch_won", "clutch_att"):
        assert col in sm.columns, col
    me = sm.loc[S1]
    assert me["rounds"] == 2 and me["kast"] == 100.0 and me["assists"] == 0
    assert me["rating"] == round(rating1(1, 0, 2, [1, 0, 0, 0, 0]), 2)
    assert me["adr"] >= 0
    ct = core.player_summary(demo, duels, shots, 40, f=core.Filters(side="CT"))
    ct_me = ct.set_index("sid").loc[S1]
    assert ct_me["rounds"] == 0 and np.isnan(ct_me["rating"]) and np.isnan(ct_me["kast"])
    t_me = core.player_summary(demo, duels, shots, 40, f=core.Filters(side="T"))
    assert t_me.set_index("sid").loc[S1, "rounds"] == 2
    lean = core.player_summary(demo, duels, shots, 40, facts=False)
    assert "rating" not in lean.columns
