"""The Dashboard's Impact page: the opening duels by side AND map in ONE
forest card (n per row, small n dimmed), the trade funnel on ONE base with
its title, the isolation at death, the KAST components K/A/S/T as one
100% bar, the clutches and multi-kill rounds in one row, the event timing (kill blue /
death red) and the auto-detected role."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
import ui.layout as ul
from ui import fmt as ufmt
from ui import schema
from ui.charts import PAL, alpha
from ui.fmt import map_display
from views import dash_common as dc


def _openings(t, d) -> None:
    """The opening duels: one forest card, the side rows and the map rows
 together - a dot with its Wilson interval, n on the right, small n
 dimmed (a 100% on 4 duels never looks like a verdict)."""
    dd = d.v.duels
    with ul.card():
        st.markdown(f"**{t('m_open')}**", help=t("m_open_help"))
        if not len(dd):
            st.caption(t("dash_dist_empty"))
            return
        op = dd[dd["op"].fillna(False).astype(bool)]
        rows = []
        for side in ("CT", "T"):
            part = op[op["s"] == side] if "s" in op.columns else op.iloc[:0]
            k = int((part["res"] == "kill").sum()) if len(part) else 0
            rows.append(
                {"label": side, "n": len(part), "wins": k,
                 "wr": 100.0 * k / len(part) if len(part) else np.nan,
                 "note": " · " + t("dash_low_tag") if 0 < len(part) < agg.MIN_N_DUELS else ""}
            )
        for map_, g in op.groupby("map"):
            k = int((g["res"] == "kill").sum())
            rows.append(
                {"label": map_display(str(map_)) or str(map_), "n": len(g), "wins": k,
                 "wr": 100.0 * k / len(g),
                 "note": " · " + t("dash_low_tag") if 0 < len(g) < agg.MIN_N_DUELS else ""}
            )
        if not rows:
            st.caption(t("dash_dist_empty"))
            return
        fig = dc.forest_figure(t, rows)
        dc.render_chart(fig, "dsh_open_side", height=36 * len(rows) + 90)
        dc.card_footer(
            t("dc_open_delta", k=int((op["res"] == "kill").sum()),
              d=int((op["res"] == "death").sum()), n=len(op)),
            t("dc_forest_note", n=agg.MIN_N_DUELS),
        )


def _trade_funnel(t, d) -> None:
    """The trade funnel on ONE base: the deaths the isolation data
 covers -> those inside the trade zone -> the avenged ones. The base is
 named, the steps labelled with numerator AND base, and the card has its
 title."""
    fn = d.data["funnel"]
    with ul.card():
        st.markdown(f"**{t('dc_trade_funnel')}**", help=t("dc_funnel_help"))
        if not fn["base"]:
            st.caption(t("dash_dist_empty"))
            return
        from ui.charts import funnel_compact

        fig = funnel_compact(
            [
                (t("dc_fn_base", n=fn["base"]), fn["base"]),
                (t("dc_fn_in_zone", n=fn["in_zone"]), fn["in_zone"]),
                (t("dc_fn_avenged", n=fn["avenged"]), fn["avenged"]),
            ],
            height=210,
        )
        dc.render_chart(fig, "dsh_funnel")
        dc.card_footer(
            t("dc_funnel_base_note", base=fn["base"], total=fn["deaths_total"]),
            t("dc_funnel_zone_note", k=fn["in_zone"], n=fn["base"],
              v=ufmt.fmt_pct(100.0 * fn["in_zone"] / fn["base"], 0)),
            t("dc_funnel_avenged_note", k=fn["avenged"], n=fn["base"],
              v=ufmt.fmt_pct(fn["avenged_pct"], 0)),
        )


def _isolation(t, d) -> None:
    """4.4: the distance to the nearest living teammate at death + the
 trade-zone share + how the traded rate changes with it. One '%' sign, not
 two (the template owns the sign, the caller passes the number)."""
    iso = d.data["iso"]
    with ul.card():
        st.markdown(f"**{t('dc_isolation')}**", help=t("dc_isolation_help"))
        if not iso["n"]:
            st.caption(t("dash_dist_empty"))
            return
        fig = dc.hist_figure(
            t, iso["values"], " u", iso["med"],
            float(np.percentile(iso["values"], 25)),
            float(np.percentile(iso["values"], 75)),
            vlines=[(agg.ISO_ZONE, "left")], height=230,
        )
        fig.update_xaxes(title_text="u")
        fig.update_yaxes(title_text=t("dc_deaths_n"))
        dc.render_chart(fig, "dsh_iso", height=230)
        parts = [t("dc_iso_med", v=iso["med"], m=iso["med"] / 52.5)]
        if pd.notna(iso["in_zone_pct"]):
            parts.append(t("dc_iso_zone", v=iso["in_zone_pct"], n=iso["in_zone"]))
        if pd.notna(iso["traded_in_zone"]):
            parts.append(
                t("dc_iso_traded", zone=ufmt.fmt_pct(iso["traded_in_zone"], 0),
                  alone=ufmt.fmt_pct(iso["traded_alone"], 0)
                  if pd.notna(iso["traded_alone"]) else "—")
            )
        dc.card_footer(*parts)
        if pd.notna(iso["open_wr_near"]) or pd.notna(iso["open_wr_far"]):
            st.caption(
                t("dc_iso_open", near=ufmt.fmt_pct(iso["open_wr_near"], 0),
                  far=ufmt.fmt_pct(iso["open_wr_far"], 0))
            )


def _kast_split(t, d) -> None:
    """The KAST components K/A/S/T as ONE horizontal 100% bar of the round
 shares (a round can hold several, so the four can pass the KAST% itself)."""
    ks = d.data["kast"]
    with ul.card():
        st.markdown(f"**{t('dash_kast')}**", help=t("dash_kast_help"))
        if not ks["rounds"]:
            st.caption(t("dash_dist_empty"))
            return
        fig = dc.share100_figure(
            t,
            [
                {
                    "name": f"{t('dc_kast_k')} {ks['k']}",
                    "values": [100.0 * ks["k"] / ks["rounds"]],
                    "n": [ks["k"]],
                    "color": PAL["kill"],
                },
                {
                    "name": f"{t('dc_kast_a')} {ks['a']}",
                    "values": [100.0 * ks["a"] / ks["rounds"]],
                    "n": [ks["a"]],
                    "color": theme_tok("chart-2"),
                },
                {
                    "name": f"{t('dc_kast_s')} {ks['s']}",
                    "values": [100.0 * ks["s"] / ks["rounds"]],
                    "n": [ks["s"]],
                    "color": theme_tok("chart-4"),
                },
                {
                    "name": f"{t('dc_kast_t')} {ks['t']}",
                    "values": [100.0 * ks["t"] / ks["rounds"]],
                    "n": [ks["t"]],
                    "color": theme_tok("chart-5"),
                },
            ],
            rows=[t("dc_kast_bar")],
            height=170,
        )
        dc.render_chart(fig, "dsh_kast")
        st.metric(
            t("dash_kast"), dc.fmt("kast", d.s["cur"].get("kast")),
            border=True,
        )
        dc.card_footer(t("dc_kast_overlap", rounds=ks["rounds"]))


def theme_tok(name: str) -> str:
    import theme

    try:
        return theme.tok(name)
    except Exception:  # noqa: BLE001
        return theme.tok("context")


def _clutches_mk(t, d) -> None:
    """The clutches table (1v1..1v5) and the multi-kill rounds distribution in
 one grid row."""
    rows = d.more["clutch"]
    mk = d.more["mk"]
    with ul.grid(2):
        with ul.card():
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
                dc.card_footer(
                    t("dash_clutch_total", won=won, att=att,
                      pct=100.0 * won / att)
                )
        with ul.card():
            st.markdown(f"**{t('dash_mk')}**", help=t("dash_mk_help"))
            if not mk["rounds"]:
                st.caption(t("dash_trend_empty"))
                return
            fig = go.Figure()
            fig.add_trace(
                go.Bar(
                    x=list(range(0, 6)),
                    y=[mk["rounds"] - sum(x for _, x in mk["k"].items())]
                    + [mk["k"][k] for k in range(1, 6)],
                    marker_color=PAL["neutral"],
                    hovertemplate="%{x}K: %{y}<extra></extra>",
                    showlegend=False,
                )
            )
            fig.update_xaxes(title_text=t("dash_mk"), dtick=1)
            fig.update_yaxes(title_text=t("dc_rounds_n"))
            dc.render_chart(fig, "dsh_mk", height=240)
            dc.card_footer(t("dash_mk_rounds", n=mk["rounds"]))


def _timing(t, d) -> None:
    """4.7: the kills / deaths by round second (kill blue, death red - the
 same colours as everywhere) and the share of deaths after the plant."""
    tm = d.data["timing"]
    with ul.card():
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
                marker_color=PAL["kill"],
                hovertemplate="%{x:.0f} s: %{y}<extra></extra>",
            )
        )
        fig.add_trace(
            go.Bar(
                x=centers, y=tm["deaths"], name=t("res_death"),
                marker_color=PAL["death"],
                hovertemplate="%{x:.0f} s: %{y}<extra></extra>",
            )
        )
        fig.update_layout(barmode="group")
        fig.update_xaxes(title_text=t("col_round_sec"))
        fig.update_yaxes(title_text=t("dash_dist_y"))
        dc.render_chart(fig, "dsh_timing", height=250)
        if pd.notna(tm["after_bomb_pct"]):
            dc.card_footer(t("dc_after_bomb", v=tm["after_bomb_pct"],
                             n=tm["deaths_n"]))


def _role(t, d) -> None:
    """4.11: the auto-detected role with its 'why' - a description, not a
 verdict."""
    role = d.data.get("role")
    if not role:
        return
    with ul.card():
        st.markdown(f"**:material/badge: {t('dc_role')}**", help=t("dc_role_help"))
        st.markdown(f"**{t(f'dc_role_{role}')}**")
        st.caption(t(f"dc_role_{role}_why"))


def render(d) -> None:
    """Draw the Impact page."""
    t = d.t
    _openings(t, d)
    with ul.grid(3, 340):
        _trade_funnel(t, d)
        _isolation(t, d)
        _kast_split(t, d)
    _clutches_mk(t, d)
    _timing(t, d)
    _role(t, d)
