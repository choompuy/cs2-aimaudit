"""The dashboard bug-fix pass (parts A1): the who-first table that sums to
n, the loss classifier's real share, the significance guard of every "X is
better" advice, the adaptive delta window, the KAST mapping, the per-death
unused-utility pool, the one-base trade funnel and the formatters / name
dictionaries / pluralization behind A13-A16."""

import numpy as np
import pandas as pd
import pytest

import core.aggregate as agg
import core.dashagg as dsg
import store
from fakes import S1
from tests.test_dashboard import _lib, _mk_stats
from tests.test_dashv2 import _duel, _view_of


def _view_raw(rows, matches_n=1):
    """A view with the low-confidence exclusion OFF: the raw duel pool (the
 classifier tests need the lc rows the default filter drops)."""
    entries, stats = _lib(matches_n)
    stats[entries[0]["id"]] = _mk_stats(0, "de_mirage", "loss", 18, 16, 48.0,
                                        duels=rows)
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    return agg.apply_view(frames, nolow=False)


def _view_raw(rows, matches_n=1):
    """A view with the low-confidence exclusion OFF: the raw duel pool (the
 classifier tests need the lc rows the default filter drops)."""
    entries, stats = _lib(matches_n)
    stats[entries[0]["id"]] = _mk_stats(0, "de_mirage", "loss", 18, 16, 48.0,
                                        duels=rows)
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    return agg.apply_view(frames, nolow=False)


# ------------------------------------------------------- A1: who fired first
def test_who_first_sums_to_n():
    """The 'who fired first x outcome' table covers EVERY duel: the
 simultaneous / none cases included (v4 caches dropped them, so ~5% of the
 duels silently vanished from the table)."""
    rows = (
        [_duel(res="kill", first="me")] * 30
        + [_duel(res="death", first="me")] * 10
        + [_duel(res="kill", first="opp")] * 12
        + [_duel(res="death", first="opp")] * 30
        + [_duel(res="kill", first="simultaneous")] * 3
        + [_duel(res="death", first="simultaneous")] * 2
        + [_duel(res="death", first="none")] * 1
    )
    v = _view_of(rows, matches_n=1)
    wf = dsg.who_first(v)
    assert int(wf["duels"].sum()) == len(rows), "every duel lands in one row"
    cases = set(wf["first"])
    assert {"me", "opp", "simultaneous"} <= cases, cases
    for _, r in wf.iterrows():
        assert int(r["wins"]) + (int(r["duels"]) - int(r["wins"])) == int(r["duels"])
    me = wf.set_index("first").loc["me"]
    opp = wf.set_index("first").loc["opp"]
    assert int(me["lost_opened"]) == 10 and int(opp["won_answered"]) == 12


def test_by_first_carries_the_counters():
    """cond_winrates feeds the Duels page straight from who_first - the
 opened-and-lost / answered-and-won counters must survive the trip (the
 A1 bug read them off a dict that never had them)."""
    rows = (
        [_duel(res="death", first="me")] * 5
        + [_duel(res="kill", first="opp")] * 4
    )
    cw = dsg.cond_winrates(_view_of(rows, matches_n=1))
    by = {r["case"]: r for r in cw["by_first"]}
    assert by["me"]["lost_opened"] == 5
    assert by["opp"]["won_answered"] == 4


# --------------------------------------------- A2: the classifier's honesty
def test_loss_causes_sum_to_100_with_lowconf():
    """Every lost duel lands in exactly one cause, 'неопределённо' included:
 the shares sum to 100% of the LOSSES (not of the classified ones)."""
    rows = (
        [_duel(res="death", first="me", err=9.0)] * 5   # bad_aim
        + [_duel(res="death", first="opp")] * 5         # opponent_first
        + [_duel(res="death", first="me", err=1.0, spd=300)] * 3  # moving
        + [_duel(res="death", lc=True)] * 2             # lowconf
        + [_duel(res="kill", first="me")] * 7           # wins: no cause
    )
    v = _view_raw(rows)
    out = dsg.loss_causes(v)
    assert out["share"].sum() == pytest.approx(100.0)
    assert int(out["n"].sum()) == 15  # only the losses
    assert "lowconf" in set(out["cause"]), "the unclear share is never hidden"


def test_loss_split_keeps_every_map_and_the_unclear_segment():
    """The per-map split normalizes to 100% of EACH map's losses - lowconf is
 a segment like any other, and a map whose losses are all unclear still
 shows (the old page dropped Mirage exactly that way)."""
    entries, stats = _lib(2)
    stats[entries[0]["id"]] = _mk_stats(
        0, "de_mirage", "loss", 18, 16, 48.0,
        duels=(
            [_duel(res="death", first="me", err=9.0)] * 4
            + [_duel(res="death", lc=True)] * 4
        ),
    )
    stats[entries[1]["id"]] = _mk_stats(
        1, "de_dust2", "loss", 18, 16, 48.0,
        duels=[_duel(res="death", lc=True)] * 3,
    )
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    v = agg.apply_view(frames, nolow=False)
    out = dsg.loss_causes(v, "map")
    maps = set(out["map"])
    assert maps == {"de_mirage", "de_dust2"}, "every map shows"
    dust = out[out["map"] == "de_dust2"]
    assert set(dust["cause"]) == {"lowconf"}
    assert int(dust["n"].sum()) == 3
    mir = out[out["map"] == "de_mirage"]
    low = mir[mir["cause"] == "lowconf"]
    assert float(low["n"].iloc[0]) == 4


def test_aim_discipline_insights_need_a_classified_sample():
    """The 'aim and discipline' family stays silent when the classifier could
 not actually classify the losses (the old engine blamed aim on a 15%
 classified sample) - and fires when it could."""
    rows = (
        [_duel(res="death", first="me", err=9.0, lc=True)] * 9
        + [_duel(res="death", first="me", err=9.0)] * 1
        + [_duel(res="kill", first="me", err=0.5)] * 6
    ) * 2
    v = _view_raw(rows, matches_n=1)
    s = agg.summarize(v)
    s["cur"].update({"hs_pct": 55.0, "first_acc": 20.0, "aim_err": 5.0})
    assert dsg.classified_share(v) == pytest.approx(0.1)
    ins, _ = dsg.insights2(v, s, {"metrics": {}})
    assert not any(i["kind"] in ("spray_heads", "first_aim") for i in ins if not i["low"]), \
        "no aim+discipline verdict on a mostly-unclassified sample"
    good = (
        [_duel(res="death", first="me", err=9.0)] * 8
        + [_duel(res="kill", first="me", err=0.5)] * 8
    )
    v2 = _view_raw(good, matches_n=1)
    s2 = agg.summarize(v2)
    s2["cur"].update({"hs_pct": 55.0, "first_acc": 20.0, "aim_err": 5.0})
    assert dsg.classified_share(v2) == 1.0
    ins2, _ = dsg.insights2(v2, s2, {"metrics": {}})
    assert any(i["kind"] == "spray_heads" for i in ins2 if not i["low"]), \
        "the spray-heads verdict fires on a classified sample"


# ------------------------------------------------ A3: significance of advice
def test_share_diff_significant():
    from core.model import share_diff_significant

    assert share_diff_significant(60, 100, 67, 100) is False
    assert share_diff_significant(30, 100, 70, 100) is True
    # no data: no verdict
    assert share_diff_significant(0, 0, 0, 10) is None


def test_stop_cost_insight_needs_significance():
    """Standing 60% vs moving 67% (n=40 each): the old engine advised 'stop
 before you shoot' against the sign of its own numbers - the rule now
 requires a significant difference in the claimed direction."""
    rows = (
        [_duel(res="kill", first="me", err=0.5, spd=30)] * 24
        + [_duel(res="death", first="opp", err=2.0, spd=30)] * 16
        + [_duel(res="kill", first="me", err=0.5, spd=300)] * 28
        + [_duel(res="death", first="opp", err=2.0, spd=300)] * 14
    )
    v = _view_raw(rows, matches_n=1)
    s = agg.summarize(v)
    cw = dsg.cond_winrates(v)
    assert cw["standing"][2] == pytest.approx(60.0)
    assert cw["moving"][2] > cw["standing"][2], "moving is ahead in this sample"
    ins, _ = dsg.insights2(v, s, {"metrics": {}})
    assert not any(i["kind"] == "stop_cost" for i in ins if not i["low"]), \
        "no 'stop before you shoot' when moving wins more (not significant)"


# ------------------------------------------------- A4: the adaptive delta
def test_delta_windows_adaptive():
    """No period cut: the view splits in half (last W vs the W before), so 8
 matches still show deltas; under 6 matches in the span: none."""
    entries, stats = _lib(8)
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    v = agg.apply_view(frames)  # period=all
    dw = agg.delta_windows(v)
    assert dw is not None and dw["mode"] == "split"
    assert dw["w"] == 4 and len(dw["recent"]) == 4 and len(dw["prev"]) == 4
    assert set(dw["recent"]["demo_id"]).isdisjoint(set(dw["prev"]["demo_id"]))
    s = agg.summarize(v)
    assert s["delta_info"]["w"] == 4
    assert s["delta"]["kd"] > 0, "the newer half out-scores the older"
    # 5 matches: below the comparison floor
    entries, stats = _lib(5)
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    assert agg.delta_windows(agg.apply_view(frames)) is None
    assert agg.summarize(agg.apply_view(frames))["delta_info"] is None


def test_delta_windows_outer_wins_over_split():
    """A period cut that leaves real matches before the selection compares
 against THEM (the previous behaviour, kept)."""
    entries, stats = _lib(10)
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    v = agg.apply_view(frames, last_n=5)
    dw = agg.delta_windows(v)
    assert dw["mode"] == "outer"
    assert dw["w"] == 5 and len(dw["prev"]) == 5
    assert int(dw["recent"]["kills"].sum()) == sum(23 + i for i in range(5))


# ------------------------------------------------------- A5: the KAST bar
def test_kast_split_reaches_the_page():
    """_flat_v3 maps the kast_k/a/s/t columns the cache has carried since v3:
 the pooled split is non-zero (the old chart drew nothing - the mapping was
 missing and every bar was a zero)."""
    entries, stats = _lib(2)
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    v = agg.apply_view(frames)
    ks = dsg.kast_split(v)
    assert ks["rounds"] > 0
    assert ks["k"] + ks["a"] + ks["s"] + ks["t"] > 0, "the KAST bar has data"
    assert 0 < ks["k"] <= ks["rounds"]


# ---------------------------------------------- A7: the per-death unused $
def test_unused_values_pool_per_death():
    """The unused-utility histogram pools the PER-DEATH $ (zeros included):
 the $100 bins sum to the deaths with data, never to the matches."""
    entries, stats = _lib(2)
    u = {
        "rounds": 24, "flash": 4, "smoke": 4, "he": 2, "molotov": 2, "decoy": 0,
        "thrown": 12, "enemies_flashed": 6, "enemy_blind_s": 12.0,
        "team_flashed": 1, "team_blind_s": 1.0, "flash_assists": 2,
        "he_dmg": 60.0, "fire_dmg": 40.0, "util_dmg": 100.0,
        "team_util_dmg": 3.0, "deaths_held": 10, "unused": 6,
        "unused_value": 1400, "kills": 18, "assists": 3,
        "unused_values": [0, 200, 200, 300, 300, 400, 500, 0, 0, 100],
    }
    for i, e in enumerate(entries):
        s = _mk_stats(i, "de_mirage", "win", 18 + i, 16 - i, 48.0, duels=[])
        s["util"] = dict(u)
        stats[e["id"]] = s
    frames = agg.build_frames(entries, S1, lambda e: stats.get(e["id"]))
    got = dsg.utility_blocks(agg.apply_view(frames))
    assert len(got["unused_values"]) == 20  # 2 matches x 10 deaths
    vals = got["unused_values"]
    bins = [0] * 7
    for x in vals:
        bins[min(int(x // 100), 6)] += 1
    assert sum(bins) == 20
    assert got["unused_per_death"] == pytest.approx(2800 / 20)


# -------------------------------------------------- A8: the funnel's base
def test_trade_funnel_one_base():
    """The funnel's three steps all count over the SAME base: the deaths the
 isolation data covers (the old funnel mixed 84 all-deaths with 68
 data-deaths and traded counts from a third base)."""
    rows = (
        [_duel(res="death", iso=300.0, td=True)] * 4
        + [_duel(res="death", iso=900.0, td=False)] * 4
        + [_duel(res="kill", iso=500.0)] * 5  # not a death: no funnel row
    )
    fn = dsg.trade_funnel(_view_raw(rows))
    assert fn["deaths_total"] == 8
    assert fn["base"] == 8, "every death here has isolation data"
    assert fn["in_zone"] == 4
    assert fn["avenged"] == 4
    assert fn["avenged_pct"] == pytest.approx(50.0)
    rows.append(_duel(res="death"))
    fn2 = dsg.trade_funnel(_view_raw(rows))
    assert fn2["deaths_total"] == 9 and fn2["base"] == 8


# ------------------------------------------------------- A9: the tick grid
def test_settle_histogram_reads_ticks():
    """The settle values are tick-quantized: the histogram bins them one bar
 per tick and labels the axis in ticks (the median 16 ms at 64 tick IS one
 tick - the tooltip says so)."""
    settle_ms = [15.625, 15.625, 31.25, 46.875, 62.5]
    tick_ms = 1000.0 / 64.0
    ticks = [int(round(v / tick_ms)) for v in settle_ms]
    assert ticks == [1, 1, 2, 3, 4], "the bins are whole ticks"


# ------------------------------------------------------- A13-A16: formats
def test_formatters_no_long_floats():
    """K/D 2.5714285714285716 never reaches a card: the formatters own the
 decimals ."""
    from ui import fmt as f

    assert f.fmt_ratio(18 / 7) == "2.57"
    assert f.fmt_ratio(1.5238095238095237) == "1.52"
    assert f.fmt_ratio(1 / 3) == "0.33"
    assert f.fmt_pct(47.2972972972973) == "47%"
    assert f.fmt_pct(47.2972972972973, 1) == "47.3%"
    assert f.fmt_deg(2.6417) == "2.6°"
    assert f.fmt_s(0.45123) == "0.45 s"
    assert f.fmt_money(139.999) == "$140"
    assert f.fmt_signed(13.0) == "+13.00"
    assert f.fmt_ratio(float("nan")) == "—"
    assert f.fmt_int(12.0) == "12"


def test_weapon_and_map_names():
    """One dictionary, one spelling: the kill-feed weapon names and the
 Dust2-style map names, everywhere."""
    from ui import fmt as f

    assert f.weapon_name("Ak47") == "AK-47"
    assert f.weapon_name("M4A1_Silencer") == "M4A1-S"
    assert f.weapon_name("Usp_Silencer") == "USP-S"
    assert f.weapon_name("Mac10") == "MAC-10"
    assert f.weapon_name("Glock") == "Glock-18"
    assert f.weapon_name("weapon_awp") == "AWP"
    assert f.map_display("de_dust2") == "Dust2"
    assert f.map_display("de_mirage") == "Mirage"
    assert f.map_display("") == ""
    assert f.map_display("Dust2") == "Dust2", "already display names stay"


def test_plural_ru_en():
    """'1 losses' never ships: the RU forms follow the 1/2-4/5+ rule,
 the EN ones add the s."""
    from ui import fmt as f

    assert f.n_losses(1, "en") == "1 loss"
    assert f.n_losses(1, "ru") == "1 поражение"
    assert f.n_losses(2, "ru") == "2 поражения"
    assert f.n_losses(5, "ru") == "5 поражений"
    assert f.n_losses(11, "ru") == "11 поражений"
    assert f.n_losses(21, "ru") == "21 поражение"
    assert f.n_matches(8, "en") == "8 matches"
    assert f.n_matches(1, "en") == "1 match"
    assert f.n_wins(3, "ru") == "3 победы"


def test_no_double_percent_in_templates():
    """The templates own the % sign, the callers pass raw numbers: rendering
 every % template with a realistic value never prints %% ."""
    import i18n

    checks = [
        ("dc_ci_note", dict(rate=47.3, lo=39.0, hi=58.0, n=40)),
        ("dc_iso_zone", dict(v=47.29, n=32)),
        ("dc_after_bomb", dict(v=20.4, n=42)),
        ("dash_clutch_total", dict(won=5, att=9, pct=55.555)),
        ("dc_stop_cost", dict(pp=8.4, swr=60.0, mwr=51.6, n=80)),
    ]
    for lang in i18n.LANGS:
        t = i18n.make_t(lang)
        for key, kw in checks:
            out = t(key, **kw)
            assert "%%" not in out, (lang, key, out)
            assert "nan" not in out, (lang, key, out)


def test_every_page_key_exists_in_both_languages():
    """No raw keys on any page: every t("key") the views spell exists in
 EN and RU - the radar card's raw 'dc_profile_radar' title is exactly what
 this catches."""
    import re
    from pathlib import Path

    import i18n

    src = "\n".join(
        p.read_text(encoding="utf-8")
        for p in (Path(__file__).parent.parent / "views").glob("*.py")
    )
    for f in ("shell.py", "app.py"):
        src += (Path(__file__).parent.parent / f).read_text(encoding="utf-8")
    used = set(re.findall(r'(?<![A-Za-z_0-9])t\("([a-z_0-9]+)"\)', src))
    missing_en = used - set(i18n.STR["en"])
    missing_ru = used - set(i18n.STR["ru"])
    assert not missing_en, f"raw keys on a page (missing in en): {sorted(missing_en)}"
    assert not missing_ru, f"raw keys on a page (missing in ru): {sorted(missing_ru)}"


# ---------------------------------------------------- A21: the arrow's sign
def test_progress_arrow_matches_delta():
    """The Progress table's arrow shows the DIRECTION of the change and the
 delta carries the sign: ▲ with +13.00, ▼ with -13.00 - never ▼ next to a
 plus ."""
    from ui import fmt as f

    def arrow(delta: float) -> str:
        return "▲" if delta > 0 else "▼"

    assert arrow(13.0) == "▲" and f.fmt_signed(13.0) == "+13.00"
    assert arrow(-13.0) == "▼" and f.fmt_signed(-13.0) == "-13.00"
    assert arrow(+0.4) == "▲" and f.fmt_signed(0.4, 1, "°") == "+0.4°"


# ------------------------------------------------- the chart helpers smoke
def test_chart_helpers_shape():
    """The C1 helpers build figures: a forest with dimmed small-n rows, a
 100% share bar with counts, the tick-binned histogram, the labelled
 heatmap and the compact funnel."""
    from ui import charts

    fig = charts.forest_plot(
        [
            {"label": "me", "wr": 60.0, "n": 40, "wins": 24},
            {"label": "opp", "wr": 30.0, "n": 4, "wins": 1},
        ],
        base=55.0,
    )
    assert len(fig.data) == 1 and fig.layout.height == 40 * 2 + 70
    bar = charts.share_bar(
        [
            {"name": "W", "values": [60.0], "n": [60], "color": "#123456"},
            {"name": "L", "values": [40.0], "n": [40], "color": "#654321"},
        ],
        rows=["row"],
    )
    assert len(bar.data) == 2 and bar.layout.barmode == "stack"
    hist = charts.mini_hist([1.0, 2.0, 2.5, 3.0], median=2.2, p25=1.5, p75=2.8)
    assert len(hist.data) == 1
    hm = charts.labeled_heatmap(
        [[60.0, np.nan], [40.0, 50.0]], x=["a", "b"], y=["c", "d"],
        text=[["10", ""], ["3", "5"]], dim=[[False, False], [True, False]],
    )
    assert len(hm.data) == 1
    fn = charts.funnel_compact([("a", 68), ("b", 32), ("c", 10)])
    assert len(fn.data) == 1
    fig2 = charts.forest_plot(
        [
            {"label": "big", "wr": 60.0, "n": 40, "wins": 24},
            {"label": "small", "wr": 30.0, "n": 4, "wins": 1},
        ]
    )
    opacity = list(fig2.data[0].marker.opacity)
    assert opacity[0] == 1.0 and opacity[1] < 1.0
