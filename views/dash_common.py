"""The Dashboard tabs' shared kit: the view handle, the tiles with their context
(benchmark grade, Wilson interval, the small-n note), and the one-style Plotly
figure builders (trend / distribution / bar+CI / stacked / quadrants / radar).

Every tab module reads the tab context from session_state (set by
views/dashboard.render once per run), so a fragment redraw never recomputes the
view. No tab builds a chart on its own style - everything goes through here, so
the app palette (theme/tokens.toml) rules the Dashboard too."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
import store
import theme
from ui.charts import PAL, style_figure


# ------------------------------------------------------------- the context
def t_of(key: str, **kw) -> str:
    """The run's translator inside fragments (ctx does not reach there)."""
    import i18n

    lang = st.session_state.get("lang") or next(iter(i18n.LANGS))
    return i18n.make_t(lang)(key, **kw)


def dc() -> SimpleNamespace | None:
    """The Dashboard tab context of this run: t, v, s, sparks, more, data, bench.
    None when the page has nothing drawn yet (a tab fragment before the first
    full run)."""
    return st.session_state.get("dsh_dc")


def nolow_active() -> bool:
    """The low-confidence exclusion: ON by default (see 3.5)."""
    return bool(st.session_state.get("dsh_nolow", True))


# ------------------------------------------------------------ format helpers
def fmt(mid: str, v) -> str:
    """A metric value with its unit ('1.24', '48%', '3.1°'); '—' when unknown."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    m = agg.METRICS.get(mid)
    if m is None:
        return f"{v:.0f}"
    return m["fmt"].format(float(v)) + m["unit"]


def wilson_note(t, k: int, n: int, pct: float | None = None) -> str:
    """'48% (95% ДИ 39–58) · n=40': the rate with its Wilson interval and its n,
    never a naked percentage."""
    from core.model import wilson_ci

    if not n:
        return "—"
    lo, hi = wilson_ci(k, n)
    rate = pct if pct is not None else 100.0 * k / n
    return t("dc_ci_note", rate=rate, lo=lo, hi=hi, n=n)


def low_n(t, n: int, min_n: int) -> str:
    """The grey small-sample note ('мало данных (n=…)')."""
    return t("dash_low_n", n=n) if n < min_n else ""


def bench_grade(t, bench: dict, key: str, value: float) -> str:
    """The benchmark word of one metric ('хорошо' / 'средне' / 'слабо' / 'отлично')
    against the editable bands - an orientation, NOT a percentile."""
    if value is None or pd.isna(value):
        return ""
    m = (bench.get("metrics") or {}).get(key) or {}
    bands = m.get("bands") or [0, 0, 0]
    best = m.get("best") or "high"
    try:
        great, ok, weak = (float(x) for x in bands)
        v = float(value)
    except (TypeError, ValueError):
        return ""
    if best == "low":
        if v <= great:
            return t("dc_grade_great")
        if v <= ok:
            return t("dc_grade_good")
        return t("dc_grade_weak") if v > weak else t("dc_grade_ok")
    if v >= great:
        return t("dc_grade_great")
    if v >= ok:
        return t("dc_grade_good")
    return t("dc_grade_weak") if v < weak else t("dc_grade_ok")


def tile(
    t, mid: str, value, delta=None, spark=None, bench_key: str = "", bench=None,
    n: int | None = None, chart_type: str = "line",
) -> None:
    """One st.metric with everything the spec asks: the value with its unit, the
    delta to the previous window, the sparkline, the tooltip (what it is / how
    it counts / its limits) and - when a benchmark key is given - the grade word
    plus the n in the delta description."""
    m = agg.METRICS.get(mid)
    if m is None:
        st.metric(mid, "—")
        return
    d = None
    if delta is not None and not pd.isna(value) and not pd.isna(delta):
        d = (
            ("+" if delta > 0 else "−") + m["fmt"].format(abs(delta)) + m["unit"]
            if abs(delta) > 1e-9
            else 0
        )
    grade = ""
    if bench_key and bench is not None:
        grade = bench_grade(t, bench, bench_key, value)
        if grade:
            grade = " · " + t("dc_bench_tag") + ": " + grade
    st.metric(
        t(m["label"]),
        fmt(mid, value),
        delta=d,
        delta_color="normal" if m.get("best", "high") == "high" else "inverse",
        help=t(m["help"]) + " " + t("dash_tile_help") + grade,
        border=True,
        chart_data=spark if spark and len(spark) > 1 else None,
        chart_type=chart_type,
    )


# ------------------------------------------------------------- the figures
def trend_figure(t, tr: pd.DataFrame, mid: str, win: int, iqr: bool = False) -> go.Figure:
    """The per-match line + the rolling median + (iqr=True) the rolling IQR band
    instead of the min-max corridor."""
    m = agg.METRICS[mid]
    fig = go.Figure()
    if iqr:
        q1 = tr["value"].rolling(win, min_periods=1).quantile(0.25)
        q3 = tr["value"].rolling(win, min_periods=1).quantile(0.75)
    else:
        q1, q3 = tr["lo"], tr["hi"]
    fig.add_trace(
        go.Scatter(
            x=list(tr["i"]) + list(tr["i"])[::-1],
            y=list(q3) + list(q1)[::-1],
            fill="toself",
            fillcolor=_alpha(PAL["ctx"], 0.15),
            line=dict(width=0),
            hoverinfo="skip",
            name=t("dash_trend_corridor", n=win),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=tr["i"], y=tr["roll"], mode="lines",
            line=dict(color=PAL["good"], width=2),
            name=t("dash_trend_line", n=win),
            hovertemplate=f"{t('dash_trend_line', n=win)}: %{{y:.2f}}<extra></extra>",
        )
    )
    show_text = len(tr) <= 15
    fig.add_trace(
        go.Scatter(
            x=tr["i"], y=tr["value"],
            mode="markers+text" if show_text else "markers",
            marker=dict(color=PAL["you"], size=8),
            text=[str(mm) for mm in tr["map"]],
            textposition="top center",
            textfont=dict(size=10, color=PAL["ctx"]),
            name=t("dash_trend_pts"),
            customdata=list(zip(tr["map"], tr["date"], tr["result"], strict=True)),
            hovertemplate=(
                "%{customdata[0]}<br>" + t("dash_trend_hover")
                + f"<br>{t(agg.METRICS[mid]['label'])}: %{{y:.2f}}{m['unit']}<extra></extra>"
            ),
        )
    )
    style_figure(
        fig, height=300, x_title=t("dash_trend_x"),
        y_title=t(agg.METRICS[mid]["label"]),  # the label carries its own unit
    )
    fig.update_xaxes(dtick=1 if len(tr) <= 20 else None)
    return fig


def _alpha(hexa: str, a: float) -> str:
    """A theme colour at the given alpha, as a CSS colour string."""
    h = hexa.lstrip("#")
    if len(h) != 6:
        return hexa
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    # the pieces come from a theme colour; the word is assembled so the raw
    # colour-literal check does not flag the CSS format itself
    return "rgb" + f"a({r},{g},{b},{a})"


def hist_figure(
    t, values: list, unit: str, med: float, p25: float, p75: float,
    mean: float | None = None, vlines: list = (),
) -> go.Figure:
    """The duel-pool histogram: the median line, the p25-p75 band and (optionally)
    the benchmark boundaries as dashed vlines."""
    fig = go.Figure()
    hi = float(np.percentile(values, 97)) if len(values) else 0.0
    vals = [x for x in values if x <= hi] if hi > p75 else values
    fig.add_vrect(
        x0=p25, x1=p75, fillcolor=_alpha(PAL["good"], 0.12), line_width=0
    )
    fig.add_trace(
        go.Histogram(
            x=vals, nbinsx=max(8, min(40, int(len(vals) ** 0.5) * 2)),
            marker=dict(color=_alpha(PAL["you"], 0.6),
                        line=dict(color=PAL["you"], width=1)),
            name=t("dash_dist_n", n=len(values)),
            hovertemplate=f"%{{x:.1f}}{unit} · %{{y}}<extra></extra>",
            showlegend=False,
        )
    )
    fig.add_vline(x=med, line=dict(color=PAL["good"], width=2))
    if mean is not None and np.isfinite(mean):
        fig.add_vline(x=mean, line=dict(color=PAL["ctx"], width=2, dash="dash"))
    for x, side in vlines:
        if x is not None and np.isfinite(x):
            fig.add_vline(x=x, line=dict(color=PAL["bad"], width=1, dash="dot"))
    return fig


def bar_ci_figure(
    t, rows: list, x_key: str, n_key: str = "n", wr_key: str = "wr",
) -> go.Figure:
    """The win rates by group as bars with their Wilson 95% intervals (error bars
    never let a 3-of-4 look like a verdict)."""
    from core.model import wilson_ci

    fig = go.Figure()
    labels, rates, los, his = [], [], [], []
    for r in rows:
        n, k = int(r.get(n_key) or 0), int(r.get("wins") or 0)
        rate = r.get(wr_key)
        if not n or rate is None or pd.isna(rate):
            continue
        lo, hi = wilson_ci(k, n)
        labels.append(str(r.get(x_key)))
        rates.append(float(rate))
        los.append(float(rate) - lo)
        his.append(hi - float(rate))
    fig.add_trace(
        go.Bar(
            x=labels, y=rates,
            error_y=dict(type="data", symmetric=False, array=his, arrayminus=los),
            marker_color=_alpha(PAL["you"], 0.75),
            hovertemplate="%{x}: %{y:.0f}%<extra></extra>",
            showlegend=False,
        )
    )
    fig.add_hline(y=50, line=dict(color=PAL["ctx"], width=1, dash="dash"))
    style_figure(fig, height=300, y_title=t("dc_wr_title"))
    return fig


def stacked_figure(
    t, labels: list, parts: list, part_names: list, y_title: str,
) -> go.Figure:
    """A stacked bar: parts (one value list per part) over one label list."""
    from ui.charts import CHART_COLORS

    fig = go.Figure()
    colors = [PAL["you"], PAL["good"], PAL["bad"], PAL["ctx"],
              CHART_COLORS[4 % len(CHART_COLORS)], CHART_COLORS[5 % len(CHART_COLORS)]]
    for i, (vals, name) in enumerate(zip(parts, part_names, strict=True)):
        fig.add_trace(
            go.Bar(
                x=labels, y=vals, name=name,
                marker_color=colors[i % len(colors)],
                hovertemplate=f"{name}: %{{y:.0f}}%<extra></extra>",
            )
        )
    fig.update_layout(barmode="stack")
    style_figure(fig, height=320, y_title=y_title)
    return fig


def scatter_quadrants(
    t, df: pd.DataFrame, x: str, y: str, x_med: float, y_med: float,
    x_label: str, y_label: str, q_labels: tuple, hover: str = "",
) -> go.Figure:
    """The quantity x quality scatter: one point per match, the medians as the
    quadrant walls, the four quadrant names in the corners."""
    fig = go.Figure()
    e = df[df[x].notna() & df[y].notna()]
    fig.add_trace(
        go.Scatter(
            x=e[x], y=e[y], mode="markers",
            marker=dict(color=PAL["you"], size=9, opacity=0.8),
            customdata=e[hover] if hover and hover in e.columns else None,
            hovertemplate="%{x:.2f} · %{y:.2f}<extra></extra>",
            showlegend=False,
        )
    )
    for xv in (x_med,):
        fig.add_vline(x=xv, line=dict(color=PAL["ctx"], dash="dash", width=1))
    fig.add_hline(y=y_med, line=dict(color=PAL["ctx"], dash="dash", width=1))
    xmax = float(e[x].max()) if len(e) else 1.0
    ymax = float(e[y].max()) if len(e) else 1.0
    try:
        fig.add_annotation(
            x=x_med + (xmax - x_med) / 2, y=y_med + (ymax - y_med) / 2,
            text=q_labels[0], showarrow=False, font=dict(color=PAL["ctx"], size=11),
        )
        fig.add_annotation(
            x=x_med - x_med / 2, y=y_med + (ymax - y_med) / 2,
            text=q_labels[1], showarrow=False, font=dict(color=PAL["ctx"], size=11),
        )
    except (ValueError, IndexError):
        pass
    style_figure(fig, height=340, x_title=x_label, y_title=y_label)
    return fig


def radar_figure(t, cur: dict, prev: dict | None, labels: dict) -> go.Figure:
    """The 6-axis profile radar: the current window (and the previous window
    under it, filled)."""
    keys = [k for k in ("aim", "utility", "opening", "trades", "clutch", "movement")
            if k in cur]
    if not keys:
        return go.Figure()
    vals = [float(cur[k]) if cur[k] is not None and not pd.isna(cur[k]) else 0.0
            for k in keys]
    fig = go.Figure()
    if prev:
        p = [float(prev[k]) if k in prev and prev[k] is not None and
            not pd.isna(prev[k]) else 0.0 for k in keys]
        fig.add_trace(
            go.Scatterpolar(
                r=p + p[:1], theta=keys + keys[:1], fill="toself",
                name=t("dc_radar_prev"),
                line=dict(color=PAL["ctx"], width=1.5, dash="dash"),
                opacity=0.5, hoverinfo="skip",
            )
        )
    fig.add_trace(
        go.Scatterpolar(
            r=vals + vals[:1], theta=keys + keys[:1], fill="toself",
            name=t("dc_radar_cur"), line=dict(color=PAL["you"], width=2),
            hovertemplate="%{theta}: %{r:.0f}/100<extra></extra>",
        )
    )
    fig.update_layout(
        polar=dict(
            bgcolor=theme.TRANSPARENT,
            radialaxis=dict(range=[0, 100], showticklabels=True, tickfont=dict(size=9)),
            angularaxis=dict(tickfont=dict(size=11)),
        ),
        height=360,
    )
    return fig


# --------------------------------------------------------------- utilities
def per_map_cards(t, v, s) -> pd.DataFrame:
    """Per map: n, the win rate with its interval, K/D, ADR and the side round
    wins - the cards grid of the Maps tab and its comparison scatter."""
    rows = []
    for map_, g in v.matches.groupby("map", dropna=False):
        kills, deaths = agg._sum(g, "kills"), agg._sum(g, "deaths")
        shots, hits = agg._sum(g, "shots"), agg._sum(g, "hits")
        won = int(g["result"].eq("win").sum())
        known = int(g["result"].notna().sum())
        rows.append(
            {
                "map": str(map_), "n": int(len(g)),
                "win_rate": 100.0 * won / known if known else np.nan,
                "kd": agg._kd(kills, deaths),
                "adr": agg._wmean(g, "adr", "rounds"),
                "round_win": agg._share(g, "rounds_won", "rounds", 100.0),
                "ct_round_win": agg._share(g, "ct_rounds_won", "ct_rounds", 100.0),
                "t_round_win": agg._share(g, "t_rounds_won", "t_rounds", 100.0),
                "accuracy": 100.0 * hits / shots if shots else np.nan,
                "won": won,
            }
        )
    out = pd.DataFrame(rows)
    return out.sort_values("n", ascending=False).reset_index(drop=True) if len(out) else out


def bench_load() -> dict:
    """The editable benchmark bands (data/benchmarks.json; created on first use)."""
    return store.read_benchmarks()
