"""The Movement section embedded in the Shooting analysis page: one even KPI grid (counter-strafe, stopped
shots, duel time, velocity control, risky, its check, the flashed / slowed
discipline), the first-shot accuracy by speed bin as BARS with intervals and
the 80 u/s line and the standing-vs-moving win rate with its
significance verdict (the direction of the effect AND the test, never a
blind "stop before you shoot")."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
import ui.layout as ul
from ui import cards as ucards
from ui import fmt as ufmt
from ui.charts import PAL, alpha
from views import dash_common as dc


def _tiles(t, d) -> None:
    """The one KPI grid: every tile the same height, every value with its unit
 and its counter in the note ."""
    cur = d.s["cur"]
    sp = d.sparks
    delta = d.s.get("delta") or {}
    m = d.v.matches
    stopped = int(agg._sum(m, "still_shots"))
    known = int(agg._sum(m, "speed_shots"))
    from core.dashagg import risky_pct

    share = risky_pct(d.v)
    fk = int(agg._sum(m, "fl_known"))
    fn = int(agg._sum(m, "fl_shots"))
    sk = int(agg._sum(m, "sl_known"))
    sn = int(agg._sum(m, "sl_shots"))
    rv = d.data["risky_val"]
    (rn, ra), (sn_r, sa) = rv["risky"], rv["safe"]
    ucards.kpi_grid(
        [
            dc.kpi_dict(
                t, "cs_pct", cur.get("cs_pct"), delta=delta.get("cs_pct"),
                spark=sp.get("cs_pct"), spark_dates=d.spark_dates.get("cs_pct"),
                bench_key="cs_pct", bench=d.bench,
                note=f"{stopped}/{known}",
            ),
            {
                "label": t("dc_stopped_shots"),
                "value_str": ufmt.fmt_pct(100.0 * stopped / known, 0) if known else "—",
                "unit": "",
                "note": f"{stopped} / {known}",
                "spark": [], "good_up": True, "delta": None,
                "tip": t("dash_cs_pct_help"),
            },
            {
                "label": t("dc_duel_speed"),
                "value_str": dc.fmt("duration", cur.get("duration")),
                "unit": "",
                "note": "", "spark": [], "good_up": False, "delta": None,
                "tip": t("m_speed_help"),
            },
            _velocity_dict(t, d),
            {
                "label": t("m_risky"),
                "value_str": ufmt.fmt_pct(share, 1) if pd.notna(share) else "—",
                "unit": "",
                "note": t("dc_heuristic_note"),
                "spark": [], "good_up": False, "delta": None,
                "tip": t("m_risky_help") + " " + t("dc_heuristic_note"),
            },
            {
                "label": t("dc_risky_val"),
                "value_str": (
                    f"{t('lbl_hit')}: {ufmt.fmt_pct(ra, 0)} vs {ufmt.fmt_pct(sa, 0)}"
                    if pd.notna(ra) and pd.notna(sa) else "—"
                ),
                "unit": "",
                "note": f"n={ufmt.fmt_int(rn)}+{ufmt.fmt_int(sn_r)}",
                "spark": [], "good_up": None, "delta": None,
                "tip": t("dc_risky_val_help"),
            },
            {
                "label": t("dc_flashed_shots"),
                "value_str": f"{fn} / {fk}" if fk else "—",
                "unit": "",
                "note": "", "spark": [], "good_up": False, "delta": None,
                "tip": t("tip_flashed"),
            },
            {
                "label": t("dc_slowed_shots"),
                "value_str": f"{sn} / {sk}" if sk else "—",
                "unit": "",
                "note": "", "spark": [], "good_up": False, "delta": None,
                "tip": t("tip_slowed"),
            },
        ]
    )
    if rv["validates"] is False:
        st.warning(t("dc_risky_weak", rn=rn, sn=sn_r), icon=":material/science:")
    elif rv["validates"] is True:
        st.caption(t("dc_risky_ok", rn=rn, ra=ra, sa=sa))
    dd = d.v.duels
    if len(dd) and "fl" in dd.columns:
        fl = dd["fl"].dropna()
        sl = dd["sl"].dropna()
        if len(fl):
            st.caption(
                t("dc_duel_flashed", n=int(fl.sum()), k=len(fl))
                + (" · " + t("dc_duel_slowed", n=int(sl.sum()), k=len(sl)) if len(sl) else "")
            )


def _velocity_dict(t, d) -> dict:
    """The velocity-control score (Refrag-style): full points from the still
 shots, an active counter-strafe earns back what a late stop loses."""
    stops = {}
    for one in d.v.matches.get("stops", []):
        if isinstance(one, dict):
            for k, v in one.items():
                stops[k] = stops.get(k, 0) + int(v or 0)
    still = int(agg._sum(d.v.matches, "still_shots"))
    known = int(agg._sum(d.v.matches, "speed_shots"))
    if not known:
        return {}
    stopped = stops.get("stopped", 0)
    counter = stops.get("counter", 0)
    full = 100.0 * still / known
    active = 100.0 * counter / stopped if stopped else float("nan")
    return {
        "label": t("dc_velocity"),
        "value_str": ufmt.fmt_val(full, 0),
        "unit": "",
        "note": t(
            "dc_velocity_split", still=still, known=known, counter=counter,
            stopped=stopped, moving=stops.get("moving", 0),
            active=ufmt.fmt_pct(active, 0) if pd.notna(active) else "—",
        ),
        "spark": [], "good_up": True, "delta": None,
        "tip": t("dc_velocity_help"),
    }


def _speed_curve(t, d) -> None:
    """the first-shot accuracy by speed bin as BARS with their
 Wilson intervals and n, the 80 u/s counter-strafe line vertical, the y axis
 cut to the data (never a flat 0-100 wall)."""
    sa = d.data["speed_acc"]
    with ul.card():
        st.markdown(f"**{t('dc_acc_by_speed')}**", help=t("dc_acc_by_speed_help"))
        if not len(sa) or not sa["n"].sum():
            st.caption(t("dash_dist_empty"))
            return
        from core.model import wilson_ci

        e = sa[sa["n"] > 0]
        if not len(e):
            st.caption(t("dash_dist_empty"))
            return
        bounds = [
            wilson_ci(int(r["k"]), int(r["n"]))
            for _, r in e.iterrows()
        ]
        lo = [b[0] for b in bounds]
        hi = [b[1] for b in bounds]
        ymax = max(100.0, float(np.max(hi)) * 1.1) if len(e) else 100.0
        los = [int(x) for x in e["lo"]]
        labels = [f"{a}–{b}" for a, b in zip(los, los[1:])] + [f"{los[-1]}+"]
        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                x=labels,
                y=list(e["acc"]),
                error_y=dict(
                    type="data", symmetric=False,
                    array=[max(0.0, h - a) for h, a in zip(hi, e["acc"], strict=True)],
                    arrayminus=[max(0.0, a - l) for a, l in zip(e["acc"], lo, strict=True)],
                    color=PAL["ctx"], thickness=1.5,
                ),
                marker_color=[
                    alpha(PAL["you"], 1.0 if r["n"] >= agg.MIN_N_DUELS else 0.45)
                    for _, r in e.iterrows()
                ],
                customdata=list(zip(e["n"], e["wr"], strict=True)),
                hovertemplate=(
                    "%{x} u/s: %{y:.0f}% " + t("dc_first_shots_acc")
                    + " · WR %{customdata[1]:.0f}% (n=%{customdata[0]})<extra></extra>"
                ),
                showlegend=False,
            )
        )
        cut = next((i for i, a in enumerate(los) if a >= agg.CS_SPEED), None)
        if cut:
            fig.add_vline(
                x=cut - 0.5, line=dict(color=PAL["bad"], dash="dash", width=1.5),
            )
        fig.update_yaxes(range=[0, ymax], title_text="%")
        fig.update_xaxes(title_text="u/s")
        dc.render_chart(fig, "dsh_speed_acc", height=260)
        dc.card_footer(
            f"{agg.CS_SPEED:.0f} u/s — " + t("dc_cs_line"),
            " · ".join(
                f"{int(r['lo'])}+ u/s: {ufmt.fmt_pct(r['acc'], 0)} (n={ufmt.fmt_int(r['n'])})"
                for _, r in e.iterrows()
            ),
        )


def _standing_vs_moving(t, d) -> None:
    """the win rate standing against moving as one card - two rows
 of dot + interval, then the VERDICT: significant in one direction -> the
 advice; not significant -> 'no reliable difference (n=…)', and never an
 advice that contradicts the sign."""
    cw = d.data["cond"]
    (sn, sk, swr), (mn, mk, mwr) = cw["standing"], cw["moving"]
    from core.model import share_diff_significant, wilson_ci

    with ul.card():
        st.markdown(f"**{t('dc_stop_card')}**", help=t("dc_wr_standing_help"))
        if not sn and not mn:
            st.caption(t("dash_dist_empty"))
            return
        rows = []
        if sn:
            rows.append({"label": t("dc_wr_standing"), "n": sn, "wins": sk, "wr": swr})
        if mn:
            rows.append({"label": t("dc_wr_moving"), "n": mn, "wins": mk, "wr": mwr})
        fig = dc.forest_figure(t, rows, height=36 * len(rows) + 90)
        dc.render_chart(fig, "dsh_stand_move")
        if not (sn and mn):
            dc.card_footer(t("dash_low_n", n=max(sn, mn)))
            return
        sig = share_diff_significant(sk, sn, mk, mn)
        pp = swr - mwr
        if sig is None:
            st.caption(t("dc_wr_no_data"))
        elif not sig:
            st.caption(t("dc_stop_not_sig", swr=swr, mwr=mwr, n=sn + mn))
        elif pp > 0:
            st.caption(t("dc_stop_cost", pp=pp, swr=swr, mwr=mwr, n=sn + mn))
        else:
            st.caption(t("dc_move_better", pp=-pp, swr=swr, mwr=mwr, n=sn + mn))


def render_section(d) -> None:
    """Draw movement analysis inside the Shooting page."""
    t = d.t
    _tiles(t, d)
    with ul.grid(2):
        _speed_curve(t, d)
        _standing_vs_moving(t, d)
