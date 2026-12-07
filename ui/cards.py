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
 ('+0 ms', '-1%', '+0.0\u00b0'). Unparseable / NaN -> 0.0, the flat
 dot: the chip still renders, the arrow just never lies."""
    num = tl.get("delta_num")
    if num is not None and not (isinstance(num, float) and math.isnan(num)):
        return float(num)
    if delta is None:
        return 0.0
    if isinstance(delta, (int, float)) and not isinstance(delta, bool):
        return float(delta)
    m = _NUM_RE.search(str(delta))
    return float(m.group()) if m else 0.0


def _spark(points: list[float], good_up: bool) -> str:
    """A 60x18 inline SVG sparkline with the last point marked."""
    pts = [float(x) for x in points if x is not None and not (isinstance(x, float) and math.isnan(x))]
    if len(pts) < 2:
        return ""
    lo, hi = min(pts), max(pts)
    span = (hi - lo) or 1.0
    w, h = 60.0, 18.0
    step = w / (len(pts) - 1)
    coord = " ".join(
        f"{i * step:.1f},{h - 2 - (p - lo) / span * (h - 4):.1f}" for i, p in enumerate(pts)
    )
    color = theme.tok("chart-axis")
    line = theme.tok("info")
    last_x, last_y = w, h - 2 - (pts[-1] - lo) / span * (h - 4)
    dot = theme.tok("positive") if good_up else theme.tok("negative")
    return (
        f'<svg class="aa-spark" viewBox="0 0 {w:.0f} {h:.0f}" width="{w:.0f}" '
        f'height="{h:.0f}" aria-hidden="true">'
        f'<polyline points="{coord}" fill="none" stroke="{line}" stroke-width="1.5" '
        f'opacity="0.9"/>'
        f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="2.2" fill="{dot}"/>'
        f"</svg>"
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
  border-radius: 0.375rem;
  padding: 0.55rem 0.7rem 0.45rem;
  min-width: 0;
}}
.aa-kpi .lbl {{ font-size: 11.5px; color: {theme.tok('text-secondary')};
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.aa-kpi .val {{ font-size: 21px; font-weight: 650; color: {theme.tok('text-primary')};
  margin-top: 2px; letter-spacing: -0.01em; }}
.aa-kpi .val small {{ font-size: 12px; font-weight: 500; color: {theme.tok('text-secondary')}; }}
.aa-kpi .sub {{ display: flex; align-items: center; gap: 6px; margin-top: 3px;
  font-size: 11px; color: {theme.tok('text-muted')}; }}
.aa-delta {{ padding: 0 5px; border-radius: 999px; font-weight: 600; }}
.aa-delta.up {{ color: {theme.tok('positive')}; background: {alpha(theme.tok('positive'), 0.12)}; }}
.aa-delta.down {{ color: {theme.tok('negative')}; background: {alpha(theme.tok('negative'), 0.12)}; }}
.aa-delta.flat {{ color: {theme.tok('text-muted')}; }}
.aa-kpi .note {{ font-size: 10.5px; color: {theme.tok('text-muted')}; }}
</style>
"""


def kpi_grid(tiles: list[dict]) -> None:
    """The KPI tile wall as ONE html block: each tile = label, value +
 unit, the delta chip (coloured by what the metric's direction makes of it),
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
            arrow = "▲" if dnum > 0 else ("▼" if dnum < 0 else "•")
            d_html = f'<span class="aa-delta {cls}">{arrow} {_esc(delta)}</span>'
        spark = _spark(tl.get("spark") or [], bool(tl.get("good_up", True)))
        note = _esc(tl.get("note") or "")
        tip = _esc(tl.get("tip") or "")
        blocks.append(
            '<div class="aa-kpi" title="' + tip + '">'
            f'<div class="lbl">{_esc(tl.get("label") or "")}</div>'
            f'<div class="val">{val_html}{"<small>" + unit + "</small>" if unit else ""}</div>'
            '<div class="sub">' + d_html + spark + "</div>"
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
