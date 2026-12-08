"""The shared look of every chart: palette, template, style_figure and the
chart-type helpers the pages are built from (forest / share bar / bullet /
mini histogram / square scatter / compact funnel / labeled heatmap).

Colour is a ROLE, never decoration: the accent stays on UI elements
(the active page, buttons) and data series speak semantics - KILL blue,
DEATH red, WIN green, LOSS red, CT / T, GOOD / BAD / NEUTRAL, UNCLASSIFIED
grey, and a neutral default series. The same entity is the same colour on
every page. Meaning never rides on colour alone: arrows and text carry it too.
"""

from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

import theme

PAL = {
    "you": theme.tok("primary"),
    "ctx": theme.tok("text-muted"),
    "bad": theme.tok("negative"),
    "good": theme.tok("positive"),
    "win": theme.tok("positive"),
    "loss": theme.tok("negative"),
    "kill": theme.tok("secondary"),
    "death": theme.tok("negative"),
    "ct": theme.tok("secondary"),
    "t": theme.tok("quaternary"),
    "neutral": theme.tok("text-muted"),
    "unclassified": theme.tok("text-muted"),
}

# for traces without a semantic role
CHART_COLORS = theme.chart_colors()

pio.templates["aimaudit"] = theme.plotly_template()
PLOTLY_TEMPLATE = pio.templates["aimaudit"]

PLOTLY_CONFIG = {
    "displaylogo": False,
    "scrollZoom": False,
    "displayModeBar": False,
    "modeBarButtonsToRemove": [
        "select2d", "lasso2d", "autoScale2d", "toggleSpikelines",
    ],
}
MAP_CONFIG = {
    "scrollZoom": True,
    "doubleClick": "reset",
    "displaylogo": False,
    "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d", "toImage"],
}
CHART_H = 300
COMPACT = "compact"
DIM_N = 15


def style_figure(
    fig, height=380, margin=None, x_title=None, y_title=None, hover=None,
    legend=True, font=13,
):
    """The one place every chart gets its look. Applied explicitly, not only through the
 template: the browser merges Streamlit's plotly theme into it, explicit layout
 values win. The legend sits in one row ABOVE the plot area (it pushes the top
 margin), never on the data."""
    fig.update_layout(
        template=PLOTLY_TEMPLATE,
        height=height,
        margin=margin or dict(t=30 if legend else 10, r=10, l=6, b=6),
        paper_bgcolor=theme.TRANSPARENT,
        plot_bgcolor=theme.TRANSPARENT,
        font=dict(
            size=font,
            family=theme.tok("font.family-stack"),
            color=theme.tok("text-primary"),
        ),
        colorway=CHART_COLORS,
        hoverlabel=dict(
            bgcolor=theme.tok("surface-hover"),
            bordercolor=theme.tok("border-strong"),
            align="left",
            font=dict(
                color=theme.tok("text-primary"), size=12,
                family="Arial, sans-serif",
            ),
        ),
        hoverdistance=24,
        spikedistance=-1,
        legend=dict(
            orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0,
            font=dict(size=11, color=theme.tok("text-secondary")), title_text="",
        ) if legend else None,
        showlegend=bool(legend),
    )
    for update_axis in (fig.update_xaxes, fig.update_yaxes):
        update_axis(
            automargin=True,
            gridcolor=theme.tok("chart-grid"),
            zeroline=False,
            showline=False,
            tickfont=dict(color=theme.tok("chart-axis"), size=11),
        )
    if x_title is not None:
        fig.update_xaxes(title_text=x_title)
    if y_title is not None:
        fig.update_yaxes(title_text=y_title)
    if hover is not None:
        fig.update_traces(hovertemplate=hover)
    return fig


def alpha(hexa: str, a: float) -> str:
    """A theme colour at the given alpha, as a CSS colour string."""
    h = hexa.lstrip("#")
    if len(h) != 6:
        return hexa
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return "rgb" + f"a({r},{g},{b},{a})"


# ------------------------------------------------------------- forest plot
def forest_plot(
    rows: list[dict],
    *,
    base: float | None = None,
    base_label: str = "",
    height: int | None = None,
    dim_n: int = DIM_N,
    max_scale: float | None = None,
) -> go.Figure:
    """The win-rate-by-group chart (4+ groups -> dot + interval, never a
 bar wall). rows: [{label, wr, n, wins}] - a point with its Wilson 95%
 interval per row, the base rate as a line, n on the right, small-n rows
 dimmed ."""

    from core.model import wilson_ci

    rows = [r for r in rows if r.get("n")]
    fig = go.Figure()
    if not rows:
        style_figure(fig, height=height or 140, legend=False)
        return fig
    ys = list(range(len(rows), 0, -1))
    labels, rates, err_hi, err_lo, ns, opac, text = [], [], [], [], [], [], []
    for r in rows:
        n, k = int(r.get("n") or 0), int(r.get("wins") or 0)
        wr = r.get("wr")
        if wr is None or wr != wr:  # NaN check without importing numpy here
            continue
        lo, hi = wilson_ci(k, n)
        labels.append(str(r["label"]))
        rates.append(float(wr))
        err_hi.append(max(0.0, hi - float(wr)))
        err_lo.append(max(0.0, float(wr) - lo))
        ns.append(n)
        opac.append(0.45 if n < dim_n else 1.0)
        text.append(str(r.get("note") or ""))
    if not labels:
        style_figure(fig, height=height or 140, legend=False)
        return fig
    fig.add_trace(
        go.Scatter(
            x=rates, y=labels[: len(rates)],
            mode="markers",
            marker=dict(
                color=PAL["you"], size=10,
                line=dict(width=1.5, color=theme.tok("bg-app")),
                opacity=opac,
            ),
            error_x=dict(
                type="data", symmetric=False, array=err_hi, arrayminus=err_lo,
                color=PAL["ctx"], thickness=1.5,
            ),
            customdata=list(zip(ns, text, strict=True)),
            hovertemplate=(
                "%{y}: %{x:.0f}%<br>n=%{customdata[0]}"
                + ("%{customdata[1]}" if any(text) else "")
                + "<extra></extra>"
            ),
            showlegend=False,
        )
    )
    if base is not None and base == base:
        fig.add_vline(
            x=base, line=dict(color=PAL["ctx"], width=1, dash="dash"),
            annotation_text=base_label or None,
            annotation_position="top",
        )
    if height is None:
        height = 40 * len(labels) + 70
    fig.update_xaxes(range=[0, max_scale or 100])
    fig.update_layout(meta=COMPACT)  # its height follows the row count
    style_figure(fig, height=height, legend=False, font=12)
    fig.update_yaxes(automargin=True)
    return fig


# -------------------------------------------------------------- share bar
def share_bar(
    parts: list[dict],
    *,
    rows: list[str] | None = None,
    height: int | None = None,
    unit: str = "%",
) -> go.Figure:
    """One horizontal 100%-stacked bar per row (a share of 2-3 outcomes is
 ONE bar, not a wall of columns). parts: [{name, values: [per row], color,
 n: [per row]}]; the counts ride in the labels/hover, never guessable from
 a bar's height alone."""

    rows = rows or [""]
    fig = go.Figure()
    for p in parts:
        vals = p["values"]
        fig.add_trace(
            go.Bar(
                y=rows, x=vals, name=p["name"], orientation="h",
                marker_color=p.get("color") or PAL["neutral"],
                customdata=p.get("n") or [None] * len(vals),
                hovertemplate=(
                    f"{p['name']}: %{{x:.0f}}{unit}"
                    + (" (n=%{customdata[0]})" if p.get("n") else "")
                    + "<extra></extra>"
                ),
            )
        )
    fig.update_layout(barmode="stack", bargap=0.35, meta=COMPACT)
    style_figure(fig, height=height or 56 * len(rows) + 120, font=12)
    fig.update_xaxes(range=[0, 100], title_text=unit)
    fig.update_yaxes(automargin=True)
    return fig


# ---------------------------------------------------------------- histogram
def mini_hist(
    values: list[float],
    *,
    unit: str = "",
    median: float | None = None,
    p25: float | None = None,
    p75: float | None = None,
    xbins=None,
    height: int = 240,
    color: str | None = None,
    mean: float | None = None,
) -> go.Figure:
    """The distribution chart: a histogram with the median LINE and the
 IQR as a background band under the bars - no muddy overlay on top of
 them - and direct 'median' / 'mean' labels."""

    fig = go.Figure()
    if not values:
        style_figure(fig, height=height, legend=False)
        return fig
    col = color or PAL["neutral"]
    if p25 is not None and p75 is not None and p75 > p25:
        fig.add_vrect(
            x0=p25, x1=p75, fillcolor=alpha(theme.tok("info"), 0.10), line_width=0,
        )
    hist = dict(marker=dict(color=alpha(col, 0.65), line=dict(color=col, width=1)))
    if xbins is not None:
        hist["xbins"] = xbins
    fig.add_trace(
        go.Histogram(
            x=values, name=f"n={len(values)}", showlegend=False, **hist,
            hovertemplate=f"%{{x}}{unit} · %{{y}}<extra></extra>",
        )
    )
    if median is not None and median == median:
        fig.add_vline(
            x=median, line=dict(color=PAL["good"], width=2),
            annotation_text="med", annotation_position="top",
        )
    if mean is not None and mean == mean:
        fig.add_vline(
            x=mean, line=dict(color=PAL["ctx"], width=2, dash="dash"),
            annotation_text="mean", annotation_position="bottom",
        )
    style_figure(fig, height=height, legend=False, font=12)
    fig.update_yaxes(title_text="")
    return fig


# ----------------------------------------------------------------- heatmap
def labeled_heatmap(
    z: list[list[float]],
    *,
    x: list[str],
    y: list[str],
    text: list[list[str]] | None = None,
    dim: list[list[bool]] | None = None,
    colorscale: str = "RdYlGn",
    zmin: float = 0.0,
    zmax: float = 100.0,
    height: int = 300,
    color_title: str = "%",
) -> go.Figure:
    """A two-categorical-axes chart: the win rate per (my class, their
 class) with n IN the cells and the small-n cells dimmed to grey .
 `dim` marks the cells under the trust threshold."""

    import numpy as np

    zz = z
    if dim is not None:
        zz = [
            [np.nan if (d or v != v) else v for v, d in zip(zrow, drow, strict=True)]
            for zrow, drow in zip(z, dim, strict=True)
        ]
    fig = go.Figure(
        go.Heatmap(
            z=zz, x=x, y=y, text=text, texttemplate="%{text}",
            colorscale=colorscale, zmin=zmin, zmax=zmax,
            xgap=2, ygap=2,
            hovertemplate="%{y} vs %{x}: %{text}<extra></extra>",
            colorbar=dict(title=color_title),
        )
    )
    style_figure(fig, height=height, font=12)
    return fig


# --------------------------------------------------------------- funnel
def funnel_compact(
    steps: list[tuple[str, int]], *, height: int = 200, colors=None
) -> go.Figure:
    """The compact trade funnel: one base, labelled steps, counts in the
 bars. steps: [(label, n)] from the widest to the narrowest."""

    fig = go.Figure(
        go.Funnel(
            y=[s[0] for s in steps],
            x=[s[1] for s in steps],
            texttemplate="%{value}",
            marker=dict(color=colors or [PAL["ctx"], PAL["you"], PAL["good"]]),
            hovertemplate="%{y}: %{value}<extra></extra>",
        )
    )
    style_figure(fig, height=height, legend=False, font=12)
    return fig
