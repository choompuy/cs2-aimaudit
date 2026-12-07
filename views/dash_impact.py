"""The Dashboard's Impact tab: the opening duels (attempts / wins / WR by side
and map with intervals), the trade funnel, the isolation at death (4.4), the
KAST split (K/A/S/T), the clutches, the multi-kill rounds, the event timing
(4.7) and the auto-detected role."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
from ui.charts import PAL, style_figure
from views import dash_common as dc


def _openings(t, d) -> None:
    """The opening duels by side with Wilson intervals + by map."""
    dd = d.v.duels
    with st.container(border=True):
        st.markdown(f"**{t('m_open')}**", help=t("m_open_help"))
        if not len(dd):
            st.caption(t("dash_dist_empty"))
            return
        op = dd[dd["op"].fillna(False).astype(bool)]
        rows = []
        for side in ("CT", "T"):
            part = op[op["s"] == side] if "s" in op.columns else op.iloc[:0]
            k = int((part["res"] == "kill").sum()) if len(part) else 0
            rows.append({"first": side, "n": len(part), "wins": k,
                         "wr": 100.0 * k / len(part) if len(part) else np.nan})
        fig = dc.bar_ci_figure(t, rows, x_key="first")
        st.plotly_chart(fig, width="stretch", key="dsh_open_side")
        # per map
        rows = []
        for map_, g in op.groupby("map"):
            k = int((g["res"] == "kill").sum())
            rows.append(
                {"first": str(map_), "n": len(g), "wins": k,
                 "wr": 100.0 * k / len(g)}
            )
        if len(rows) > 1:
            fig = dc.bar_ci_figure(t, rows, x_key="first")
            style_figure(fig, height=280, y_title="%")
            st.plotly_chart(fig, width="stretch", key="dsh_open_map")
        st.caption(
            t(
                "dc_open_delta", k=int((op["res"] == "kill").sum()),
                d=int((op["res"] == "death").sum()), n=len(op),
            )
        )


def _trade_funnel(t, d) -> None:
    """The trade funnel: deaths -> deaths with a teammate close -> avenged ones."""
    s = d.s
    iso = d.data["iso"]
    m = d.v.matches
    deaths = int(s["deaths"])
    traded = int(agg._sum(m, "traded_deaths"))
    in_zone = iso["in_zone"] if iso["n"] else 0
    known = iso["n"] if iso["n"] else deaths
    rows = [
        ("dc_fn_deaths", deaths),
        ("dc_fn_in_zone", in_zone),
        ("dc_fn_avenged", traded),
    ]
    fig = go.Figure(
        go.Funnel(
            y=[t(k) for k, _ in rows],
            x=[v for _, v in rows],
            texttemplate="%{value}",
            marker=dict(color=[PAL["ctx"], PAL["you"], PAL["good"]]),
            hovertemplate="%{y}: %{value}<extra></extra>",
        )
    )
    style_figure(fig, height=260)
    st.plotly_chart(fig, width="stretch", key="dsh_funnel")
    st.caption(t("dc_funnel_note", known=known, n=deaths))


def _isolation(t, d) -> None:
    """4.4: the distance to the nearest living teammate at death + the trade-zone
    share + how the traded rate changes with it."""
    iso = d.data["iso"]
    with st.container(border=True):
        st.markdown(f"**{t('dc_isolation')}**", help=t("dc_isolation_help"))
        if not iso["n"]:
            st.caption(t("dash_dist_empty"))
            return
        fig = dc.hist_figure(
            t, iso["values"], " u", iso["med"],
            float(np.percentile(iso["values"], 25)),
            float(np.percentile(iso["values"], 75)),
            vlines=[(agg.ISO_ZONE, "left")],
        )
        style_figure(fig, height=250, x_title="u", y_title=t("dc_deaths_n"))
        st.plotly_chart(fig, width="stretch", key="dsh_iso")
        parts = [t("dc_iso_med", v=f"{iso['med']:.0f}",
                   m=f"{iso['med'] / 52.5:.0f}")]
        if pd.notna(iso["in_zone_pct"]):
            parts.append(t("dc_iso_zone", v=f"{iso['in_zone_pct']:.0f}%", n=iso["in_zone"]))
        if pd.notna(iso["traded_in_zone"]):
            parts.append(t("dc_iso_traded", zone=f"{iso['traded_in_zone']:.0f}%",
                           alone=f"{iso['traded_alone']:.0f}%" if pd.notna(iso["traded_alone"]) else "—"))
        st.caption(" · ".join(parts))
        if pd.notna(iso["open_wr_near"]) or pd.notna(iso["open_wr_far"]):
            st.caption(
                t(
                    "dc_iso_open", near=f"{iso['open_wr_near']:.0f}%",
                    far=f"{iso['open_wr_far']:.0f}%",
                )
            )


def _kast_split(t, d) -> None:
    """The KAST components K/A/S/T as one stacked bar (a round can hold
    several, so they need not sum to the KAST%)."""
    ks = d.data["kast"]
    with st.container(border=True):
        st.markdown(f"**{t('dash_kast')}**", help=t("dash_kast_help"))
        if not ks["rounds"]:
            st.caption(t("dash_dist_empty"))
            return
        fig = dc.stacked_figure(
            t,
            [t("dc_kast_bar")],
            [
                [100.0 * ks["k"] / ks["rounds"]],
                [100.0 * ks["a"] / ks["rounds"]],
                [100.0 * ks["s"] / ks["rounds"]],
                [100.0 * ks["t"] / ks["rounds"]],
            ],
            [t("dc_kast_k"), t("dc_kast_a"), t("dc_kast_s"), t("dc_kast_t")],
            "%",
        )
        st.plotly_chart(fig, width="stretch", key="dsh_kast")
        st.caption(t("dc_kast_overlap", rounds=ks["rounds"]))


def _clutches_mk(t, d) -> None:
    """The clutches table (1v1..1v5) + the multi-kill rounds distribution."""
    from ui import schema

    rows = d.more["clutch"]
    mk = d.more["mk"]
    c1, c2 = st.columns([2, 3], gap="small")
    with c1:
        with st.container(border=True):
            st.markdown(f"**{t('dash_clutches')}**", help=t("dash_clutches_help"))
            att, won = int(rows["att"].sum()), int(rows["won"].sum())
            if not att:
                st.caption(t("dash_clutch_none"))
            else:
                schema.table(
                    "dash_clutch",
                    {
                        "dlabel": [f"1v{x}" for x in rows["x"]],
                        "cwa": [
                            f"{int(w)} / {int(a)}"
                            for w, a in zip(rows["won"], rows["att"], strict=True)
                        ],
                        "catt": [float(x) for x in rows["att"]],
                        "cpct": [None if pd.isna(x) else float(x) for x in rows["pct"]],
                    },
                    key="dsh_tbl_clutch",
                )
                st.caption(
                    t("dash_clutch_total", won=won, att=att, pct=f"{100.0 * won / att:.0f}")
                )
    with c2:
        with st.container(border=True):
            st.markdown(f"**{t('dash_mk')}**", help=t("dash_mk_help"))
            if not mk["rounds"]:
                st.caption(t("dash_trend_empty"))
            else:
                fig = go.Figure()
                fig.add_trace(
                    go.Bar(
                        x=list(range(0, 6)),
                        y=[mk["rounds"] - sum(x for _, x in mk["k"].items())]
                        + [mk["k"][k] for k in range(1, 6)],
                        marker_color=PAL["you"],
                        hovertemplate="%{x}K: %{y}<extra></extra>",
                        showlegend=False,
                    )
                )
                style_figure(fig, height=260, x_title=t("dash_mk"), y_title=t("dc_rounds_n"))
                st.plotly_chart(fig, width="stretch", key="dsh_mk")
                st.caption(t("dash_mk_rounds", n=mk["rounds"]))


def _timing(t, d) -> None:
    """4.7: the kills / deaths by round second + the share of deaths after the
    bomb plant."""
    tm = d.data["timing"]
    with st.container(border=True):
        st.markdown(f"**{t('dc_timing')}**", help=t("dc_timing_help"))
        if not tm["kills"] and not tm["deaths"]:
            st.caption(t("dash_dist_empty"))
            return
        fig = go.Figure()
        bins = tm.get("bins") or list(range(0, 125, 5))
        centers = [(a + b) / 2 for a, b in zip(bins[:-1], bins[1:], strict=False)]
        fig.add_trace(
            go.Bar(
                x=centers, y=tm["kills"], name=t("res_kill"),
                marker_color=PAL["good"],
                hovertemplate="%{x:.0f} s: %{y}<extra></extra>",
            )
        )
        fig.add_trace(
            go.Bar(
                x=centers, y=tm["deaths"], name=t("res_death"),
                marker_color=PAL["bad"],
                hovertemplate="%{x:.0f} s: %{y}<extra></extra>",
            )
        )
        fig.update_layout(barmode="group")
        style_figure(fig, height=280, x_title=t("col_round_sec"), y_title=t("dash_dist_y"))
        st.plotly_chart(fig, width="stretch", key="dsh_timing")
        if pd.notna(tm["after_bomb_pct"]):
            st.caption(t("dc_after_bomb", v=f"{tm['after_bomb_pct']:.0f}%",
                         n=tm["deaths_n"]))


def _role(t, d) -> None:
    """4.11: the auto-detected role with its 'why' - a description, not a
    verdict."""
    role = d.data.get("role")
    if not role:
        return
    with st.container(border=True):
        st.markdown(f"**:material/badge: {t('dc_role')}**", help=t("dc_role_help"))
        st.markdown(f"**{t(f'dc_role_{role}')}**")
        st.caption(t(f"dc_role_{role}_why"))


def render(d) -> None:
    """Draw the Impact tab."""
    t = d.t
    _openings(t, d)
    _trade_funnel(t, d)
    _isolation(t, d)
    _kast_split(t, d)
    _clutches_mk(t, d)
    _timing(t, d)
    _role(t, d)
