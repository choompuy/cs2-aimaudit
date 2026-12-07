"""The Dashboard's Shooting page: the aim error (histogram / trend / breakdowns),
the aim-bias scatter (square, equal axes, the central region, the outliers
labelled) with the bias card beside it, on-head by distance, the accuracy
family with intervals, the per-bullet ladder with its band, the spray
lengths, the Movement section (views.dash_movement: the speed at the shot
belongs with the shot), the hitgroups silhouette, the flick / settle numbers
(the settle histogram reads the tick grid) and the weapons table."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
import ui.layout as ul
from ui import cards as ucards
from ui import fmt as ufmt
from ui import hitbody as uhitbody
from ui import icons
from ui.charts import PAL, alpha
from views import dash_common as dc
from views import dash_movement

_LADDER_MIN_SHOTS = 50


def _err_block(t, d) -> None:
    """The first-shot aim error: the duel-pool histogram with the benchmark
 bands, plus the trend with the rolling median."""
    dist = d.data["dist_err"]
    bench = d.bench
    bands = (bench.get("metrics") or {}).get("aim_err_deg") or {}
    vlines = []
    try:
        lo, mid, hi = (float(x) for x in bands.get("bands") or [])
        vlines = [(lo, "left"), (mid, "left"), (hi, "left")]
    except (TypeError, ValueError):
        pass
    with ul.grid(2):
        with ul.card():
            st.markdown(f"**{t('m_err')}**", help=t("m_err_help") + " " + t("dc_err_units"))
            if not dist["n"]:
                st.caption(t("dash_dist_empty"))
            else:
                fig = dc.hist_figure(
                    t, dist["values"], "°", dist["median"], dist["p25"], dist["p75"],
                    dist["mean"], vlines=vlines,
                )
                fig.update_xaxes(title_text=f"{t('m_err')}, °")
                fig.update_yaxes(title_text=t("dash_dist_y"))
                dc.render_chart(fig, "dsh_err_hist", height=250)
                dc.card_footer(
                    t("dash_dist_stats", n=dist["n"],
                      med=dc.fmt("aim_err", dist["median"]),
                      mean=dc.fmt("aim_err", dist["mean"]),
                      p25=dc.fmt("aim_err", dist["p25"]),
                      p75=dc.fmt("aim_err", dist["p75"])),
                    t("dc_bench_tag") + ": " + dc.bench_grade(
                        t, bench, "aim_err_deg", dist["median"]
                    ),
                )
        _trend_block(t, d, "aim_err")


@st.fragment
def _trend_block(t, d, default: str = "rating") -> None:
    """The per-match trend of a picked metric: the rolling median + the IQR
 band (a fragment: the metric / window switches redraw only this card)."""
    mids = list(agg.METRICS)
    with ul.card():
        with st.container(horizontal=True, gap="small", vertical_alignment="center"):
            st.markdown(f"**{t('dash_trend')}**", width="content")
            st.space("stretch")
            st.selectbox(
                t("dash_trend_metric"),
                mids,
                format_func=lambda m: t(agg.METRICS[m]["label"]),
                index=mids.index(default) if default in mids else 0,
                key="dsh_trend_metric",
                label_visibility="collapsed",
                persist_state="session",
                width=220,
            )
            st.selectbox(
                t("dash_trend_window"),
                (3, 5, 10, 20),
                index=1,
                format_func=lambda w: t("dash_w_matches", n=w),
                key="dsh_trend_window",
                label_visibility="collapsed",
                persist_state="session",
                help=t("dash_trend_window"),
                width=150,
            )
        mid = st.session_state.get("dsh_trend_metric", default)
        win = int(st.session_state.get("dsh_trend_window", 5))
        v = st.session_state.get("dsh_view")
        if v is None or not len(v.matches):
            st.caption(t("dash_trend_empty"))
            return
        tr = agg.trend(v, mid, win)
        if not len(tr) or tr["value"].isna().all():
            st.caption(t("dash_trend_empty"))
            return
        dc.render_chart(
            dc.trend_figure(t, tr, mid, win, iqr=True), "dsh_trend_chart",
        )


def _bias_scatter(t, d) -> None:
    """THE aim-bias scatter: square, the axes equal (scaleanchor 1:1),
 the view cut to the central region (the 95th percentile per axis), the
 outliers counted and labelled, a 2D density contour in the busy centre,
 the head circle in scale and the median cross."""
    b = d.data["bias"]
    n_out = 0
    with ul.grid(2):
        with ul.card():
            st.markdown(
                f"**:material/my_location: {t('dc_bias_title')}**",
                help=t("dc_bias_help"),
            )
            if not b["n"]:
                st.caption(t("dc_bias_none"))
            else:
                pts = b["points"]
                dx95 = float(np.percentile(np.abs(pts["dy"].to_numpy()), 95))
                dp95 = float(np.percentile(np.abs(pts["dp"].to_numpy()), 95))
                inside = pts[
                    pts["dy"].between(-dx95, dx95) & pts["dp"].between(-dp95, dp95)
                ]
                n_out = b["n"] - len(inside)
                fig = go.Figure()
                if len(inside) >= 30:
                    fig.add_trace(
                        go.Histogram2dContour(
                            x=inside["dy"], y=inside["dp"],
                            colorscale=[
                                [0.0, alpha(PAL["neutral"], 0.0)],
                                [1.0, alpha(PAL["neutral"], 0.35)],
                            ],
                            showscale=False, ncontours=6,
                            hoverinfo="skip", name=t("dc_density"),
                        )
                    )
                kills = inside[inside["kill"] == "kill"]
                deaths = inside[inside["kill"] != "kill"]
                for part, name, color, sym in (
                    (kills, t("res_kill"), PAL["kill"], "circle"),
                    (deaths, t("res_death"), PAL["death"], "x"),
                ):
                    if not len(part):
                        continue
                    fig.add_trace(
                        go.Scatter(
                            x=part["dy"], y=part["dp"], mode="markers", name=name,
                            marker=dict(color=color, size=6, symbol=sym, opacity=0.7),
                            hovertemplate=(
                                f"dYaw %{{x:+.1f}}° · dPitch %{{y:+.1f}}°<extra>{name}</extra>"
                            ),
                        )
                    )
                from core.model import head_ang

                med_d = (
                    float(np.median(d.data["dist_d"]["values"]))
                    if d.data["dist_d"]["n"] else 1000.0
                )
                ang = float(head_ang(med_d)) if med_d > 0 else float("nan")
                if np.isfinite(ang):
                    th = np.linspace(0, 2 * np.pi, 72)
                    fig.add_trace(
                        go.Scatter(
                            x=np.cos(th) * ang / 2, y=np.sin(th) * ang / 2, mode="lines",
                            line=dict(color=PAL["neutral"], width=1.5, dash="dot"),
                            name=t("dc_head_circle"), hoverinfo="skip",
                        )
                    )
                # the median cross
                fig.add_vline(x=b["dy_med"], line=dict(color=PAL["you"], width=1.5, dash="dash"))
                fig.add_hline(y=b["dp_med"], line=dict(color=PAL["you"], width=1.5, dash="dash"))
                fig.update_xaxes(
                    range=[-dx95, dx95], zeroline=True, zerolinecolor=PAL["neutral"],
                    title_text=f"{t('dc_dyaw')}, ° ({t('dc_left_pos')})",
                )
                fig.update_yaxes(
                    range=[-dp95, dp95], zeroline=True, zerolinecolor=PAL["neutral"],
                    scaleanchor="x", scaleratio=1,
                    title_text=f"{t('dc_dpitch')}, ° ({t('dc_up_pos')})",
                )
                dc.render_chart(fig, "dsh_bias", height=440)
                dc.card_footer(
                    t("dc_bias_outliers", n=n_out) if n_out else "",
                    t(
                        "dc_bias_note", n=b["n"],
                        dx=f"{abs(b['dy_med']):.1f}",
                        sx=t("dc_left") if b["dy_med"] > 0 else t("dc_right"),
                        dy=f"{abs(b['dp_med']):.1f}",
                        sy=t("dc_down") if b["dp_med"] > 0 else t("dc_up"),
                        iqr_y=f"{b['dy_iqr']:.1f}", iqr_p=f"{b['dp_iqr']:.1f}",
                    ),
                )
        with ul.card():
            st.markdown(f"**:material/tune: {t('dc_bias_card')}**", help=t("dc_bias_help"))
            if not b["n"]:
                st.caption(t("dc_bias_none"))
            else:
                ucards.kpi_grid(
                    [
                        {
                            "label": t("dc_bias_yaw"),
                            "value_str": ufmt.fmt_signed(b["dy_med"], 1, "°"),
                            "unit": "",
                            "note": t("dc_bias_iqr", v=ufmt.fmt_val(b["dy_iqr"], 1, "°")),
                            "spark": [], "good_up": None, "delta": None,
                        },
                        {
                            "label": t("dc_bias_pitch"),
                            "value_str": ufmt.fmt_signed(b["dp_med"], 1, "°"),
                            "unit": "",
                            "note": t("dc_bias_iqr", v=ufmt.fmt_val(b["dp_iqr"], 1, "°")),
                            "spark": [], "good_up": None, "delta": None,
                        },
                        {
                            "label": t("dc_bias_verdict"),
                            "value_str": t(
                                "dc_bias_where",
                                x=t("dc_left") if b["dy_med"] > 0 else t("dc_right"),
                                y=t("dc_down") if b["dp_med"] > 0 else t("dc_up"),
                            ),
                            "unit": "",
                            "note": t("dc_bias_fix"), "spark": [], "good_up": None,
                            "delta": None,
                        },
                    ]
                )
                if n_out:
                    st.caption(t("dc_bias_outside_note", n=n_out))


def _onhead_band(t, d) -> None:
    """On-head % by distance band (in head widths): where the crosshair lands
 - a compact dot-plot with its interval and n ."""
    v = d.v
    dd = v.duels
    with ul.card():
        st.markdown(f"**{t('m_onhead')}**", help=t("m_onhead_help"))
        if not len(dd) or "oh" not in dd.columns or dd["oh"].dropna().empty:
            st.caption(t("dash_dist_empty"))
            return
        rows = []
        for name, lo, hi in agg.BANDS:
            part = dd[(dd["d"] >= lo) & (dd["d"] < hi) & dd["oh"].notna()]
            if not len(part):
                continue
            k = int(part["oh"].astype(bool).sum())
            rows.append(
                {
                    "label": t(f"flt_dist_{name}"), "n": len(part), "wins": k,
                    "wr": 100.0 * k / len(part),
                    "note": " · WR "
                    + ufmt.fmt_pct(100.0 * (part["res"] == "kill").mean(), 0),
                }
            )
        if not rows:
            st.caption(t("dash_dist_empty"))
            return
        fig = dc.forest_figure(t, rows)
        dc.render_chart(fig, "dsh_onhead_band", height=36 * len(rows) + 90)
        dc.card_footer(
            " · ".join(f"{r['label']}: {ufmt.fmt_pct(r['wr'], 0)} (n={r['n']})"
                       for r in rows)
        )


def _accuracy_block(t, d) -> None:
    """The accuracy family: one card titled with its rows as a forest (dot +
 Wilson interval), the HS tiles beside it ."""
    from core.model import wilson_ci

    v, s = d.v, d.s
    cur = s["cur"]
    shots, hits = v.matches["shots"].sum(), v.matches["hits"].sum()
    fsh, fhi = v.matches["first_shots"].sum(), v.matches["first_hits"].sum()
    hs_hits_pct = (
        100.0 * v.matches["hs_hits"].sum() / hits
        if "hs_hits" in v.matches and hits else np.nan
    )
    with ul.grid(2):
        with ul.card():
            st.markdown(f"**{t('dc_acc_family')}**", help=t("m_acc_help"))
            rows = []
            for label, k, n in (
                (t("m_acc"), hits, shots),
                (t("m_first_acc"), fhi, fsh),
                (t("dc_follow_acc"), hits - fhi, shots - fsh),
            ):
                if n:
                    rows.append(
                        {"label": label, "k": k, "n": int(n),
                         "wr": 100.0 * k / n}
                    )
            if not rows:
                st.caption(t("dash_dist_empty"))
            else:
                for r in rows:
                    lo, hi = wilson_ci(r["k"], r["n"])
                    r["note"] = (
                        f" · 95% {ufmt.fmt_val(lo, 0, '–')}{ufmt.fmt_val(hi, 0, '')}"
                        if r["n"] >= 30 else f" · n={r['n']}"
                    )
                fig = dc.forest_figure(t, rows)
                dc.render_chart(fig, "dsh_acc_family", height=36 * len(rows) + 90)
        ucards.kpi_grid(
            [
                {
                    "label": t("dc_hs_of_kills"), "value_str": dc.fmt("hs_pct", cur.get("hs_pct")),
                    "unit": "", "spark": [], "good_up": True, "delta": None,
                    "note": "", "tip": t("col_hs_kills_help"),
                },
                {
                    "label": t("dc_hs_of_hits"), "value_str": dc.fmt("hs_hits", hs_hits_pct),
                    "unit": "", "spark": [], "good_up": True, "delta": None,
                    "note": "", "tip": t("dc_hs_of_hits_note"),
                },
            ]
        )


def _ladder_block(t, d) -> None:
    """The per-bullet accuracy ladder (1..15, 15 = 15+): a line with its
 Wilson band, the small-n points dimmed and a legend explaining them,
 plus the spray-length histogram (1/3 width)."""
    lad = d.data["ladder"]
    spr = d.data["sprays"]
    with ul.grid(2):
        with ul.card():
            st.markdown(f"**{t('dc_ladder')}**", help=t("dc_ladder_help"))
            if not len(lad) or not lad["shots"].sum():
                st.caption(t("dash_dist_empty"))
            else:
                from core.model import wilson_ci

                e = lad[lad["shots"] > 0]
                bounds = [
                    wilson_ci(int(k), int(n))
                    for k, n in zip(e["hits"], e["shots"], strict=True)
                ]
                lo = [b[0] for b in bounds]
                hi = [b[1] for b in bounds]
                fig = go.Figure()
                fig.add_trace(
                    go.Scatter(
                        x=list(e["idx"]) + list(e["idx"])[::-1],
                        y=list(hi) + list(lo)[::-1],
                        fill="toself", fillcolor=alpha(PAL["neutral"], 0.2),
                        line=dict(width=0), hoverinfo="skip",
                        name=t("dc_ci_band"),
                    )
                )
                dim = e["shots"] < _LADDER_MIN_SHOTS
                solid = e[~dim]
                faint = e[dim]
                fig.add_trace(
                    go.Scatter(
                        x=solid["idx"], y=solid["acc"], mode="lines+markers",
                        line=dict(color=PAL["you"], width=2),
                        marker=dict(size=7),
                        name=t("dc_ladder_enough", n=_LADDER_MIN_SHOTS),
                        customdata=list(zip(solid["shots"], solid["hits"], strict=True)),
                        hovertemplate=(
                            "%{x}. " + t("dc_bullet") + ": %{y:.0f}% "
                            "(%{customdata[1]}/%{customdata[0]})<extra></extra>"
                        ),
                    )
                )
                if len(faint):
                    fig.add_trace(
                        go.Scatter(
                            x=faint["idx"], y=faint["acc"], mode="markers",
                            marker=dict(color=PAL["neutral"], size=7, opacity=0.55),
                            name=t("dc_ladder_few", n=_LADDER_MIN_SHOTS),
                            customdata=list(zip(faint["shots"], faint["hits"], strict=True)),
                            hovertemplate=(
                                "%{x}. " + t("dc_bullet") + ": %{y:.0f}% "
                                "(%{customdata[1]}/%{customdata[0]})<extra></extra>"
                            ),
                        )
                    )
                fig.update_xaxes(title_text=t("dc_bullet_n"), dtick=1)
                fig.update_yaxes(title_text="%")
                dc.render_chart(fig, "dsh_ladder", height=260)
        with ul.card():
            st.markdown(f"**{t('dc_spray_len')}**", help=t("dc_spray_len_help"))
            if not len(spr) or not spr["n"].sum():
                st.caption(t("dash_dist_empty"))
            else:
                fig = go.Figure()
                fig.add_trace(
                    go.Bar(
                        x=spr["len"], y=spr["n"], marker_color=PAL["neutral"],
                        hovertemplate="%{x} → %{y}<extra></extra>", showlegend=False,
                    )
                )
                fig.update_xaxes(title_text=t("dc_spray_len_x"), dtick=1)
                fig.update_yaxes(title_text=t("dc_series_n"))
                dc.render_chart(fig, "dsh_sprays", height=260)


def _hitgroups_block(t, d) -> None:
    """The pooled hitgroups: the body silhouette with the shares (the same
 component the single-match page uses), the shares summing to 100% of the
 hits ."""
    hg = d.data["hitgroups"]
    with ul.card():
        st.markdown(f"**{t('hit_where')}**", help=t("m_hs_help"))
        if not len(hg):
            st.caption(t("dash_dist_empty"))
            return
        regions = [
            {"k": str(r["zone"]), "n": t(f"hg_{r['zone']}") if r["zone"] != "other"
             else t("wc_other"), "h": int(r["hits"]), "d": int(round(r["dmg"]))}
            for _, r in hg.iterrows()
        ]
        base = uhitbody.view(
            t("dc_hitgroups_sub", n=int(hg["hits"].sum())),
            [
                (t("col_hits"), ufmt.fmt_int(hg["hits"].sum())),
                (t("hit_dmg"), ufmt.fmt_int(hg["dmg"].sum())),
            ],
            regions,
        )
        uhitbody.hitbody(
            key="dsh_hitbody",
            title=t("hit_where"),
            cols=[t("hit_region"), t("col_hits"), t("hit_dmg"), "%"],
            base=base,
        )


def _flick_block(t, d) -> None:
    """The flick / settle numbers: the KPI tiles with their units and
 the settle histogram on the TICK grid (the metric is quantized by the
 tick, so one bar per tick - the '0-1 tick' pile stands apart, the tooltip
 explains it)."""
    cur = d.s["cur"]
    flicks = []
    for one in d.v.matches.get("flick", []):
        flicks.extend(x for x in one if x is not None)
    settles = []
    for one in d.v.matches.get("settle", []):
        settles.extend(x for x in one if x is not None)
    sharp = (
        100.0 * sum(1 for x in flicks if 2.0 * float(np.median(flicks)) <= x) / len(flicks)
        if flicks else np.nan
    )
    delta = (d.s.get("delta") or {}).get("settle")
    with ul.grid(2):
        ucards.kpi_grid(
            [
                dc.kpi_dict(t, "flick", cur.get("flick"),
                            note=t("m_swing_med_help")),
                {
                    "label": t("dc_flick_sharp"),
                    "value_str": ufmt.fmt_pct(sharp) if pd.notna(sharp) else "—",
                    "unit": "", "spark": [], "good_up": None, "delta": None,
                    "note": "", "tip": t("dc_flick_sharp_help"),
                },
                dc.kpi_dict(t, "settle", cur.get("settle"), delta=delta,
                            note=t("dc_settle_quantized")),
            ]
        )
        with ul.card():
            st.markdown(f"**{t('m_settle')}**", help=t("m_settle_help"))
            if not settles:
                st.caption(t("dash_dist_empty"))
            else:
                tick_ms = 1000.0 / 64.0
                tr = d.v.matches.get("tickrate")
                rates = [
                    float(x)
                    for x in (tr if hasattr(tr, "tolist") else (tr or []))
                    if pd.notna(x)
                ]
                if rates:
                    tick_ms = 1000.0 / float(np.median(rates))
                ticks = [int(round(v / tick_ms)) for v in settles]
                top = max(ticks)
                counts = [ticks.count(i) for i in range(0, max(top, 4) + 1)]
                fig = go.Figure()
                fig.add_trace(
                    go.Bar(
                        x=[f"{i}" for i in range(len(counts))], y=counts,
                        marker_color=PAL["neutral"], showlegend=False,
                        customdata=[[counts[i]] for i in range(len(counts))],
                        hovertemplate=(
                            "%{x} " + t("dc_ticks") + " (~%{x:.0f}·"
                            + f"{tick_ms:.1f}" + " ms): %{y}<extra></extra>"
                        ),
                    )
                )
                fig.update_xaxes(
                    title_text=f"{t('m_settle')}, " + t("dc_ticks"), dtick=1
                )
                fig.update_yaxes(title_text=t("dc_shots_n"))
                dc.render_chart(fig, "dsh_settle", height=240)
                dc.card_footer(
                    t("dc_med_iqr", med=ufmt.fmt_val(np.median(settles), 0, " ms"),
                      p25=ufmt.fmt_val(np.percentile(settles, 25), 0, " ms"),
                      p75=ufmt.fmt_val(np.percentile(settles, 75), 0, " ms")),
                    t("dc_settle_quantized"),
                )


def _weapons_block(t, d) -> None:
    """The weapons table: every duel number the cache carries per gun (shots,
 accuracy, first, HS, error, distance, moving, risky) + the bullet ladder."""

    rows = agg.by_weapon(d.v)
    if not len(rows):
        st.caption(t("dash_empty_tab"))
        return
    w = d.v.weapons
    extra = {}
    if len(w):
        g = w.groupby("w").agg(
            med_d=("med_d", "median"), med_s=("med_s", "median"),
            mov=("mov", "mean"), rsk=("rsk", "mean"), err_med=("err_med", "median"),
        )
        extra = {
            gw: {
                "med_d": g.at[gw, "med_d"], "med_s": g.at[gw, "med_s"],
                "mov": g.at[gw, "mov"], "rsk": g.at[gw, "rsk"],
                "err_med": g.at[gw, "err_med"],
            }
            for gw in g.index
        }
    from ui import schema

    w_vals, w_labels, w_icons = icons.weapon_cells(list(rows["weapon"]))
    low = [int(n) < agg.MIN_N_DUELS for n in rows["duels"]]

    def _low(label, lo):
        return f"{label} · {t('dash_low_tag')}" if lo else label

    def _num(col):
        return [None if pd.isna(x) else float(x) for x in col]

    cells = {
        "weapon": w_vals,
        "weapon_disp": [
            _low(lab, lo) for lab, lo in zip(w_labels, low, strict=True)
        ],
        "dduels": _num(rows["duels"]),
        "kdr": _num(rows["kd"]),
        "hs_kills": _num(rows["hs_pct"]),
        "dfirst": _num(rows["first_pct"]),
        "open_rate": _num(rows["open_win_pct"]),
        "accuracy": _num(rows["accuracy"]),
        "w_err": _num([extra.get(ww, {}).get("err_med", np.nan) for ww in rows["weapon"]]),
        "w_med_d": _num([extra.get(ww, {}).get("med_d", np.nan) for ww in rows["weapon"]]),
        "w_mov": _num([extra.get(ww, {}).get("mov", np.nan) for ww in rows["weapon"]]),
        "w_rsk": _num([extra.get(ww, {}).get("rsk", np.nan) for ww in rows["weapon"]]),
        "low_raw": ["low" if lo else "" for lo in low],
    }
    schema.table("dash_weapons", cells, key="dsh_tbl_weapons", icons=w_icons)
    st.caption(t("dc_awp_note"))


def render(d) -> None:
    """Draw the Shooting page."""
    t = d.t
    _err_block(t, d)
    _bias_scatter(t, d)
    _onhead_band(t, d)
    _accuracy_block(t, d)
    _ladder_block(t, d)
    st.subheader(f":material/directions_run: {t('sec_movement')}")
    dash_movement.render(d)
    _hitgroups_block(t, d)
    _flick_block(t, d)
    st.markdown(f"**{t('weapons')}**", help=t("sh_weapons_help"))
    _weapons_block(t, d)
