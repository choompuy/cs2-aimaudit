"""The Dashboard's Progress tab: the trend of a picked metric (rolling median +
the IQR band), the got-better / got-worse table over every metric (windows:
last 10/20 vs the same before, 7/30/90 days), the goals (a target value, a
progress bar and a trend-based ETA), the personal records, the activity
calendar and the sessions (per-day grouping, the match-in-session index)."""

from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
from ui.charts import PAL, style_figure
from ui.format import map_name
from views import dash_common as dc


@st.fragment
def _trend_card(t, d) -> None:
    """The picked metric's trend: points, the rolling median, the IQR band."""
    mids = list(agg.METRICS)
    with st.container(border=True):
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
        st.plotly_chart(
            dc.trend_figure(t, tr, mid, win, iqr=True), width="stretch",
            key="dsh_prog_trend",
        )


def _windows(t, d) -> None:
    """The better / worse table: every metric over the last window against the
    same window before it (10 / 20 matches, 7 / 30 / 90 days)."""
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
            good = (delta > 0) if spec["best"] == "high" else (delta < 0)
            low = len(cur) < agg.MIN_WINDOW_MATCHES or len(prev) < agg.MIN_WINDOW_MATCHES
            rows["dlabel"].append(f"{t(spec['label'])} · {t(wlabel)}")
            rows["dcur"].append(float(c))
            rows["dprev"].append(float(p))
            rows["ddelta"].append(float(delta))
            rows["arrow"].append("▲" if good else "▼")
            rows["dsort"].append(abs(delta))
            rows["low_raw"].append("low" if low else "")
    if not rows["dlabel"]:
        st.caption(t("dash_trend_empty"))
        return
    order = np.argsort([-x for x in rows["dsort"]])
    rows = {k: [v[i] for i in order] for k, v in rows.items()}
    schema.table("dash_progress", rows, key="dsh_prog_tbl")
    st.caption(t("dc_prog_note", n=agg.MIN_WINDOW_MATCHES))


def _goals(t, d) -> None:
    """The goals: pick a metric and a target; the bar shows how far; a steady
    trend estimates the matches to go (only when the trend is consistent)."""
    v = d.v
    if not len(v.matches):
        return
    mids = list(agg.METRICS)
    with st.container(border=True):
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
        # how far along: the progress between the window's start and the target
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
        # the ETA: a steady straight trend over the last 5+ matches
        eta_txt = ""
        if len(vals) >= 5:
            k = min(len(vals), 10)
            tail = vals[-k:]
            x = np.arange(k, dtype=float)
            slope = float(np.polyfit(x, tail, 1)[0]) if k > 1 else 0.0
            # a steady trend: every step in the same general direction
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
    """The personal records of the view: the best (lowest) aim error, the best
    on-head %, flash assists, kills and the longest win streak - each with its
    date and map."""
    recs = d.more["records"]
    if not recs:
        return
    m = d.v.matches
    extra: list[tuple[str, str]] = []
    if len(m) and m["aim_err"].notna().any():
        i = m["aim_err"].idxmin()
        extra.append(
            (t("m_err"), f"{m.loc[i, 'aim_err']:.1f}° · {map_name(m.loc[i, 'map'])}")
        )
    with st.container(border=True):
        st.markdown(f"**:material/emoji_events: {t('dash_records')}**")
        for r in recs:
            val = {
                "rating": "{:.2f}", "kills": "{:.0f}", "adr": "{:.0f}",
                "kast": "{:.0f}%", "hs_pct": "{:.0f}%", "win_streak": "{:.0f}",
            }[r["id"]].format(r["value"])
            where = ""
            if r["map"] is not None:
                when = pd.to_datetime(r["played_at"]).strftime("%d.%m.%y")
                where = f" · {map_name(r['map']) or r['map']} · {when}"
            st.markdown(f"{t('dash_rec_' + r['id'])}: **{val}**{where}")
        for label, val in extra:
            st.markdown(f"{label}: **{val}**")


def _calendar(t, d) -> None:
    """The activity calendar: the matches per day as a colour grid (weeks x
    weekday), the last 12 weeks."""
    m = d.v.matches
    if not len(m):
        return
    import pandas as pd

    days = pd.to_datetime(m["played_at"]).dt.date
    counts = days.value_counts().sort_index()
    last = days.max()
    start = last - timedelta(days=7 * 12)
    weeks = {}
    for day, n in counts.items():
        if day < start:
            continue
        wk = (day - start).days // 7
        weeks.setdefault(wk, {})[day.weekday()] = int(n)
    if not weeks:
        return
    with st.container(border=True):
        st.markdown(f"**:material/calendar_month: {t('dc_calendar')}**")
        fig = go.Figure()
        maxn = max(max(v.values()) for v in weeks.values())
        for wk, bywd in weeks.items():
            for wd, n in bywd.items():
                fig.add_trace(
                    go.Scatter(
                        x=[wk], y=[wd], mode="markers",
                        marker=dict(
                            size=10 + 14 * n / maxn,
                            color=PAL["you"], opacity=0.35 + 0.65 * n / maxn,
                        ),
                        hovertemplate=f"{n}<extra></extra>",
                        showlegend=False,
                    )
                )
        fig.update_xaxes(title_text=t("dc_weeks_ago"), dtick=1)
        fig.update_yaxes(
            title_text="", tickvals=list(range(7)),
            ticktext=[t(f"dc_wd_{i}") for i in range(7)], dtick=1,
        )
        style_figure(fig, height=240)
        st.plotly_chart(fig, width="stretch", key="dsh_calendar")


def _sessions(t, d) -> None:
    """The sessions: the matches grouped by day, the picked metric by its index
    in the session (fatigue) and by the hour of the day."""
    v = d.v
    m = v.matches
    if len(m) < 3:
        return
    mids = list(agg.METRICS)
    mid = st.session_state.get("dsh_sess_metric", "rating")
    if mid not in mids:
        mid = mids[0]
    st.selectbox(
        t("dash_trend_metric"), mids,
        format_func=lambda mm: t(agg.METRICS[mm]["label"]),
        index=mids.index(mid), key="dsh_sess_metric",
        label_visibility="collapsed", persist_state="session", width=220,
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
    c1, c2 = st.columns(2, gap="small")
    with c1:
        with st.container(border=True):
            st.markdown(f"**{t('dc_sess_index')}**", help=t("dc_sess_index_help"))
            g = frame[frame["metric"].notna()].groupby("in_session")["metric"]
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=list(g.groups.keys()), y=list(g.mean()),
                    mode="lines+markers", line=dict(color=PAL["you"]),
                    error_y=dict(type="data", symmetric=False,
                                 array=list(g.std() / np.sqrt(g.size())),
                                 arrayminus=list(g.std() / np.sqrt(g.size()))),
                    customdata=list(g.size()),
                    hovertemplate="%{x}. " + t("dc_match_in_session")
                    + ": %{y:.2f} (n=%{customdata})<extra></extra>",
                    showlegend=False,
                )
            )
            style_figure(fig, height=250, x_title=t("dc_match_in_session"),
                         y_title=t(spec["label"]))
            st.plotly_chart(fig, width="stretch", key="dsh_sess_idx")
    with c2:
        with st.container(border=True):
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
                style_figure(fig, height=250, x_title="h", y_title=t(spec["label"]))
                st.plotly_chart(fig, width="stretch", key="dsh_sess_hour")


def render(d) -> None:
    """Draw the Progress tab."""
    t = d.t
    _trend_card(t, d)
    _windows(t, d)
    _goals(t, d)
    _records(t, d)
    _calendar(t, d)
    _sessions(t, d)
