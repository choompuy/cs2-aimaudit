"""The card builders: the KPI tile grid as ONE html block
(auto-fit minmax(168px, 1fr) - the values escaped, the sparklines inline SVG),
the score cards with their benchmark range bar and a <details> breakdown, and
the insight cards of the WHAT-TO-TRAIN block."""

from __future__ import annotations

import html
import math
import re

import streamlit as st

import theme
from ui.charts import alpha

_MIN = 168  # the KPI token


def _esc(v) -> str:
    return html.escape(str(v), quote=True)


_NUM_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _delta_num(tl: dict, delta) -> float:
    """The delta's numeric value for the arrow: callers hand the tile either
 a number ("delta_num" - kpi_dict sets it) or the FORMATTED chip string
 ('+0 ms', '-1%', '+0.0\u00b0'). Unparseable / NaN -> 0.0, the neutral
 approximation marker: the chip still renders, the arrow never implies significance."""
    num = tl.get("delta_num")
    if num is not None and not (isinstance(num, float) and math.isnan(num)):
        return float(num)
    if delta is None:
        return 0.0
    if isinstance(delta, (int, float)) and not isinstance(delta, bool):
        return float(delta)
    m = _NUM_RE.search(str(delta))
    return float(m.group()) if m else 0.0


def _spark(points: list[float], color: str, dates: list[str] | None = None) -> str:
    """A compact, data-faithful SVG sparkline; empty, singleton and flat series are safe."""
    pts, labels = [], []
    for index, value in enumerate(points or []):
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number):
            pts.append(number)
            labels.append(str(dates[index]) if dates and index < len(dates) else "")
    if not pts:
        return ""
    w, h = 60.0, 20.0
    lo, hi = min(pts), max(pts)
    span = hi - lo
    step = w / max(1, len(pts) - 1)
    coords = [
        (i * step, h / 2 if span == 0 else h - 2 - (value - lo) / span * (h - 4))
        for i, value in enumerate(pts)
    ]
    coord = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    last_x, last_y = coords[-1]
    area = f"0,{h:.0f} {coord} {w:.0f},{h:.0f}"
    latest = f"{labels[-1]}: {pts[-1]:.3f}" if labels[-1] else f"Latest value: {pts[-1]:.3f}"
    label = _esc(latest)
    markers = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.5" fill="currentColor" opacity="0.7">'
        f'<title>{_esc(day + ": " if day else "Value: ")}{value:.3f}</title></circle>'
        for (x, y), value, day in zip(coords, pts, labels, strict=True)
    )
    line = (
        f'<polyline points="{coord}" fill="none" stroke="currentColor" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round"/>'
        if len(pts) > 1 else ""
    )
    return (
        f'<svg class="aa-spark" style="color:{_esc(color)}" viewBox="0 0 {w:.0f} {h:.0f}" '
        f'width="{w:.0f}" height="{h:.0f}" role="img" aria-label="{label}">'
        f'<polygon points="{area}" fill="currentColor" opacity="0.12"/>'
        + line
        + markers
        + f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="2.5" fill="currentColor"><title>{label}</title></circle>'
        + "</svg>"
    )


_KPI_CSS = f"""
<style>
.aa-kpis {{
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax({_MIN}px, 1fr));
  gap: var(--aa-kpi-gap, 0.5rem);
  font-family: {theme.tok('font.family-stack')};
}}
.aa-kpi {{
  background: {alpha(theme.tok('surface-1'), 0.65)};
  border: 1px solid {theme.tok('border-subtle')};
  border-radius: 14px;
  padding: 14px 16px 12px;
  transition: background 140ms ease, border-color 140ms ease;
  min-width: 0;
}}
.aa-kpi:hover {{ background: {theme.tok('surface-hover')}; border-color: {theme.tok('border-strong')}; }}
.aa-kpi .lbl {{ font-size: 12px; color: {theme.tok('text-secondary')};
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.aa-kpi .val {{ font-size: 30px; line-height: 1.2; font-weight: 600; color: var(--metric-color, {theme.tok('text-primary')}); font-variant-numeric: tabular-nums;
  margin-top: 2px; letter-spacing: -0.01em; }}
.aa-kpi .val small {{ font-size: 12px; font-weight: 500; color: {theme.tok('text-secondary')}; }}
.aa-kpi .sub {{ display: flex; align-items: center; gap: 8px; margin-top: 6px;
  font-size: 11px; color: {theme.tok('text-muted')}; }}
.aa-delta {{ padding: 0 5px; border-radius: 999px; font-weight: 600; }}
.aa-delta.up {{ color: {theme.tok('positive')}; background: {alpha(theme.tok('positive'), 0.12)}; }}
.aa-delta.down {{ color: {theme.tok('negative')}; background: {alpha(theme.tok('negative'), 0.12)}; }}
.aa-delta.flat {{ color: {theme.tok('text-muted')}; }}
.aa-kpi .note {{ font-size: 12px; color: {theme.tok('text-muted')}; margin-top: 5px; }}
.aa-grade {{ display: inline-flex; align-items: center; width: fit-content; padding: 2px 7px;
  border-radius: 999px; font-size: 10px; line-height: 1.5; font-weight: 650; }}
.aa-kpi .grade-row {{ margin-top: 7px; }}
.aa-kpi .aa-spark {{ color: var(--metric-color, {theme.tok('primary')}); flex: 0 0 60px; }}
@media (prefers-reduced-motion: reduce) {{ .aa-kpi {{ transition: none; }} }}
</style>
"""


def kpi_grid(tiles: list[dict]) -> None:
    """The KPI tile wall as ONE html block: each tile = label, value +
 unit, the delta chip (neutral unless an uncertainty-aware verdict exists),
 the sparkline with the last point marked, and a small note (n / grade).

 tiles: {label, value, unit, delta, delta_good (bool | None), spark,
 good_up, note, tip}
 """
    if not tiles:
        return
    blocks = []
    for tl in tiles:
        val = tl.get("value")
        val_html = _esc(tl.get("value_str") or ("—" if val is None else val))
        unit = _esc(tl.get("unit") or "")
        delta = tl.get("delta")
        d_html = ""
        if delta is not None and not (isinstance(delta, float) and math.isnan(delta)):
            good = tl.get("delta_good")
            cls = "flat" if good is None else ("up" if good else "down")
            dnum = _delta_num(tl, delta)
            arrow = "▲" if dnum > 0 else ("▼" if dnum < 0 else "≈")
            d_html = f'<span class="aa-delta {cls}">{arrow} {_esc(delta)}</span>'
        spark = _spark(
            tl.get("spark") or [], tl.get("metric_color") or theme.tok("primary"),
            tl.get("spark_dates"),
        )
        metric_color = _esc(tl.get("metric_color") or theme.tok("primary"))
        note = _esc(tl.get("note") or "")
        tip = _esc(tl.get("tip") or "")
        blocks.append(
            '<div class="aa-kpi" style="--metric-color:' + metric_color + '" title="' + tip + '">'
            f'<div class="lbl">{_esc(tl.get("label") or "")}</div>'
            f'<div class="val">{val_html}{"<small>" + unit + "</small>" if unit else ""}</div>'
            '<div class="sub">' + d_html + spark + "</div>"
            + (f'<div class="grade-row">{tl.get("grade_html", "")}</div>' if tl.get("grade_html") else "")
            + (f'<div class="note">{note}</div>' if note else "")
            + "</div>"
        )
    st.html(_KPI_CSS + '<div class="aa-kpis">' + "".join(blocks) + "</div>")


def bullet_svg(value: float, bands, best: str, height: int = 12) -> str:
    """The benchmark range bar of a score card as an inline SVG: the weak /
 mid / good / great zones and the value's marker ('score card')."""
    try:
        great, ok, weak = (float(x) for x in bands)
    except (TypeError, ValueError):
        return ""
    lo = min(great, weak, float(value)) - abs(weak - great) * 0.2
    hi = max(great, weak, float(value)) + abs(weak - great) * 0.2
    if hi <= lo:
        return ""
    w = 220.0

    def x(v: float) -> float:
        return (v - lo) / (hi - lo) * w

    zones = [
        (lo, weak, "negative"),
        (weak, ok, "warning"),
        (ok, great, "info"),
        (great, hi, "positive"),
    ]
    if best == "low":
        zones = [
            (lo, great, "positive"),
            (great, ok, "info"),
            (ok, weak, "warning"),
            (weak, hi, "negative"),
        ]
    rects = []
    for a, b, tok in zones:
        if b <= a:
            continue
        rects.append(
            f'<rect x="{x(a):.1f}" y="0" width="{x(b) - x(a):.1f}" height="{height}" '
            f'fill="{alpha(theme.tok(tok), 0.28)}"/>'
        )
    vx = min(max(x(float(value)), 0.0), w)
    mark = theme.tok("text-primary")
    out = (
        f'<svg viewBox="0 0 {w:.0f} {height}" width="100%" height="{height}" '
        f'aria-hidden="true" preserveAspectRatio="none">'
        + "".join(rects)
        + f'<rect x="{vx - 1.2:.1f}" y="-1" width="2.4" height="{height + 2}" fill="{mark}"/>'
        + "</svg>"
    )
    return out


def score_card(t, name: str, value, delta=None, parts=None, delta_good=None,
               bands=None, footnote: str = "") -> None:
    """One composite 0-100 score: the number, the range bar against
 the benchmark bands, the delta chip and a <details> of what it is made
 of - the weights never hidden, the data-less score stays '—'. `bands`:
 (the band list, "high"/"low") of the metric the score tracks."""
    vstr = "—" if value is None or (isinstance(value, float) and math.isnan(value)) \
        else f"{float(value):.0f}"
    d_html = ""
    if delta is not None and not (isinstance(delta, float) and math.isnan(delta)):
        good = delta_good
        cls = "flat" if good is None else ("up" if good else "down")
        d_html = (
            f'<span class="aa-delta {cls}">'
            + ("▲" if float(delta) > 0 else "▼") + f" {abs(float(delta)):.0f}</span>"
        )
    rows = ""
    if parts:
        rows = "".join(
            f"<tr><td>{_esc(p['label'])}</td>"
            f"<td style='text-align:right'>{p['value']:.0f}/100</td>"
            f"<td style='text-align:right;color:{theme.tok('text-muted')}'>"
            f"{p['weight'] * 100:.0f}%</td></tr>"
            for p in parts
        )
    bar = ""
    if bands and value is not None:
        try:
            bar = bullet_svg(float(value), bands[0], bands[1])
        except (TypeError, ValueError, IndexError):
            bar = ""
    details = (
        f"<details><summary>{_esc(t('dc_score_of'))}</summary><table "
        f"style='width:100%;font-size:11px'>"
        f"<tr style='color:{theme.tok('text-muted')}'><th></th>"
        f"<th style='text-align:right;font-weight:500'>/100</th>"
        f"<th style='text-align:right;font-weight:500'>%</th></tr>{rows}</table>"
        + f"<div style='font-size:10.5px;color:{theme.tok('text-muted')};"
        "margin-top:4px'>" + _esc(footnote) + "</div></details>"
        if rows else ""
    )
    st.html(
        _KPI_CSS
        + '<div class="aa-kpi" style="padding:0.6rem 0.75rem">'
        + f'<div class="lbl">{_esc(name)}</div>'
        + f'<div class="val">{vstr}<small>/100</small> {d_html}</div>'
        + (f'<div style="margin-top:6px">{bar}</div>' if bar else "")
        + (f'<div style="margin-top:4px">{details}</div>' if details else "")
        + "</div>"
    )


def insight_card(t, one, title: str, hint: str, n: int | None = None,
                 on_chart=None, chart_args: tuple = ()) -> None:
    """One WHAT-TO-TRAIN card: icon + direction, the finding with its
 numbers through the formatter, the action hint, its n and the
 'show on the chart' jump. `title` is the already-translated finding
 (the caller formats the numbers into it)."""
    from ui import fmt as f

    good = bool(one.get("good"))
    icon = ":material/trending_up:" if good else ":material/trending_down:"
    color = "green" if good else "red"
    st.markdown(f":{color}[{icon}] **{title}**")
    st.caption(f"{t('dash_train')} {hint}" + (f" · n={f.fmt_int(n)}" if n else ""))
    if on_chart is not None:
        st.button(
            t("dc_show_on_chart"), key=f"dins_goto_{one['kind']}",
            icon=":material/insights:", type="tertiary",
            on_click=on_chart, args=chart_args,
        )
