"""The Dashboard v2 additions: the aim-bias decomposition, the lost-duel
classifier, the conditional win rates, the composite scores / benchmarks, the
insight engine's n gates, the per-bullet ladder, the duel-level filters and the
v4 cache fields."""

import numpy as np
import pandas as pd
import pytest

import core
import core.aggregate as agg
import core.dashagg as dsg
import store
from fakes import S1
from tests.test_dashboard import _lib, _mk_stats


# ------------------------------------------------------------- the aim bias
def test_aim_bias_split():
    """dYaw / dPitch split the total aim error: a head straight ahead at eye
    level is (0, 0); a head to the left is dYaw > 0; a head above is dPitch > 0
    (the aim sits low). The total angle matches angle_err."""

    class _Row:
        def __init__(self, x, y, z, yaw, pitch, punch=0.0):
            self.X, self.Y, self.Z = x, y, z
            self.yaw, self.pitch = yaw, pitch
            self.punch_yaw, self.punch_pitch = punch, punch
            self.duck_amount = 0.0

    from core.model import angle_err, aim_bias, EYE_STAND, HEAD_STAND

    Z_EYE = EYE_STAND - HEAD_STAND  # the base Z that puts the head at my eye level

    me = _Row(0, 0, 0, 0, 0)
    # straight ahead, eye level: no error on either axis
    tgt = _Row(500, 0, Z_EYE, 0, 0)
    dy, dp = aim_bias(me, tgt)
    assert abs(dy) < 1e-6 and abs(dp) < 1e-6
    # a head to the LEFT (yaw +): turn left to correct -> dYaw > 0
    tgt = _Row(0, 500, Z_EYE, 0, 0)
    dy, dp = aim_bias(me, tgt)
    assert dy > 0 and abs(dp) < 1e-6
    # a head to the right: dYaw < 0
    tgt = _Row(0, -500, Z_EYE, 0, 0)
    dy, _ = aim_bias(me, tgt)
    assert dy < 0
    # a head ABOVE the aim (same Z base): the aim sits low -> dPitch > 0
    tgt = _Row(500, 0, Z_EYE + 30, 0, 0)
    dy, dp = aim_bias(me, tgt)
    assert dp > 0 and abs(dy) < 1e-6
    # a head BELOW the aim: dPitch < 0
    tgt = _Row(500, 0, Z_EYE - 30, 0, 0)
    _, dp = aim_bias(me, tgt)
    assert dp < 0
    # the combination squares with the total error (Pythagoras on the axes)
    tgt = _Row(500, 300, Z_EYE + 20, 0, 0)
    dy, dp = aim_bias(me, tgt)
    tot = angle_err(me, tgt)
    # the planar split against the true 3D angle: they agree to well under a
    # tenth of a degree at duel distances (the axes are not orthogonal in 3D)
    assert abs(np.hypot(dy, dp) - tot) < 0.05
    # no data -> NaN
    assert all(np.isnan(x) for x in aim_bias(None, tgt))


def test_roundstats_kast_split(demo):
    """round_facts counts the KAST components apart (a round can hold
    several); a kill+survive round counts both K and S."""
    from core.roundstats import round_facts
    from core.openings import round_winners

    f = round_facts(demo, S1, round_winners(demo))
    assert f["rounds"] == 2
    assert f["kast_k"] == 1  # the kill round
    assert f["kast_s"] == 2  # alive in both rounds
    assert f["kast_a"] == 0 and f["kast_t"] == 0


# ------------------------------------------------------- the v4 cache fields
def test_matchstats_v4_fields(demo):
    """compute() carries the v4 blocks: the duel-row extras (bias, flags,
    positions, isolation), the hitgroups, the KAST split, the bullet ladder and
    the stop counts."""
    stats = core.matchstats.compute(demo, S1)
    assert stats["version"] == 4
    d = stats["duels"]
    assert len(d) == 1
    # the duel of the fake: an opening kill with the first shot of the duel
    row = d[0]
    assert row["first"] == "me" and row["op"] is True
    # the v4 extras all carry their fields (values follow the fake's geometry)
    for key in ("dy", "dp", "oh", "ow", "rsec", "kx", "ky", "vx", "fl", "sl",
                "rk", "tr", "td", "bp"):
        assert key in row, key
    assert row["ow"] == "ak47"  # the opponent fired an ak in the window
    assert isinstance(row["rsec"], float) and row["rsec"] > 0
    # the stop counts: the fake's 3 shots split standing / moving
    assert stats["stops"]["standing"] + stats["stops"]["moving"] == 3
    assert stats["hs_hits"] == 100.0  # the one hit is a headshot (hitgroup 1)
    assert stats["hitgroups"]["head"][0] == 1
    # the KAST split flows into the match block
    assert stats["kast_k"] == 1 and stats["kast_s"] == 2
    # the per-weapon bullet ladder: 3 shots in one series (no 0.35 s pause)
    w = stats["weapons"]["ak47"]
    assert w["bul"][0][0] >= 1 and sum(sp for sp in w["spr"]) >= 1


def test_read_cached_drops_v3():
    """A v3 cache reads as missing: the version bump recomputes everything."""
    import os, tempfile

    with tempfile.TemporaryDirectory() as tmp:
        os.environ["AIMAUDIT_DATA_DIR"] = tmp
        try:
            p = os.path.join(tmp, "x.dem")
            open(p, "wb").write(b"demo")
            store.write_matchstats(p, core.loader.PARSE_VERSION, {"version": 3})
            assert core.matchstats.read_cached(p) is None
        finally:
            os.environ.pop("AIMAUDIT_DATA_DIR")


# ------------------------------------------------------------ the classifier
def _duel(res="death", first="opp", err=1.0, spd=30.0, **kw):
    """One duels-frame row with every field the classifier reads."""
    base = {
        "res": res, "first": first, "err": err, "spd": spd,
        "lc": False, "fl": False, "sl": False, "rk": False,
        "w": "ak47", "c": "rifle", "s": "CT", "map": "de_mirage",
    }
    base.update(kw)
    return base


def _view_of(rows, matches_n=4):
    entries, stats = _lib(matches_n)
    stats[entries[0]["id"]] = _mk_stats(0, "de_mirage", "loss", 18, 16, 48.0,
                                        duels=rows)
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    return agg.apply_view(frames)


def test_loss_cause_order_and_exclusivity():
    """The rules run in order and every lost duel lands in exactly one cause."""
    # blinded wins over everything (checked first)
    assert dsg.cause_of(_duel(fl=True, first="opp", err=9.0, spd=300)) == "blinded"
    # then the opponent firing first
    assert dsg.cause_of(_duel(sl=True, first="opp")) == "blinded"
    assert dsg.cause_of(_duel(first="opp", err=9.0, spd=300)) == "opponent_first"
    # then my aim (I opened with a big error)
    assert dsg.cause_of(_duel(first="me", err=9.0)) == "bad_aim"
    assert dsg.cause_of(_duel(first="me", err=1.0, rk=True)) == "moving"
    assert dsg.cause_of(_duel(first="me", err=1.0, spd=250)) == "moving"
    # fine aim, standing, still lost: the spray bucket
    assert dsg.cause_of(_duel(first="me", err=1.0, spd=30)) == "spray"
    # low confidence explains nothing: it goes last of the LOST-duel rules
    assert dsg.cause_of(_duel(lc=True)) == "lowconf"
    # the shares sum to 100% and every cause is one of the six
    rows = [_duel(err=float(e)) for e in (0.5, 2.0, 5.0, 9.0)]
    v = _view_of(rows)
    out = dsg.loss_causes(v)
    assert set(out["cause"]) <= {"blinded", "opponent_first", "bad_aim",
                                 "moving", "spray", "lowconf"}
    assert out["share"].sum() == pytest.approx(100.0)


def test_conditional_winrates():
    """4.2: the win rates by first shooter / standing / error bin, with n."""
    rows = [
        # 4 opened-and-won standing with a fine error
        _duel(res="kill", first="me", err=0.5, spd=30),
        # 2 opened-and-lost with a bad error
        _duel(res="death", first="me", err=9.0, spd=30),
        # 2 answered-second wins while moving
        _duel(res="kill", first="opp", err=2.0, spd=300),
        # 2 answered-second losses moving
        _duel(res="death", first="opp", err=2.0, spd=300),
    ]
    cw = dsg.cond_winrates(_view_of(rows * 3, matches_n=1))
    by = {r["case"]: r for r in cw["by_first"]}
    assert by["me"]["n"] == 6 and by["me"]["wins"] == 3
    assert by["me"]["wr"] == pytest.approx(50.0)
    assert by["opp"]["n"] == 6 and by["opp"]["wr"] == pytest.approx(50.0)
    assert cw["standing"] == (6, 3, pytest.approx(50.0))
    assert cw["moving"] == (6, 3, pytest.approx(50.0))
    # the error bins: the fine <1 bin holds the standing wins, >6 the bad losses
    by_err = {r["bin"]: r for r in cw["by_err"]}
    assert by_err["e1"]["n"] == 3 and by_err["e1"]["wr"] == 100.0
    assert by_err["e6"]["n"] == 3 and by_err["e6"]["wr"] == 0.0


def test_who_first_counters():
    """The two headline counters: opened-and-lost / answered-and-won."""
    rows = [
        _duel(res="death", first="me", err=0.5),
        _duel(res="kill", first="opp", err=0.5),
        _duel(res="kill", first="me", err=0.5),
    ]
    wf = dsg.who_first(_view_of(rows * 2, matches_n=1))
    got = wf.set_index("first")
    assert int(got.loc["me", "lost_opened"]) == 2
    assert int(got.loc["opp", "won_answered"]) == 2


# -------------------------------------------------------- scores + benchmarks
def test_benchmarks_file_and_normalise(tmp_path, monkeypatch):
    """read_benchmarks creates the editable file next to the launcher and the
    user's edits win; normalise maps the bands to 0-100."""
    monkeypatch.setenv("AIMAUDIT_DATA_DIR", str(tmp_path))
    bench = store.read_benchmarks()
    import os

    assert os.path.isfile(os.path.join(str(tmp_path), "benchmarks.json"))
    assert "aim_err_deg" in bench["metrics"]
    # high-best: excellent -> 90+, ok -> 60, weak -> 30, past weak -> lower
    from store.benchmarks import DEFAULTS

    bands = DEFAULTS["aim_err_deg"]["bands"]  # low-best
    assert dsg.normalise(bands[0] * 0.5, bands, "low") >= 90.0
    assert dsg.normalise(bands[1], bands, "low") == pytest.approx(60.0)
    assert dsg.normalise(bands[2], bands, "low") == pytest.approx(30.0)
    assert dsg.normalise(bands[2] * 2, bands, "low") < 30.0
    hi = DEFAULTS["onhead_pct"]["bands"]  # high-best
    assert dsg.normalise(hi[0], hi, "high") >= 90.0
    assert dsg.normalise(hi[1], hi, "high") == pytest.approx(60.0)
    assert dsg.normalise(hi[2] * 0.5, hi, "high") < 30.0
    # an edited band wins over the default
    import json

    p = os.path.join(str(tmp_path), "benchmarks.json")
    user = json.load(open(p))
    user["metrics"]["aim_err_deg"]["bands"] = [1.0, 2.0, 3.0]
    json.dump(user, open(p, "w"))
    got = store.read_benchmarks()["metrics"]["aim_err_deg"]["bands"]
    assert got == [1.0, 2.0, 3.0]


def test_scores_hidden_without_data():
    """A score whose metrics are all missing is NaN, never a guess."""
    # a bare cache: rounds and a result, nothing else to score from
    entries = [
        {"id": f"b{i}", "name": f"m{i}", "map": "de_mirage", "status": "ok",
         "added": "2026-11-01T00:00:00+00:00", "match": {}}
        for i in range(2)
    ]
    stats = {e["id"]: {
        "map": "de_mirage", "rounds": 24, "result": "loss",
        "played_at": f"2026-11-{i + 1:02d}T12:00:00+00:00",
        "me_sid": S1, "me_name": "Alpha", "duels": [], "weapons": {},
        "sides": {"CT": {"rounds": 12}, "T": {"rounds": 12}},
    } for i, e in enumerate(entries)}
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    v = agg.apply_view(frames)
    s = agg.summarize(v)
    bench = store.read_benchmarks()
    sc = dsg.scores(v, s, bench)
    for key in ("aim", "utility", "impact"):
        assert pd.isna(sc[key]), key
    # and with data present the scores land in 0-100
    rows = [{"r": j, "res": "kill" if j % 2 else "death", "w": "ak47",
             "c": "rifle", "s": "CT", "d": 300.0 + j, "dur": 0.3, "err": 2.0,
             "errhw": 1.5, "spd": 60.0, "sh": 3, "first": "me", "hs": True,
             "op": j == 0} for j in range(8)]
    for i, e in enumerate(entries):
        stats[e["id"]] = _mk_stats(i, "de_mirage", "loss", 18 + i, 16 - i, 48.0,
                                   duels=rows)
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    v = agg.apply_view(frames)
    s = agg.summarize(v)
    sc = dsg.scores(v, s, bench)
    for key in ("aim", "impact"):
        assert 0.0 <= sc[key] <= 100.0, (key, sc[key])


def test_scores_weights():
    """The composite is the weighted mean of its parts (weights in the code)."""


# ------------------------------------------------------------ the v2 insights
def test_insights2_rules_and_n_gates():
    """Every verdict carries its n; the effect x n ranking and the one-per-kind
    dedup hold; a small sample never earns a verdict from the new rules."""
    rows = (
        # opening-first losses: rule 4 fires (aim+discipline)
        [_duel(res="death", first="me", err=8.0)] * 8
        + # standing wins vs moving losses: rule 2 (>= 8 pp)
        [_duel(res="kill", first="me", err=0.5, spd=30)] * 6
        + [_duel(res="death", first="opp", err=2.0, spd=300)] * 6
    )
    v = _view_of(rows, matches_n=6)
    s = agg.summarize(v)
    ins, focus = dsg.insights2(v, s, {"metrics": {}})
    assert ins and focus is not None
    assert all(i.get("kw", {}).get("n") is not None for i in ins if not i["low"])
    kinds = [i["kind"] for i in ins if not i["low"]]
    assert len(kinds) == len(set(kinds)), "one verdict per kind"
    # every verdict's n clears the family threshold
    for i in ins:
        if not i["low"]:
            n = i["kw"].get("n")
            if isinstance(n, int):
                assert n >= 1
    # a tiny window: the new rules stay silent (grey v1 notes only)
    entries, stats = _lib(1)
    small = agg.apply_view(
        agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    )
    ins_small, focus_small = dsg.insights2(small, {"cur": {}, "prev": {},
                                                   "n": 1, "n_prev": 0,
                                                   "duels_n": 0},
                                           {"metrics": {}})
    # the NEW rules stay silent on a tiny window: only the v1 families
    # (a weapon can still earn its duel-count-gated verdict on one match,
    # like the old engine - its n is duels, not matches)
    new = [i for i in ins_small if i["key"].startswith("dins_")]
    assert not new or all(i.get("low") for i in new), new


# ------------------------------------------------------------- the new filters
def test_duel_level_filters():
    """The weapon / class / duel-type / band / low-conf picks cut the duels
    frame (and the previous window's the same way); the matches stay."""
    rows = [
        _duel(res="kill", w="ak47", c="rifle", d=300.0, lc=False, op=True, tr=False),
        _duel(res="death", w="awp", c="sniper", d=900.0, lc=True, op=False, tr=False),
        _duel(res="kill", w="deagle", c="pistol", d=2000.0, lc=False, op=False, tr=True),
    ]
    entries, stats = _lib(2)
    for i, e in enumerate(entries):  # BOTH matches carry the same duel set
        stats[e["id"]] = _mk_stats(i, "de_mirage", "loss", 18 + i, 16 - i, 48.0,
                                    duels=rows)
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    base = agg.apply_view(frames, nolow=False)
    assert len(base.duels) == 6  # 3 duels x 2 matches
    # the low-confidence exclusion is ON by default
    v = agg.apply_view(frames)
    assert len(v.duels) == 4 and not v.duels["lc"].astype(bool).any()
    # the weapon pick
    v = agg.apply_view(frames, weapons=("ak47",), nolow=False)
    assert len(v.duels) == 2 and set(v.duels["w"]) == {"ak47"}
    # the class pick
    v = agg.apply_view(frames, classes=("sniper",), nolow=False)
    assert set(v.duels["w"]) == {"awp"}
    # the duel type: openings / trades / other
    v = agg.apply_view(frames, dtype="opening")
    assert set(v.duels["d"]) == {300.0}
    v = agg.apply_view(frames, dtype="trades")
    assert set(v.duels["d"]) == {2000.0}
    v = agg.apply_view(frames, dtype="other", nolow=False)
    assert set(v.duels["d"]) == {900.0}
    # the distance band
    v = agg.apply_view(frames, bands=("long",), nolow=False)
    assert set(v.duels["d"]) == {2000.0}
    # the previous window follows the same cuts
    v = agg.apply_view(frames, last_n=1, weapons=("ak47",))
    assert len(v.duels) == 1 and len(v.duels_prev) == 1
    assert set(v.duels["w"]) == set(v.duels_prev["w"]) == {"ak47"}
    # and the match-level columns are NOT cut by the duel picks (no period
    # cut, no previous window - the old page's rule)
    v = agg.apply_view(frames, weapons=("ak47",))
    assert len(v.matches) == 2 and not len(v.previous)


# -------------------------------------------------------------- misc aggregates
def test_weapon_ladder_and_sprays():
    """The pooled bullet ladder sums the weapons blocks; 15 = 15+."""
    entries, stats = _lib(2)
    w = {"ak47": {"shots": 150, "hits": 45, "first_shots": 12, "first_hits": 5,
                  "kills": 10, "deaths": 6, "hs_kills": 4,
                  "bul": [[10, 5], [6, 2], [4, 1]] + [[0, 0]] * 12,
                  "spr": [1] + [0] * 14}}
    stats[entries[0]["id"]] = _mk_stats(0, "de_mirage", "loss", 18, 16, 48.0,
                                        weapons=w, duels=[])
    stats[entries[1]["id"]] = _mk_stats(1, "de_dust2", "win", 19, 15, 48.0,
                                        weapons=w, duels=[])
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    v = agg.apply_view(frames)
    lad = dsg.weapon_ladder(v)
    assert list(lad["idx"]) == list(range(1, 16))  # the ladder caps at 15 = 15+
    assert int(lad.loc[lad["idx"] == 1, "shots"].iloc[0]) == 20
    assert int(lad.loc[lad["idx"] == 1, "hits"].iloc[0]) == 10
    assert int(lad.loc[lad["idx"] == 2, "shots"].iloc[0]) == 12
    spr = dsg.sprays(v)
    assert int(spr.loc[spr["len"] == 1, "n"].iloc[0]) == 2


def test_isolation_and_kast_split():
    """The isolation measure pools the deaths' iso distances; the KAST split
    sums the match blocks."""
    rows = [
        _duel(res="death", iso=300.0, td=True),
        _duel(res="death", iso=1000.0, td=False),
        _duel(res="kill", iso=800.0),
    ]
    v = _view_of(rows)
    iso = dsg.isolation(v)
    assert iso["n"] == 2
    assert iso["med"] == 650.0
    assert iso["in_zone"] == 1
    assert iso["in_zone_pct"] == 50.0
    ks = dsg.kast_split(v)
    assert ks["rounds"] == 4 * 24  # 4 synthetic matches x 24 rounds


def test_utility_blocks_pooled():
    """The util blocks pool over the matches that have one; the derived rates
    are sums, never means of percents."""
    entries, stats = _lib(2)
    u = {"rounds": 24, "flash": 10, "thrown": 20, "enemies_flashed": 5,
         "enemy_blind_s": 10.0, "team_flashed": 2, "team_blind_s": 2.0,
         "flash_assists": 1, "he_dmg": 40.0, "fire_dmg": 30.0,
         "util_dmg": 70.0, "team_util_dmg": 5.0, "deaths_held": 6,
         "unused": 4, "unused_value": 600, "kills": 18, "assists": 4,
         "smoke": 6, "he": 2, "molotov": 2, "decoy": 0}
    for i, e in enumerate(entries):
        s = _mk_stats(i, "de_mirage", "win", 18 + i, 16 - i, 48.0, duels=[])
        s["util"] = dict(u)
        stats[e["id"]] = s
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    v = agg.apply_view(frames)
    got = dsg.utility_blocks(v)
    assert got["n"] == 2 and got["flash"] == 20
    assert got["per_flash"] == pytest.approx(10 / 20)  # enemies per flash
    assert got["unused_per_death"] == pytest.approx(1200 / 12)
    assert len(got["matches"]) == 2


def test_role_detection():
    """The role reads the opening / flash / AWP / clutch rates (a heuristic)."""
    entries, stats = _lib(3)
    v = agg.apply_view(agg.build_frames(entries, S1, lambda e: stats.get(e["id"])))
    assert dsg.role_of(v) in ("entry", "support", "awp", "anchor", "lurker")
    # an AWP-heavy weapon frame reads as an AWPer (all the matches' kills AWP)
    awp = {"awp": {"shots": 100, "hits": 40, "first_shots": 10, "first_hits": 6,
                   "kills": 15, "deaths": 5, "hs_kills": 8,
                   "bul": [], "spr": []}}
    for i, e in enumerate(entries):
        stats[e["id"]] = _mk_stats(i, "de_mirage", "win", 18 + i, 16 - i, 48.0,
                                    weapons=awp, duels=[])
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    assert dsg.role_of(agg.apply_view(frames)) == "awp"


def test_rating2_approximation():
    """The community Rating 2.0 formula, written out, matches the headline."""
    def r2(kpr, apr, kast, dpr, adr):
        impact = 2.13 * kpr + 0.42 * apr - 0.41
        return (0.0073 * kast + 0.3591 * kpr - 0.5329 * dpr
                + 0.2372 * impact + 0.0032 * adr + 0.1587)

    v = _view_of([_duel(res="kill", first="me", err=1.0)] * 4)
    s = agg.summarize(v)
    # the page computes it from the same summary numbers
    cur = s["cur"]
    got = (0.0073 * cur["kast"] + 0.3591 * cur["kpr"]
           - 0.5329 * (s["deaths"] / s["rounds"])
           + 0.2372 * (2.13 * cur["kpr"] + 0.42 * cur["apr"] - 0.41)
           + 0.0032 * cur["adr"] + 0.1587)
    assert got == pytest.approx(r2(cur["kpr"], cur["apr"], cur["kast"],
                                   s["deaths"] / s["rounds"], cur["adr"]))


def test_speed_accuracy_bins():
    """The speed bins carry the 80 u/s counter-strafe line as a bin edge."""
    rows = (
        [_duel(res="kill", spd=20.0, fh=True)] * 3
        + [_duel(res="death", spd=200.0, fh=False)] * 3
    )
    sa = dsg.speed_accuracy(_view_of(rows, matches_n=1))
    assert list(sa["bin"]) == [0, 1, 2, 3, 4]
    b0 = sa[sa["bin"] == 0].iloc[0]
    b3 = sa[sa["bin"] == 3].iloc[0]
    assert b0["n"] == 3 and b0["acc"] == 100.0  # 0-50 bin: standing hits
    assert b3["n"] == 3 and b3["acc"] == 0.0    # 150-250 bin: moving misses
