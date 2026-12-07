"""The Dashboard's Utility tab: quality and quantity SEPARATELY (then combined,
like Leetify), the per-kind throws, the flash effectiveness against the
benchmark bands, the grenade damage, the unused utility and the
quantity x quality scatter (one point per match, quadrants on my medians)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ui.charts import PAL, style_figure
from views import dash_common as dc

_KINDS = ("flash", "smoke", "he", "molotov", "decoy")


def _scores(t, d) -> None:
    sc = d.data["scores"]
    u = d.data["util"]
    c1, c2, c3 = st.columns(3, gap="small")
    with c1:
        st.metric(
            t("dc_util_quality"),
            f"{sc['utility_quality']:.0f}" if pd.notna(sc["utility_quality"]) else "—",
            help=t("dc_util_quality_help"), border=True,
        )
    with c2:
        st.metric(
            t("dc_util_quantity"),
            f"{sc['utility_quantity']:.0f}" if pd.notna(sc["utility_quantity"]) else "—",
            help=t("dc_util_quantity_help"), border=True,
        )
    with c3:
        st.metric(
            t("dc_score_utility"),
            f"{sc['utility']:.0f}" if pd.notna(sc["utility"]) else "—",
            help=t("dc_score_help", name=t("dc_score_utility")), border=True,
        )
    if not u["n"]:
        st.info(t("dc_util_none"), icon=":material/local_fire_department:")
        return


def _quantity(t, d) -> None:
    """The throws by kind: totals, per round, and per match as a stacked bar."""
    u = d.data["util"]
    with st.container(border=True):
        st.markdown(f"**{t('dc_nade_count')}**", help=t("dc_nade_count_help"))
        fig = go.Figure()
        thrown = {k: u[k] for k in _KINDS}
        fig.add_trace(
            go.Bar(
                x=[t(f"ut_kind_{k}") for k in _KINDS],
                y=[thrown[k] for k in _KINDS],
                marker_color=PAL["you"],
                customdata=[[t(f"ut_kind_{k}"), 100.0 * thrown[k] / max(u["thrown"], 1)]
                            for k in _KINDS],
                hovertemplate="%{y} · %{customdata[1]:.0f}%<extra></extra>",
                showlegend=False,
            )
        )
        style_figure(fig, height=260, y_title=t("dc_thrown_n"))
        st.plotly_chart(fig, width="stretch", key="dsh_nade_kinds")
        st.caption(
            t(
                "dc_nade_totals", thrown=int(u["thrown"]), rounds=int(u["rounds"]),
                per_round=f"{u['per_round']:.2f}" if pd.notna(u["per_round"]) else "—",
            )
        )


def _flash_quality(t, d) -> None:
    """The flash numbers against the benchmark bands (a bullet-style note: the
    value, the grade word and where it sits between weak and excellent)."""
    u = d.data["util"]
    bench = d.bench
    rows = []
    if u["flash"]:
        rows.append(
            (
                t("col_u_efpf"),
                f"{u['per_flash']:.2f}",
                dc.bench_grade(t, bench, "enemies_per_flash", u["per_flash"]),
                u["flash"],
            )
        )
        rows.append(
            (
                t("col_u_blind"),
                f"{u['per_enemy']:.1f} s",
                dc.bench_grade(t, bench, "blind_s_per_flash", u["per_enemy"]),
                u["enemies_flashed"],
            )
        )
        rows.append(
            (
                t("dc_assist_share"),
                f"{u['assist_share']:.0f}%",
                dc.bench_grade(t, bench, "nades_per_round", u["per_round"]),
                u["flash"],
            )
        )
    if u["n"]:
        team = u["team_flashed"] / u["n"]
        rows.append(
            (
                t("col_u_tf"),
                f"{team:.1f}",
                dc.bench_grade(t, bench, "team_flashed_per_match", team),
                u["n"],
            )
        )
    if not rows:
        st.caption(t("dash_dist_empty"))
        return
    st.markdown(f"**{t('dc_flash_quality')}**", help=t("dc_flash_quality_help"))
    for label, val, grade, n in rows:
        g = f" · {t('dc_bench_tag')}: {grade}" if grade else ""
        st.metric(
            label, val, help=f"n={n}{g}" + " · " + t("dc_bench_editable"),
            border=True,
        )


def _damage(t, d) -> None:
    """HE / molly damage and the team damage (lower is better)."""
    u = d.data["util"]
    c1, c2, c3 = st.columns(3, gap="small")
    with c1:
        st.metric(
            t("col_u_he_avg"),
            f"{(u['he_dmg'] / u['he']) if u['he'] else 0:.0f}",
            help=t("ut_caption"), border=True,
        )
    with c2:
        st.metric(
            t("col_u_ud"), f"{u['util_dmg']:.0f}", help=t("ut_hint"), border=True,
        )
    with c3:
        st.metric(
            t("col_u_tud"), f"{u['team_util_dmg']:.0f}",
            help=t("dc_team_dmg_help"), border=True,
        )


def _unused(t, d) -> None:
    """The unused utility: the $ left at death, its trend and the insight."""
    u = d.data["util"]
    with st.container(border=True):
        st.markdown(f"**{t('dc_unused_util')}**", help=t("dc_unused_util_help"))
        if not u["n"] or not u["deaths_held"]:
            st.caption(t("dash_dist_empty"))
            return
        vals = []
        for _, r in u["matches"].iterrows():
            if pd.notna(r["unused_per_death"]):
                vals.append(float(r["unused_per_death"]))
        st.metric(
            t("dc_unused_per_death"),
            f"{u['unused_per_death']:.0f}$",
            help=t("dc_unused_per_death_help") + " · "
            + dc.bench_grade(t, d.bench, "unused_value_per_death", u["unused_per_death"]),
            border=True,
        )
        if vals:
            fig = dc.hist_figure(
                t, vals, "$", float(np.median(vals)),
                float(np.percentile(vals, 25)), float(np.percentile(vals, 75)),
            )
            style_figure(fig, height=240, x_title="$", y_title=t("dc_deaths_n"))
            st.plotly_chart(fig, width="stretch", key="dsh_unused")
        st.caption(
            t(
                "dc_unused_insight", v=f"{u['unused_per_death']:.0f}",
                n=int(u["deaths_held"]),
            )
        )


def _scatter(t, d) -> None:
    """The quantity x quality scatter: one point per match, the quadrant walls
    on MY medians, the quadrant names in the corners."""
    u = d.data["util"]
    matches = u["matches"]
    if not len(matches) or matches["per_round"].isna().all():
        return
    with st.container(border=True):
        st.markdown(f"**{t('dc_qty_quality')}**", help=t("dc_qty_quality_help"))
        x_med = float(matches["per_round"].median())
        y_med = float(matches["per_flash"].median())
        fig = dc.scatter_quadrants(
            t, matches, "per_round", "per_flash", x_med, y_med,
            t("dc_per_round"), t("col_u_efpf"),
            (
                t("dc_q_both"), t("dc_q_quality_only"),
                t("dc_q_neither"), t("dc_q_quantity_only"),
            ),
            hover="map",
        )
        st.plotly_chart(fig, width="stretch", key="dsh_util_scatter")
        st.caption(t("dc_scatter_note", x=f"{x_med:.2f}", y=f"{y_med:.2f}"))


def render(d) -> None:
    """Draw the Utility tab."""
    t = d.t
    _scores(t, d)
    u = d.data["util"]
    if not u["n"]:
        return
    c1, c2 = st.columns(2, gap="small")
    with c1:
        _quantity(t, d)
    with c2:
        _flash_quality(t, d)
    _damage(t, d)
    _unused(t, d)
    _scatter(t, d)
