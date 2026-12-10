"""The Dashboard's Progress page: the trend of a picked metric (rolling median +
the IQR band), the got-better / got-worse table over every metric (windows:
last 10/20 vs the same before, 7/30/90 days - the arrow shows the DIRECTION of
the change and the sign of the delta stays consistent with it), the
goals, the personal records as a grid, the activity calendar as a dense
heatmap over the REAL date span and the sessions (per-day grouping, the
match-in-session index on an integer axis)."""

from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
import theme
import ui.layout as ul
from ui import cards as ucards
from ui import fmt as ufmt
from ui.charts import PAL, alpha
from ui.fmt import map_display
from views import dash_common as dc


@st.fragment
def _trend_card(t, d) -> None:
    """The picked metric's trend: points, the rolling median, the IQR band -
 the map names only in the tooltip, the legend off the data."""
    mids = list(agg.METRICS)
    with ul.card():
        with st.container(horizontal=True, gap="small", vertical_alignment="center"):
            st.markdown(f"**{t('dash_trend')}**", width="content")
            st.space("stretch")
            st.selectbox(
                t("dash_trend_metric"), mids,
                format_func=lambda m: t(agg.METRICS[m]["label"]),
                index=mids.index("rating") if "rating" in mids else 0,
                key="dsh_trend_metric",
                label_visibility="collapsed", persist_state="session", width=220,
            )
            st.selectbox(
                t("dash_trend_window"), (3, 5, 10, 20), index=1,
                format_func=lambda w: t("dash_w_matches", n=w),
                key="dsh_trend_window", label_visibility="collapsed",
                persist_state="session", width=150,
            )
        mid = st.session_state.get("dsh_trend_metric", "rating")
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
            dc.trend_figure(t, tr, mid, win, iqr=True), "dsh_prog_trend",
        )


def _windows(t, d) -> None:
    """The better / worse table: every metric over the last window against the
 same window before it (10 / 20 matches, 7 / 30 / 90 days). The arrow is
 the DIRECTION of the change; whether that is good or bad the metric's own
 direction says (- no more ▼ next to a +13.00)."""
    v = d.v
    m = v.matches
    if len(m) < 2 * agg.MIN_WINDOW_MATCHES:
        st.caption(t("dc_prog_few", n=agg.MIN_WINDOW_MATCHES))
        return
    days = pd.to_datetime(m["played_at"]).dt.date
    windows = [
        ("dc_w_last10", m.iloc[-10:], m.iloc[-20:-10]),
        ("dc_w_last20", m.iloc[-20:], m.iloc[-40:-20]),
    ]
    for label, lo_hi in (("dc_w_7d", 7), ("dc_w_30d", 30), ("dc_w_90d", 90)):
        today = days.iloc[-1]
        cur = m[(days > today - timedelta(days=lo_hi)) & (days <= today)]
        before = m[(days > today - timedelta(days=lo_hi * 2)) & (days <= today - timedelta(days=lo_hi))]
        if len(cur) and len(before):
            windows.append((label, cur, before))
    from ui import schema

    rows = {"dlabel": [], "dcur": [], "dprev": [], "ddelta": [], "arrow": [],
            "dsort": [], "low_raw": []}
    for wlabel, cur, prev in windows:
        if len(cur) < agg.MIN_WINDOW_MATCHES or len(prev) < 1:
            continue
        for mid in agg.METRICS:
            spec = agg.METRICS[mid]
            c = agg.metric_value(cur, v.duels, mid)
            p = agg.metric_value(prev, v.duels, mid)
            if pd.isna(c) or pd.isna(p):
                continue
            delta = float(c) - float(p)
            if abs(delta) < 1e-9:
                continue
            low = len(cur) < agg.MIN_WINDOW_MATCHES or len(prev) < agg.MIN_WINDOW_MATCHES
            rows["dlabel"].append(f"{t(spec['label'])} · {t(wlabel)}")
            rows["dcur"].append(float(c))
            rows["dprev"].append(float(p))
            rows["ddelta"].append(float(delta))
            rows["arrow"].append("▲" if delta > 0 else "▼")
            rows["dsort"].append(abs(delta))
            rows["low_raw"].append("low" if low else "")
    if not rows["dlabel"]:
        st.caption(t("dash_trend_empty"))
        return
    order = np.argsort([-x for x in rows["dsort"]])
    rows = {k: [v[i] for i in order] for k, v in rows.items()}
    schema.table("dash_progress", rows, key="dsh_prog_tbl")
    st.caption(t("dc_prog_note", n=agg.MIN_WINDOW_MATCHES) + " " + t("dc_arrow_note"))


def _goals(t, d) -> None:
    """The goals: pick a metric and a target; the bar shows how far; a steady
 trend estimates the matches to go (only when the trend is consistent)."""
    v = d.v
    if not len(v.matches):
        return
    mids = list(agg.METRICS)
    with ul.card():
        st.markdown(f"**:material/flag: {t('dc_goals')}**", help=t("dc_goals_help"))
        c1, c2 = st.columns([2, 1])
        with c1:
            st.selectbox(
                t("dash_trend_metric"), mids,
                format_func=lambda m: t(agg.METRICS[m]["label"]),
                key="dsh_goal_metric", label_visibility="collapsed",
                persist_state="session",
            )
        mid = st.session_state.get("dsh_goal_metric", mids[0])
        cur = d.s["cur"].get(mid)
        if cur is None or pd.isna(cur):
            st.caption(t("dash_trend_empty"))
            return
        spec = agg.METRICS[mid]
        fmt = spec["fmt"]
        with c2:
            st.number_input(
                t("dc_goal_target"), value=None, format="%.2f",
                key=f"dsh_goal_val_{mid}", help=t("dc_goal_target_help"),
            )
        target = st.session_state.get(f"dsh_goal_val_{mid}")
        if target is None:
            st.caption(t("dc_goal_pick", cur=fmt.format(float(cur)) + spec["unit"]))
            return
        tr = agg.trend(v, mid, 1)
        vals = tr["value"].dropna().to_numpy()
        lo = float(vals.min()) if len(vals) else 0.0
        hi = float(vals.max()) if len(vals) else 1.0
        best = spec["best"] == "high"
        span_lo, span_hi = (lo, max(float(target), hi)) if best else (min(lo, float(target)), hi)
        span = abs(span_hi - span_lo) or 1.0
        prog = (
            (float(cur) - span_lo) / span if best else (span_hi - float(cur)) / span
        )
        prog = min(1.0, max(0.0, prog))
        st.progress(
            prog,
            text=t("dc_goal_progress", cur=fmt.format(float(cur)) + spec["unit"],
                   target=fmt.format(float(target)) + spec["unit"]),
        )
        eta_txt = ""
        if len(vals) >= 5:
            k = min(len(vals), 10)
            tail = vals[-k:]
            x = np.arange(k, dtype=float)
            slope = float(np.polyfit(x, tail, 1)[0]) if k > 1 else 0.0
            steps = np.diff(tail)
            steady = (
                (slope > 1e-9 and (steps > -1e-9).mean() >= 0.6)
                if best
                else (slope < -1e-9 and (steps < 1e-9).mean() >= 0.6)
            )
            if steady:
                left = (float(target) - float(cur)) / slope
                if 0 < left <= 200:
                    eta_txt = " " + t("dc_goal_eta", n=int(np.ceil(left)))
            elif abs(slope) <= 1e-9:
                eta_txt = " " + t("dc_goal_flat")
        st.caption(
            t("dc_goal_dir", best=t("dc_goal_high") if best else t("dc_goal_low"))
            + eta_txt
        )


def _records(t, d) -> None:
    """The personal records as a compact grid of cards (value, map, date)."""
    recs = d.more["records"]
    if not recs:
        return
    m = d.v.matches
    extra = []
    if len(m) and m["aim_err"].notna().any():
        i = m["aim_err"].idxmin()
        extra.append(
            (t("m_err"),
             f"{ufmt.fmt_deg(m.loc[i, 'aim_err'])} · {map_display(m.loc[i, 'map']) or m.loc[i, 'map']}")
        )
    rows = []
    for r in recs:
        val = {
            "rating": "{:.2f}", "kills": "{:.0f}", "adr": "{:.0f}",
            "kast": "{:.0f}%", "hs_pct": "{:.0f}%", "win_streak": "{:.0f}",
        }[r["id"]].format(r["value"])
        where = ""
        if r["map"] is not None:
            when = pd.to_datetime(r["played_at"]).strftime("%d.%m.%y")
            where = f"{map_display(r['map']) or r['map']} · {when}"
        rows.append(
            {"label": t("dash_rec_" + r["id"]), "value_str": val, "unit": "",
             "spark": [], "note": where or "—"}
        )
    for label, val in extra:
        rows.append({"label": label, "value_str": val, "unit": "",
                     "spark": [], "note": "—"})
    with ul.card():
        st.markdown(f"**:material/emoji_events: {t('dash_records')}**")
        ucards.kpi_grid(rows)


def _calendar(t, d) -> None:
    """The activity calendar: a dense GitHub-style heatmap over the real date
 span of the view."""
    m = d.v.matches
    if not len(m):
        return
    days = pd.to_datetime(m["played_at"]).dt.date
    counts = days.value_counts().sort_index()
    first = min(counts.index)
    last = max(counts.index)
    start = first - timedelta(days=first.weekday())
    end = last
    n_weeks = (end - start).days // 7 + 1
    grid = np.zeros((7, n_weeks))
    for day, n in counts.items():
        if day < start or day > end:
            continue
        wk = (day - start).days // 7
        grid[day.weekday()][wk] = n
    maxn = grid.max() or 1
    fig = go.Figure(
        go.Heatmap(
            z=grid,
            x=[(start + timedelta(days=7 * w)).strftime("%d.%m") for w in range(n_weeks)],
            y=[t(f"dc_wd_{i}") for i in range(7)],
            xgap=2, ygap=2,
            colorscale=[
                [0.0, alpha(theme.tok("surface-3"), 0.9)],
                [1.0, theme.tok("accent")],
            ],
            zmin=0, zmax=maxn,
            showscale=False,
            hovertemplate="%{y} %{x}: %{z}<extra></extra>",
        )
    )
    fig.update_yaxes(autorange="reversed", automargin=True)
    fig.update_xaxes(showticklabels=min(n_weeks, 8) >= 1, tickmode="auto",
                     nticks=min(n_weeks, 8))
    with ul.card():
        st.markdown(f"**:material/calendar_month: {t('dc_calendar')}**")
        from ui.charts import style_figure

        style_figure(fig, height=190, legend=False, font=11)
        fig.update_layout(margin=dict(t=6, r=8, l=8, b=6))
        st.plotly_chart(fig, width="stretch", key="dsh_calendar",
                        config={"displayModeBar": False, "displaylogo": False})
        st.caption(t("dc_calendar_note", days=len(counts),
                     most=ufmt.fmt_int(maxn)))


def _sessions(t, d) -> None:
    """The sessions: the matches grouped by day, the picked metric by its
 index in the session (fatigue) and by the hour of the day - two charts in
 ONE grid row, the x axes on integer ticks ."""
    v = d.v
    m = v.matches
    if len(m) < 3:
        return
    mids = list(agg.METRICS)
    with ul.grid(2):
        with ul.card():
            with st.container(horizontal=True, gap="small",
                               vertical_alignment="center"):
                st.markdown(f"**{t('dc_sessions')}**", width="content")
                st.space("stretch")
                mid = st.session_state.get("dsh_sess_metric", "rating")
                if mid not in mids:
                    mid = mids[0]
                st.selectbox(
                    t("dash_trend_metric"), mids,
                    format_func=lambda mm: t(agg.METRICS[mm]["label"]),
                    index=mids.index(mid), key="dsh_sess_metric",
                    label_visibility="collapsed", persist_state="session", width=200,
                )
            spec = agg.METRICS[mid]
            frame = pd.DataFrame(
                {
                    "date": pd.to_datetime(m["played_at"]).dt.date,
                    "time": pd.to_datetime(m["played_at"]),
                }
            )
            frame["metric"] = agg.trend(v, mid, 1)["value"].to_numpy()
            frame["hour"] = frame["time"].dt.hour + frame["time"].dt.minute / 60.0
            frame["in_session"] = frame.groupby("date").cumcount() + 1
            g = frame[frame["metric"].notna()].groupby("in_session")["metric"]
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=list(g.groups.keys()), y=list(g.mean()),
                    mode="lines+markers", line=dict(color=PAL["you"]),
                    error_y=dict(type="data", symmetric=False,
                                 array=list(g.std() / np.sqrt(g.size())),
                                 arrayminus=list(g.std() / np.sqrt(g.size())),
                                 color=PAL["neutral"]),
                    customdata=list(g.size()),
                    hovertemplate="%{x}. " + t("dc_match_in_session")
                    + ": %{y:.2f} (n=%{customdata})<extra></extra>",
                    showlegend=False,
                )
            )
            fig.update_xaxes(title_text=t("dc_match_in_session"), dtick=1)
            fig.update_yaxes(title_text=t(spec["label"]))
            dc.render_chart(fig, "dsh_sess_idx", height=240)
        with ul.card():
            st.markdown(f"**{t('dc_time_of_day')}**", help=t("dc_time_of_day_help"))
            e = frame[frame["metric"].notna()]
            if len(e):
                fig = go.Figure()
                fig.add_trace(
                    go.Scatter(
                        x=e["hour"], y=e["metric"], mode="markers",
                        marker=dict(color=PAL["you"], size=9, opacity=0.7),
                        hovertemplate="%{x:.1f}h: %{y:.2f}<extra></extra>",
                        showlegend=False,
                    )
                )
                fig.update_xaxes(title_text=t("dc_hour"), dtick=1)
                fig.update_yaxes(title_text=t(spec["label"]))
                dc.render_chart(fig, "dsh_sess_hour", height=240)


def render(d) -> None:
    """Draw the Progress page."""
    t = d.t
    _trend_card(t, d)
    _windows(t, d)
    _goals(t, d)
    _records(t, d)
    _calendar(t, d)
    _sessions(t, d)
