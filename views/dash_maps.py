"""The Dashboard's Maps tab: the per-map cards (win rate with its interval, K/D,
ADR, the CT/T round-win bars, best / worst highlighted), the map comparison
scatter, the side x map table and the detailed radar with layers (kills /
deaths / opening duels) from the duel start positions the cache keeps."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import theme
from ui.charts import PAL
from ui.format import map_name
from views import dash_common as dc

# the radar's interaction config (the single-match Map page's own)
_MAP_CONFIG = {
    "scrollZoom": True,
    "doubleClick": "reset",
    "displaylogo": False,
    "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d", "toImage"],
}


def _cards(t, d) -> None:
    """The per-map cards: matches, WR + interval, K/D, ADR, the two side bars."""
    from core.model import wilson_ci

    rows = dc.per_map_cards(t, d.v, d.s)
    if not len(rows):
        st.caption(t("dash_empty_tab"))
        return
    best = rows.loc[rows["kd"].idxmax()] if rows["kd"].notna().any() else None
    worst = rows.loc[rows["kd"].idxmin()] if rows["kd"].notna().any() else None
    n = len(rows)
    with st.grid(3, gap="small", min_column_width=240):
        for _, r in rows.iterrows():
            lo, hi = wilson_ci(r["won"], r["n"]) if r["n"] else (np.nan, np.nan)
            tag = ""
            if best is not None and worst is not None and n > 1:
                if r["map"] == best["map"]:
                    tag = f" · :green-badge[:material/arrow_upward: {t('dash_best')}]"
                elif r["map"] == worst["map"]:
                    tag = f" :red-badge[:material/arrow_downward: {t('dash_worst')}]"
            with st.container(border=True):
                st.markdown(f"**{map_name(r['map']) or r['map']}**{tag}")
                st.caption(
                    t("dash_w_matches", n=int(r["n"])) + " · "
                    + (t("dc_wr_ci", v=f"{r['win_rate']:.0f}%", lo=lo, hi=hi)
                       if pd.notna(r["win_rate"]) else "—")
                )
                c1, c2 = st.columns(2)
                with c1:
                    st.metric("K/D", f"{r['kd']:.2f}" if pd.notna(r["kd"]) else "—",
                              border=True)
                with c2:
                    st.metric("ADR", f"{r['adr']:.0f}" if pd.notna(r["adr"]) else "—",
                              border=True)
                _side_bar(t, r)


def _side_bar(t, r) -> None:
    """The CT / T round-win pair as one small two-colour bar."""
    ct = r["ct_round_win"] if pd.notna(r["ct_round_win"]) else 0.0
    tt = r["t_round_win"] if pd.notna(r["t_round_win"]) else 0.0
    fig = go.Figure()
    import theme

    fig.add_bar(y=["CT"], x=[ct], orientation="h", showlegend=False,
                marker_color=theme.tok("side-ct"),
                hovertemplate="CT %{x:.0f}%<extra></extra>")
    fig.add_bar(y=["T"], x=[tt], orientation="h", showlegend=False,
                marker_color=theme.tok("side-t"),
                hovertemplate="T %{x:.0f}%<extra></extra>")
    fig.update_xaxes(range=[0, 100], visible=False)
    fig.update_yaxes(visible=False)
    fig.update_layout(height=52, margin=dict(t=2, b=2, l=2, r=2), bargap=0.55)
    st.plotly_chart(fig, width="stretch", key=f"dsh_map_bar_{r['map']}",
                    config={"displayModeBar": False})


def _compare(t, d) -> None:
    """The map comparison: WR x ADR scatter, the point size = matches."""
    rows = dc.per_map_cards(t, d.v, d.s)
    if not len(rows) or len(rows) < 2:
        return
    with st.container(border=True):
        st.markdown(f"**{t('dc_map_compare')}**", help=t("dc_map_compare_help"))
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=rows["win_rate"], y=rows["adr"],
                mode="markers+text",
                marker=dict(size=14 + rows["n"], color=PAL["you"],
                            line=dict(width=1.5, color=theme.tok("bg-app"))),
                text=[map_name(m) or m for m in rows["map"]],
                textposition="top center",
                customdata=list(zip(rows["map"], rows["n"], strict=True)),
                hovertemplate="%{customdata[0]}: WR %{x:.0f}% · ADR %{y:.0f} · n=%{customdata[1]}<extra></extra>",
                showlegend=False,
            )
        )
        from ui.charts import style_figure

        style_figure(fig, height=300, x_title=t("dash_win_rate"), y_title="ADR")
        st.plotly_chart(fig, width="stretch", key="dsh_map_compare")


def _detail(t, d) -> None:
    """The detailed radar of one picked map: my duel-start positions, the kills
    green and the deaths red, the opening duels ringed, with side / layer
    switches (a fragment: a switch redraws only the radar)."""
    dd = d.v.duels
    maps = sorted({m for m in d.v.matches["map"] if m})
    if not len(dd) or not maps or "kx" not in dd.columns:
        st.caption(t("dc_no_positions"))
        return
    _detail_frag(t, d, maps)


@st.fragment
def _detail_frag(t, d, maps) -> None:
    dd = d.v.duels
    with st.container(border=True):
        st.markdown(f"**:material/map: {t('dc_radar_detail')}**", help=t("dc_radar_help"))
        c1, c2, c3 = st.columns([2, 2, 2], vertical_alignment="center")
        with c1:
            st.selectbox(
                t("dash_maps"), maps,
                format_func=lambda m: map_name(m) or m,
                key="dsh_map_pick",
                label_visibility="collapsed",
                persist_state="session",
            )
        with c2:
            st.segmented_control(
                t("map_show"), ["both", "kills", "deaths"],
                format_func=lambda v: t(f"map_show_{v}"),
                key="dsh_map_show", label_visibility="collapsed",
                persist_state="session", required=True,
            )
        with c3:
            st.toggle(
                t("dc_only_openings"), value=False, key="dsh_map_openings",
                persist_state="session",
            )
        mp = st.session_state.get("dsh_map_pick")
        if mp not in maps:
            mp = maps[0]
        show = st.session_state.get("dsh_map_show", "both")
        only_open = bool(st.session_state.get("dsh_map_openings", False))
        pts = dd[dd["map"] == mp].copy()
        if only_open and "op" in pts.columns:
            pts = pts[pts["op"].fillna(False).astype(bool)]
        pts = pts[pts["kx"].notna() & pts["ky"].notna()]
        if not len(pts):
            st.caption(t("dc_no_positions"))
            return
        import core
        import mapview

        radar = core.load_radar(str(mp))
        hover = [
            f"{map_name(str(mp))} · {t('col_round')} {int(r['r'])}<br>"
            f"{r['w'].title()} → {str(r.get('ow') or r['w']).title()}<br>"
            f"{t('col_distance')}: {r['d']:.0f} u"
            f" · {t('col_result')}: {t('res_kill' if r['res'] == 'kill' else 'res_death')}"
            + (f" · {t('dash_type_opening')}" if bool(r.get("op")) else "")
            for _, r in pts.iterrows()
        ]
        frame = pd.DataFrame(
            {
                "my_x": pts["kx"].to_numpy(),
                "my_y": pts["ky"].to_numpy(),
                "my_z": np.full(len(pts), np.nan),
                "opp_x": pts["vx"].to_numpy() if "vx" in pts.columns else np.nan,
                "opp_y": pts["vy"].to_numpy() if "vy" in pts.columns else np.nan,
                "opp_z": np.full(len(pts), np.nan),
                "result": pts["res"].to_numpy(),
                "hover": hover,
            }
        )
        fig = mapview.build_figure(
            frame, radar, show=show if show in ("both", "kills", "deaths") else "both",
            labels={
                "my_kill": t("map_leg_my_kill"),
                "victim": t("map_leg_victim"),
                "my_death": t("map_leg_my_death"),
                "killer": t("map_leg_killer"),
            },
            colors={"kill": PAL["good"], "death": PAL["bad"],
                    "outline": theme.tok("bg-app")},
        )
        from ui.charts import style_figure

        style_figure(fig, height=640, margin=dict(t=48, r=10, l=10, b=10), legend_y=1.08)
        fig.update_layout(dragmode="pan", uirevision=f"dshmap-{mp}")
        st.plotly_chart(fig, width="stretch", config=_MAP_CONFIG)
        st.caption(
            t(
                "dc_radar_counts", k=int((pts["res"] == "kill").sum()),
                d=int((pts["res"] == "death").sum()),
            )
            + " · " + t("map_howto")
        )


def render(d) -> None:
    """Draw the Maps tab."""
    t = d.t
    _cards(t, d)
    _compare(t, d)
    _detail(t, d)
