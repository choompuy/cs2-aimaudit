"""The Dashboard's Movement tab: the counter-strafe share, the moving shots, the
speed-at-first-shot numbers, the accuracy-vs-speed curve with the 80 u/s line,
the standing-vs-moving win rate, the risky share with its validation and the
fired-while-flashed / slowed discipline."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
from ui.charts import PAL, style_figure
from views import dash_common as dc


def _tiles(t, d) -> None:
    cur = d.s["cur"]
    sp = d.sparks
    c1, c2, c3 = st.columns(3, gap="small")
    with c1:
        dc.tile(t, "cs_pct", cur.get("cs_pct"), spark=sp.get("cs_pct"),
                bench_key="cs_pct", bench=d.bench)
    with c2:
        stopped = int(agg._sum(d.v.matches, "still_shots"))
        all_known = int(agg._sum(d.v.matches, "speed_shots"))
        st.metric(
            t("dc_stopped_shots"),
            f"{stopped} / {all_known}",
            help=t("dash_cs_pct_help"),
            border=True,
        )
    with c3:
        st.metric(
            t("dc_duel_speed"),
            f"{cur.get('duration'):.2f} s"
            if pd.notna(cur.get("duration")) else "—",
            help=t("m_speed_help"),
            border=True,
        )


def _speed_curve(t, d) -> None:
    """4.6: the first-shot accuracy by speed bin, with the 80 u/s counter-strafe
    line - a step there means the threshold works for YOU."""
    sa = d.data["speed_acc"]
    with st.container(border=True):
        st.markdown(f"**{t('dc_acc_by_speed')}**", help=t("dc_acc_by_speed_help"))
        if not len(sa) or not sa["n"].sum():
            st.caption(t("dash_dist_empty"))
            return
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                x=sa["lo"], y=sa["acc"], mode="lines+markers",
                line=dict(color=PAL["you"], width=2),
                customdata=list(zip(sa["n"], sa["wr"], strict=True)),
                hovertemplate=(
                    "%{y:.0f}% " + t("dc_first_shots_acc")
                    + " · WR %{customdata[1]:.0f}% (n=%{customdata[0]})<extra></extra>"
                ),
                name=t("m_first_acc"),
            )
        )
        fig.add_vline(
            x=agg.CS_SPEED, line=dict(color=PAL["bad"], dash="dash", width=1.5),
        )
        fig.add_annotation(
            x=agg.CS_SPEED, y=100, text=f"{agg.CS_SPEED:.0f} u/s",
            showarrow=False, yanchor="top", font=dict(size=10, color=PAL["bad"]),
        )
        style_figure(fig, height=300, x_title="u/s", y_title="%")
        st.plotly_chart(fig, width="stretch", key="dsh_speed_acc")
        st.caption(
            " · ".join(
                f"{int(r['lo'])}–{int(r['lo']) + 50 if r['bin'] == 0 else int(sa['lo'].iloc[i + 1]) if i + 1 < len(sa) else '∞'} u/s: "
                f"{r['acc']:.0f}% (n={int(r['n'])})"
                for i, r in sa.iterrows() if r["n"]
            )
        )


def _standing_vs_moving(t, d) -> None:
    """4.2b: the win rate standing against moving + the accuracy / error split."""
    cw = d.data["cond"]
    (sn, sk, swr), (mn, mk, mwr) = cw["standing"], cw["moving"]
    from core.model import wilson_ci

    c1, c2 = st.columns(2, gap="small")
    with c1:
        lo, hi = wilson_ci(sk, sn) if sn else (float("nan"),) * 2
        st.metric(
            t("dc_wr_standing"), dc.wilson_note(t, sk, sn, swr) if sn else "—",
            help=t("dc_wr_standing_help"), border=True,
        )
    with c2:
        lo, hi = wilson_ci(mk, mn) if mn else (float("nan"),) * 2
        st.metric(
            t("dc_wr_moving"), dc.wilson_note(t, mk, mn, mwr) if mn else "—",
            help=t("dc_wr_moving_help"), border=True,
        )
    if sn and mn and pd.notna(swr) and pd.notna(mwr):
        st.caption(t("dc_stop_cost", pp=swr - mwr, swr=swr, mwr=mwr, n=sn + mn))


def _risky_block(t, d) -> None:
    """The risky share + the validation: if risky first shots do not miss more
    (mid range), the heuristic itself gets the warning, not the player."""
    rv = d.data["risky_val"]
    from core.dashagg import risky_pct

    share = risky_pct(d.v)
    c1, c2 = st.columns(2, gap="small")
    with c1:
        st.metric(
            t("m_risky"),
            f"{share:.1f}%" if pd.notna(share) else "—",
            help=t("m_risky_help") + " " + t("dc_heuristic_note"),
            border=True,
        )
    with c2:
        (rn, ra), (sn, sa) = rv["risky"], rv["safe"]
        st.metric(
            t("dc_risky_val"),
            (
                f"{t('lbl_hit')}: {ra:.0f}% vs {sa:.0f}%"
                if pd.notna(ra) and pd.notna(sa) else "—"
            ),
            help=t("dc_risky_val_help"),
            border=True,
        )
    if rv["validates"] is False:
        st.warning(t("dc_risky_weak", rn=rn, sn=sn), icon=":material/science:")
    elif rv["validates"] is True:
        st.caption(t("dc_risky_ok", rn=rn, ra=ra, sa=sa))


def _discipline_block(t, d) -> None:
    """The shots fired flashed / slowed: wasted bullets."""
    m = d.v.matches
    fk = int(agg._sum(m, "fl_known"))
    fn = int(agg._sum(m, "fl_shots"))
    sk = int(agg._sum(m, "sl_known"))
    sn = int(agg._sum(m, "sl_shots"))
    c1, c2 = st.columns(2, gap="small")
    with c1:
        st.metric(
            t("dc_flashed_shots"),
            f"{fn} / {fk}" if fk else "—",
            help=t("tip_flashed"),
            border=True,
        )
    with c2:
        st.metric(
            t("dc_slowed_shots"),
            f"{sn} / {sk}" if sk else "—",
            help=t("tip_slowed"),
            border=True,
        )
    dd = d.v.duels
    if len(dd) and "fl" in dd.columns:
        fl = dd["fl"].dropna()
        sl = dd["sl"].dropna()
        if len(fl):
            st.caption(
                t("dc_duel_flashed", n=int(fl.sum()), k=len(fl))
                + (" · " + t("dc_duel_slowed", n=int(sl.sum()), k=len(sl)) if len(sl) else "")
            )


def _velocity_score(t, d) -> None:
    """The velocity-control score (Refrag-style): the full points come from the
    still shots, an active counter-strafe earns back what a late stop loses."""
    stops = {}
    for one in d.v.matches.get("stops", []):
        if isinstance(one, dict):
            for k, v in one.items():
                stops[k] = stops.get(k, 0) + int(v or 0)
    still = int(agg._sum(d.v.matches, "still_shots"))
    known = int(agg._sum(d.v.matches, "speed_shots"))
    if not known:
        return
    stopped = stops.get("stopped", 0)
    counter = stops.get("counter", 0)
    moving = stops.get("moving", 0)
    full = 100.0 * still / known
    active = 100.0 * counter / stopped if stopped else float("nan")
    st.metric(
        t("dc_velocity"),
        f"{full:.0f}",
        help=t("dc_velocity_help"),
        border=True,
    )
    st.caption(
        t(
            "dc_velocity_split", still=still, known=known, counter=counter,
            stopped=stopped, moving=moving,
            active=f"{active:.0f}%" if pd.notna(active) else "—",
        )
    )


def render(d) -> None:
    """Draw the Movement tab."""
    t = d.t
    _tiles(t, d)
    _speed_curve(t, d)
    _standing_vs_moving(t, d)
    _risky_block(t, d)
    _discipline_block(t, d)
    _velocity_score(t, d)
