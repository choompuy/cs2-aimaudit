"""The Dashboard pages' shared kit: the view handle, the KPI tiles with their
context (benchmark grade, the adaptive delta, the small-n note) and the
one-style chart builders.

Every page module reads the page context from session_state (set by
views.dashboard.render once per run), so a fragment redraw never recomputes
the view. No page builds a chart on its own style - everything goes through
here (or the ui.charts helpers), so the app palette (theme/tokens.toml) rules
the Dashboard too.

The chart kinds follow the data's shape: a share of 2-3 outcomes is one
100%-stacked bar, 4+ groups are a forest (dot + Wilson interval), a
distribution is a histogram with the median line and the IQR band, two
quantities per match are a square scatter with quadrants."""

from __future__ import annotations

import html
from types import SimpleNamespace

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
import store
import theme
from ui import fmt as ufmt
from ui import grades
import ui.layout as ul
from ui.charts import (
    CHART_H,
    COMPACT,
    MAP_CONFIG,
    PAL,
    PLOTLY_CONFIG,
    alpha,
    mini_hist,
    style_figure,
)
from ui.fmt import map_display


# ------------------------------------------------------------- the context
def t_of(key: str, **kw) -> str:
    """The run's translator inside fragments (ctx does not reach there)."""
    import i18n

    lang = st.session_state.get("lang") or next(iter(i18n.LANGS))
    return i18n.make_t(lang)(key, **kw)


def dc() -> SimpleNamespace | None:
    """The Dashboard page context of this run: t, v, s, sparks, more, data, bench.
 None when the page has nothing drawn yet (a tab fragment before the first
 full run)."""
    return st.session_state.get("dsh_dc")


def lang() -> str:
    import i18n

    return st.session_state.get("lang") or next(iter(i18n.LANGS))


# ------------------------------------------------------------ format helpers
def fmt(mid: str, v) -> str:
    """A metric value with its unit ('1.24', '48%', '3.1°'); '—' when unknown."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    m = agg.METRICS.get(mid)
    if m is None:
        return ufmt.fmt_int(v)
    return m["fmt"].format(float(v)) + m["unit"]


def fmt_delta(mid: str, d) -> str:
    """A delta chip value with the metric's own unit and decimals ."""
    if d is None or (isinstance(d, float) and np.isnan(d)):
        return ""
    m = agg.METRICS.get(mid)
    if m is None:
        return ufmt.fmt_signed(d, 2)
    spec = m["fmt"].split(".")[-1].rstrip("f}%")  # '{:.1f}' -> '1'
    nd = int(spec) if spec.isdigit() else 2
    return ufmt.fmt_signed(d, nd, m["unit"])


def wilson_note(t, k: int, n: int, pct: float | None = None) -> str:
    """'48.5% (95% ДИ 39–58) · n=40': the rate with its Wilson interval and its
 n, never a naked percentage. The TEMPLATE owns the % sign and the decimals
 (the caller passes the raw number)."""
    from core.model import wilson_ci

    if not n:
        return "—"
    lo, hi = wilson_ci(k, n)
    rate = pct if pct is not None else 100.0 * k / n
    return t("dc_ci_note", rate=rate, lo=lo, hi=hi, n=n)


def bench_grade(t, bench: dict, key: str, value: float) -> str:
    """Localized label for a directional benchmark grade."""
    level = grades.classify(value, bench, key)
    return t({"great": "dc_grade_great", "good": "dc_grade_good",
              "ok": "dc_grade_ok", "weak": "dc_grade_weak"}[level]) if level else ""


def bench_of(bench: dict, key: str) -> tuple:
    m = (bench.get("metrics") or {}).get(key) or {}
    return (m.get("bands") or [0, 0, 0], m.get("best") or "high")


def grade_color(bench: dict, key: str, value) -> str | None:
    """Foreground colour for a benchmarked value; None means ungraded."""
    level = grades.classify(value, bench, key)
    return grades.color(level)[0] if level else None


def grade_badge(t, bench: dict, key: str, value) -> str:
    """Small HTML grade badge; safe for use in card footers and compact rows."""
    level = grades.classify(value, bench, key)
    if not level:
        return ""
    fg, bg = grades.color(level)
    label = t({"great": "dc_grade_great", "good": "dc_grade_good",
               "ok": "dc_grade_ok", "weak": "dc_grade_weak"}[level])
    return (f'<span class="aa-grade" style="display:inline-flex;align-items:center;width:fit-content;padding:2px 7px;border-radius:999px;font-size:10px;line-height:1.5;font-weight:650;color:{fg};background:{bg};">'
            f'{html.escape(label)}</span>')


def show_grade(t, bench: dict, key: str, value) -> None:
    """Draw the grade badge - nothing at all when there is no grade (an empty
 st.html body raises)."""
    badge = grade_badge(t, bench, key, value)
    if badge:
        st.html(badge)


def kpi_dict(
    t, mid: str, value, delta=None, spark=None, bench_key: str = "", bench=None,
    note: str = "", spark_dates: list | None = None,
) -> dict:
    """One tile of the HTML KPI grid (ui.cards.kpi_grid): the label, the value
 with its unit, the direction-only neutral delta chip, the
 sparkline with its last point marked and the small n / grade note."""
    m = agg.METRICS.get(mid)
    if m is None:
        return {}
    good_up = m.get("best", "high") == "high"
    d = fmt_delta(mid, delta)
    level = grades.classify(value, bench, bench_key) if bench_key and bench is not None else None
    grade_html = ""
    if level:
        fg, bg = grades.color(level)
        grade_label = t({"great": "dc_grade_great", "good": "dc_grade_good",
                         "ok": "dc_grade_ok", "weak": "dc_grade_weak"}[level])
        grade_html = (f'<span class="aa-grade" style="color:{fg};background:{bg};">'
                      f'{html.escape(grade_label)}</span>')
    parts = [note]
    return {
        "label": t(m["label"]),
        "value_str": fmt(mid, value),
        "unit": m["unit"],
        "delta": d or None,
        "delta_num": (
            float(delta)
            if delta is not None and not (isinstance(delta, float) and np.isnan(delta))
            else None
        ),
        # The current aggregate exposes point deltas but no uncertainty interval;
        # keep the chip neutral rather than presenting noise as a significant result.
        "delta_good": None,
        "metric_color": grades.color(level)[0] if level else theme.METRIC_COLOR.get(mid, theme.tok("primary")),
        "spark": spark or [],
        "spark_dates": spark_dates or [],
        "good_up": good_up,
        "note": " · ".join(p for p in parts if p),
        "grade_html": grade_html,
        "tip": t(m["help"]),
    }


def delta_note(t, s: dict) -> str:
    """The KPI grid's footnote: the REAL window the deltas compare - or
 the too-few-matches note. The value a tile shows is the whole view's; the
 delta is the last W matches against the W before them."""
    info = s.get("delta_info")
    if info is None:
        return t("dc_delta_few", n=s.get("n") or 0)
    return t("dc_delta_note", w=info["w"], p=info["prev_n"])


card_footer = ul.card_footer


# ------------------------------------------------------------- the figures
def render_chart(fig, key: str, *, zoom: bool = False, height: int | None = None) -> None:
    """The one st.plotly_chart call of the pages: the quiet config, the
 container width, a stable key - and never shorter than CHART_H (a
 one-row share bar, layout.meta == COMPACT, may stay short)."""
    h = height or fig.layout.height or CHART_H
    if fig.layout.meta != COMPACT:
        h = max(h, CHART_H)
    fig.update_layout(height=h)
    if fig.layout.margin.t is None:  # a figure built without style_figure
        fig.update_layout(
            margin=dict(t=36, r=12, l=8, b=8),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
                        font=dict(size=11), title_text=""),
        )
        fig.update_xaxes(automargin=True)
        fig.update_yaxes(automargin=True)
    st.plotly_chart(
        fig, width="stretch", key=key,
        config=MAP_CONFIG if zoom else PLOTLY_CONFIG,
    )


def trend_figure(t, tr: pd.DataFrame, mid: str, win: int, iqr: bool = False) -> go.Figure:
    """The per-match line + the rolling median + (iqr=True) the rolling IQR band
 instead of the min-max corridor. Map names live in the TOOLTIP only."""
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
            fillcolor=alpha(theme.METRIC_COLOR.get(mid, PAL["you"]), 0.12),
            line=dict(width=0),
            hoverinfo="skip",
            name=t("dash_trend_corridor", n=win),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=tr["i"], y=tr["roll"], mode="lines",
            line=dict(color=theme.METRIC_COLOR.get(mid, PAL["you"]), width=2),
            name=t("dash_trend_line", n=win),
            hovertemplate=f"{t('dash_trend_line', n=win)}: %{{y:.2f}}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=tr["i"], y=tr["value"],
            mode="markers",
            marker=dict(color=theme.METRIC_COLOR.get(mid, PAL["you"]), size=6),
            customdata=[
                [map_display(mm) or str(mm), dt.strftime("%d.%m %H:%M"), res or "—"]
                for mm, dt, res in zip(
                    tr["map"], tr["date"], tr["result"], strict=True
                )
            ],
            name=t("dash_trend_pts"),
            hovertemplate=(
                "%{customdata[0]} · %{customdata[1]}<br>" + t("dash_trend_hover")
                + f"<br>{t(agg.METRICS[mid]['label'])}: %{{y:.2f}}{m['unit']}"
                + "<extra></extra>"
            ),
        )
    )
    style_figure(
        fig, height=300, x_title=t("dash_trend_x"),
        y_title=t(agg.METRICS[mid]["label"]),  # the label carries its own unit
    )
    fig.update_xaxes(dtick=1 if len(tr) <= 20 else None)
    return fig


def hist_figure(
    t, values: list, unit: str, med: float, p25: float, p75: float,
    mean: float | None = None, vlines: list = (), xbins=None, height: int = 250,
) -> go.Figure:
    """The duel-pool histogram: the IQR band as the background under the bars,
 the median line with its direct label, (optionally) the benchmark bounds as
 dashed vlines."""
    fig = mini_hist(
        values, unit=unit, median=med, p25=p25, p75=p75, mean=mean,
        xbins=xbins, height=height,
    )
    for x, side in vlines:
        if x is not None and np.isfinite(x):
            fig.add_vline(x=x, line=dict(color=PAL["bad"], width=1, dash="dot"))
    return fig


def forest_figure(
    t, rows: list, base: float | None = None, base_label: str = "",
    height: int | None = None,
) -> go.Figure:
    """The win rates by group as a forest: a dot + its Wilson 95% interval per
 row (an error bar never lets a 3-of-4 look like a verdict), the base rate
 as a line, n in the hover, small-n rows dimmed ."""
    from ui.charts import forest_plot

    return forest_plot(rows, base=base, base_label=base_label, height=height)


def share100_figure(
    t, parts: list, rows: list[str] | None = None, height: int | None = None,
) -> go.Figure:
    """A 100%-stacked horizontal bar: parts [{name, values, color, n}] over
 `rows` (a share of 2-3 outcomes is one bar per row, counts in the
 labels, never a wall of thin columns)."""
    from ui.charts import share_bar

    return share_bar(parts, rows=rows, height=height)


def scatter_quadrants(
    t, df: pd.DataFrame, x: str, y: str, x_med: float, y_med: float,
    x_label: str, y_label: str, q_labels: tuple, hover: str = "",
) -> go.Figure:
    """The quantity x quality scatter: one point per match, the medians as the
 quadrant walls, the four quadrant names in the corners - square, the axes
 equal, the labels never on the points."""
    fig = go.Figure()
    e = df[df[x].notna() & df[y].notna()]
    customdata = None
    hovertemplate = "%{x:.2f} · %{y:.2f}<extra></extra>"
    if hover and "map" in e.columns and len(e):
        names = [map_display(m) or str(m) for m in e["map"]]
        if hover != "map" and hover in e.columns:
            customdata = [
                [n, v] for n, v in zip(names, e[hover], strict=True)
            ]
            hovertemplate = (
                "%{customdata[0]} · %{customdata[1]}<br>"
                "%{x:.2f} · %{y:.2f}<extra></extra>"
            )
        else:
            customdata = names
            hovertemplate = "%{customdata}<br>%{x:.2f} · %{y:.2f}<extra></extra>"
    fig.add_trace(
        go.Scatter(
            x=e[x], y=e[y], mode="markers",
            marker=dict(color=PAL["you"], size=9, opacity=0.8),
            customdata=customdata,
            hovertemplate=hovertemplate,
            showlegend=False,
        )
    )
    fig.add_vline(x=x_med, line=dict(color=PAL["ctx"], dash="dash", width=1))
    fig.add_hline(y=y_med, line=dict(color=PAL["ctx"], dash="dash", width=1))
    xmax = float(e[x].max()) if len(e) else 1.0
    ymax = float(e[y].max()) if len(e) else 1.0
    fig.add_annotation(
        x=x_med + (xmax - x_med) / 2, y=y_med + (ymax - y_med) / 2,
        text=q_labels[0], showarrow=False, font=dict(color=PAL["ctx"], size=11),
    )
    fig.add_annotation(
        x=x_med - x_med / 2, y=y_med + (ymax - y_med) / 2,
        text=q_labels[1], showarrow=False, font=dict(color=PAL["ctx"], size=11),
    )
    style_figure(fig, height=340, x_title=x_label, y_title=y_label)
    return fig


def radar_figure(t, cur: dict, prev: dict | None, labels: dict) -> go.Figure:
    """The 6-axis profile radar: the current window (and the previous window
 under it, filled, only when one exists)."""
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
                line=dict(color=PAL["neutral"], width=1.5, dash="dash"),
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
    style_figure(fig, height=380, margin=dict(t=40, r=40, l=40, b=24))
    fig.update_layout(
        polar=dict(
            bgcolor=theme.TRANSPARENT,
            radialaxis=dict(range=[0, 100], showticklabels=True, tickfont=dict(size=9),
                            gridcolor=theme.tok("chart-grid")),
            angularaxis=dict(tickfont=dict(size=12), gridcolor=theme.tok("chart-grid")),
        ),
    )
    return fig


# --------------------------------------------------------------- utilities
def per_map_cards(t, v, s) -> pd.DataFrame:
    """Per map: n, the win rate with its interval, K/D, ADR and the side round
 wins - the cards grid of the Maps page and its comparison scatter."""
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


_CAUSE_TOK = {
    "blinded": "warning",
    "opponent_first": "info",
    "bad_aim": "negative",
    "moving": "chart-5",
    "spray": "chart-2",
    "lowconf": "text-muted",
}


def cause_color(cause: str) -> str:
    """The colour of one lost-duel cause: the same token on the Overview bar
 and on the Duels map/side/weapon splits."""
    try:
        return theme.tok(_CAUSE_TOK.get(cause, "context"))
    except Exception:  # noqa: BLE001 - an unknown token name: neutral grey
        return theme.tok("context")
