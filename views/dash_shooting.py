"""The Dashboard's Shooting tab: the aim error (histogram / trend / breakdowns),
the aim-bias scatter (dYaw x dPitch with the head circle and the median cross),
on-head by distance, the accuracy family with intervals, the per-bullet ladder,
the spray lengths, the hitgroups, the flick / settle numbers and the weapons
table."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
from ui import icons
from ui.charts import PAL, style_figure
from views import dash_common as dc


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
    c1, c2 = st.columns([2, 3], gap="small")
    with c1:
        with st.container(border=True):
            st.markdown(f"**{t('m_err')}**", help=t("m_err_help") + " " + t("dc_err_units"))
            if not dist["n"]:
                st.caption(t("dash_dist_empty"))
            else:
                fig = dc.hist_figure(
                    t, dist["values"], "°", dist["median"], dist["p25"], dist["p75"],
                    dist["mean"], vlines=vlines,
                )
                style_figure(fig, height=280, x_title=t("m_err"), y_title=t("dash_dist_y"))
                st.plotly_chart(fig, width="stretch", key="dsh_err_hist")
                st.caption(
                    t(
                        "dash_dist_stats", n=dist["n"],
                        med=dc.fmt("aim_err", dist["median"]),
                        mean=dc.fmt("aim_err", dist["mean"]),
                        p25=dc.fmt("aim_err", dist["p25"]),
                        p75=dc.fmt("aim_err", dist["p75"]),
                    )
                    + " · " + t("dc_bench_tag") + ": " + dc.bench_grade(
                        t, bench, "aim_err_deg", dist["median"]
                    )
                )
    with c2:
        _trend_block(t, d, "aim_err")


@st.fragment
def _trend_block(t, d, default: str = "rating") -> None:
    """The per-match trend of a picked metric: the rolling median + the IQR
    band (a fragment: the metric / window switches redraw only this card)."""
    mids = list(agg.METRICS)
    with st.container(border=True):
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
        st.plotly_chart(
            dc.trend_figure(t, tr, mid, win, iqr=True), width="stretch",
            key="dsh_trend_chart",
        )


def _bias_scatter(t, d) -> None:
    """THE aim-bias scatter: every first shot's (dYaw, dPitch), the head-radius
    circle, the median cross, the outcome colour and the systematic-bias line."""
    b = d.data["bias"]
    with st.container(border=True):
        st.markdown(
            f"**:material/my_location: {t('dc_bias_title')}**",
            help=t("dc_bias_help"),
        )
        if not b["n"]:
            st.caption(t("dc_bias_none"))
            return
        pts = b["points"]
        fig = go.Figure()
        kills = pts[pts["kill"] == "kill"]
        deaths = pts[pts["kill"] != "kill"]
        for part, name, color, sym in (
            (kills, t("res_kill"), PAL["good"], "circle"),
            (deaths, t("res_death"), PAL["bad"], "x"),
        ):
            if not len(part):
                continue
            fig.add_trace(
                go.Scatter(
                    x=part["dy"], y=part["dp"], mode="markers", name=name,
                    marker=dict(color=color, size=7, symbol=sym, opacity=0.7),
                    hovertemplate=(
                        f"dYaw %{{x:+.1f}}° · dPitch %{{y:+.1f}}°<extra>{name}</extra>"
                    ),
                )
            )
        # the head circle at the median duel distance (angular size there)
        head_deg = float(np.median(d.data["dist_d"]["values"])) if d.data["dist_d"]["n"] else 1000.0
        from core.model import head_ang

        ang = float(head_ang(head_deg)) if head_deg > 0 else float("nan")
        if np.isfinite(ang):
            import numpy as _np

            th = _np.linspace(0, 2 * _np.pi, 72)
            fig.add_trace(
                go.Scatter(
                    x=_np.cos(th) * ang / 2, y=_np.sin(th) * ang / 2, mode="lines",
                    line=dict(color=PAL["ctx"], width=1.5, dash="dot"),
                    name=t("dc_head_circle"), hoverinfo="skip",
                )
            )
        # the median cross
        fig.add_vline(x=b["dy_med"], line=dict(color=PAL["you"], width=1.5, dash="dash"))
        fig.add_hline(y=b["dp_med"], line=dict(color=PAL["you"], width=1.5, dash="dash"))
        style_figure(
            fig, height=420, x_title=f"{t('dc_dyaw')}, ° ({t('dc_left_pos')})",
            y_title=f"{t('dc_dpitch')}, ° ({t('dc_up_pos')})",
        )
        fig.update_xaxes(zeroline=True, zerolinecolor=PAL["ctx"])
        fig.update_yaxes(zeroline=True, zerolinecolor=PAL["ctx"])
        fig.update_yaxes(scaleanchor="x", scaleratio=1)
        st.plotly_chart(fig, width="stretch", key="dsh_bias")
        st.caption(
            t(
                "dc_bias_note", n=b["n"],
                dx=f"{abs(b['dy_med']):.1f}", sx=t("dc_left") if b["dy_med"] > 0 else t("dc_right"),
                dy=f"{abs(b['dp_med']):.1f}", sy=t("dc_down") if b["dp_med"] > 0 else t("dc_up"),
                iqr_y=f"{b['dy_iqr']:.1f}", iqr_p=f"{b['dp_iqr']:.1f}",
            )
        )


def _onhead_band(t, d) -> None:
    """On-head % by distance band (in head widths): where the crosshair lands."""
    v = d.v
    dd = v.duels
    with st.container(border=True):
        st.markdown(f"**{t('m_onhead')}**", help=t("m_onhead_help"))
        if not len(dd) or "oh" not in dd.columns or dd["oh"].dropna().empty:
            st.caption(t("dash_dist_empty"))
            return
        rows = []
        for name, lo, hi in agg.BANDS:
            part = dd[(dd["d"] >= lo) & (dd["d"] < hi) & dd["oh"].notna()]
            if not len(part):
                continue
            rows.append(
                {
                    "band": name, "n": len(part),
                    "wins": int((part["res"] == "kill").sum()),
                    "wr": 100.0 * (part["res"] == "kill").mean(),
                    "onhead": 100.0 * part["oh"].astype(bool).mean(),
                    "errhw_med": float(part["errhw"].median())
                    if part["errhw"].notna().any() else np.nan,
                }
            )
        if not rows:
            st.caption(t("dash_dist_empty"))
            return
        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                x=[t(f"flt_dist_{r['band']}") for r in rows],
                y=[r["onhead"] for r in rows],
                marker_color=PAL["you"],
                customdata=[[r["n"], r["wr"]] for r in rows],
                hovertemplate=(
                    "%{x}: %{y:.0f}% " + t("dc_on_head_of")
                    + " · WR %{customdata[1]:.0f}% (n=%{customdata[0]})<extra></extra>"
                ),
                showlegend=False,
            )
        )
        style_figure(fig, height=260, y_title="%")
        st.plotly_chart(fig, width="stretch", key="dsh_onhead_band")
        st.caption(
            " · ".join(
                f"{t(f'flt_dist_{r['band']}')}: {r['onhead']:.0f}% (n={r['n']})"
                for r in rows
            )
        )


def _accuracy_block(t, d) -> None:
    """The accuracy family as grouped bars with Wilson intervals: overall /
    first / follow-up / HS-of-hits / HS-of-kills, plus the AWP note."""
    from core.model import wilson_ci

    v, s = d.v, d.s
    cur = s["cur"]
    rows = []
    shots, hits = v.matches["shots"].sum(), v.matches["hits"].sum()
    fsh, fhi = v.matches["first_shots"].sum(), v.matches["first_hits"].sum()
    hs_hits = v.matches["hs_hits"].sum() if "hs_hits" in v.matches else np.nan
    hs_hits = 100.0 * hs_hits / hits if hits and pd.notna(hs_hits) else np.nan
    for label, k, n in (
        (t("m_acc"), hits, shots),
        (t("m_first_acc"), fhi, fsh),
        (t("dc_follow_acc"), hits - fhi, shots - fsh),
    ):
        if n:
            rows.append({"label": label, "k": float(k), "n": int(n),
                         "v": 100.0 * k / n})
    fig = go.Figure()
    for r in rows:
        lo, hi = wilson_ci(r["k"], r["n"])
        fig.add_trace(
            go.Bar(
                x=[r["label"]], y=[r["v"]],
                error_y=dict(type="data", symmetric=False,
                             array=[hi - r["v"]], arrayminus=[r["v"] - lo]),
                marker_color=PAL["you"],
                hovertemplate=f"{r['label']}: %{{y:.1f}}% (n={r['n']})<extra></extra>",
                showlegend=False,
            )
        )
    style_figure(fig, height=280, y_title="%")
    st.plotly_chart(fig, width="stretch", key="dsh_acc_family")
    st.caption(
        t(
            "dc_acc_note",
            hs_kills=(f"{cur['hs_pct']:.0f}%" if pd.notna(cur.get("hs_pct")) else "—"),
            hs_hits=(f"{hs_hits:.0f}%" if pd.notna(hs_hits) else "—"),
        )
    )


def _ladder_block(t, d) -> None:
    """The per-bullet accuracy ladder (1..15, 15 = 15+) and the spray-length
    histogram: tap / burst / spray."""
    lad = d.data["ladder"]
    spr = d.data["sprays"]
    c1, c2 = st.columns([3, 2], gap="small")
    with c1:
        with st.container(border=True):
            st.markdown(f"**{t('dc_ladder')}**", help=t("dc_ladder_help"))
            if not len(lad) or not lad["shots"].sum():
                st.caption(t("dash_dist_empty"))
            else:
                fig = go.Figure()
                fig.add_trace(
                    go.Bar(
                        x=lad["idx"], y=lad["acc"],
                        customdata=list(zip(lad["shots"], lad["hits"], strict=True)),
                        marker_color=[
                            PAL["good"] if s >= 50 else PAL["you"]
                            for s in lad["shots"]
                        ],
                        hovertemplate=(
                            "%{x}. " + t("dc_bullet") + ": %{y:.0f}% "
                            "(%{customdata[1]}/%{customdata[0]})<extra></extra>"
                        ),
                        showlegend=False,
                    )
                )
                style_figure(fig, height=260, x_title=t("dc_bullet_n"), y_title="%")
                st.plotly_chart(fig, width="stretch", key="dsh_ladder")
    with c2:
        with st.container(border=True):
            st.markdown(f"**{t('dc_spray_len')}**", help=t("dc_spray_len_help"))
            if not len(spr) or not spr["n"].sum():
                st.caption(t("dash_dist_empty"))
            else:
                fig = go.Figure()
                fig.add_trace(
                    go.Bar(
                        x=spr["len"], y=spr["n"], marker_color=PAL["ctx"],
                        hovertemplate="%{x} → %{y}<extra></extra>", showlegend=False,
                    )
                )
                style_figure(fig, height=260, x_title=t("dc_spray_len_x"), y_title=t("dc_series_n"))
                st.plotly_chart(fig, width="stretch", key="dsh_sprays")


def _hitgroups_block(t, d) -> None:
    """The pooled hitgroups: hits / share / damage per zone (horizontal bars)."""
    hg = d.data["hitgroups"]
    with st.container(border=True):
        st.markdown(f"**{t('hit_where')}**", help=t("m_hs_help"))
        if not len(hg):
            st.caption(t("dash_dist_empty"))
            return
        fig = go.Figure()
        labels = [t(f"hg_{z}") if z != "other" else t("wc_other") for z in hg["zone"]]
        fig.add_trace(
            go.Bar(
                y=labels, x=hg["share"], orientation="h",
                marker_color=PAL["you"],
                customdata=list(zip(hg["hits"], hg["dmg"], strict=True)),
                hovertemplate=(
                    "%{y}: %{x:.0f}% " + t("dc_of_hits")
                    + " (%{customdata[0]}, " + t("hit_dmg")
                    + " %{customdata[1]})<extra></extra>"
                ),
                showlegend=False,
            )
        )
        fig.update_yaxes(autorange="reversed")
        style_figure(fig, height=300, x_title="%")
        st.plotly_chart(fig, width="stretch", key="dsh_hitgroups")


def _flick_block(t, d) -> None:
    """The flick numbers: the median pre-shot mouse movement, the sharp share,
    the settle time - with the sensitivity caveat."""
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
    c1, c2, c3 = st.columns(3, gap="small")
    with c1:
        dc.tile(t, "flick", cur.get("flick"))
    with c2:
        st.metric(
            t("dc_flick_sharp"),
            f"{sharp:.0f}%" if pd.notna(sharp) else "—",
            help=t("dc_flick_sharp_help"),
            border=True,
        )
    with c3:
        dc.tile(t, "settle", cur.get("settle"))
    if not settles:
        st.caption(t("m_swing_med_help"))
    else:
        fig = dc.hist_figure(
            t, settles, " ms",
            float(np.median(settles)),
            float(np.percentile(settles, 25)),
            float(np.percentile(settles, 75)),
            mean=float(np.mean(settles)),
        )
        style_figure(fig, height=240, x_title=f"{t('m_settle')}, ms", y_title=t("dc_shots_n"))
        st.plotly_chart(fig, width="stretch", key="dsh_settle")


def _weapons_block(t, d) -> None:
    """The weapons table: every duel number the cache carries per gun (shots,
    accuracy, first, HS, error, distance, moving, risky) + the bullet ladder."""
    from ui import schema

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
    """Draw the Shooting tab."""
    t = d.t
    _err_block(t, d)
    _bias_scatter(t, d)
    _onhead_band(t, d)
    _accuracy_block(t, d)
    _ladder_block(t, d)
    _hitgroups_block(t, d)
    _flick_block(t, d)
    st.markdown(f"**{t('weapons')}**", help=t("sh_weapons_help"))
    _weapons_block(t, d)
