"""Universal data table model: one payload shape for every grid in the app.

Python builds the cell model (raw value, text, bar fraction, tone, grade); the React
DataTable sorts and draws it. A header click sorts best first, then reversed, then
resets."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any
from collections.abc import Collection, Mapping, Sequence

_TONES = ("accent", "opponent", "positive", "negative", "info", "warning", "context")


@dataclass
class Col:
    key: str  # rows[key] -> display source
    label: str
    fmt: str = "{}"  # str.format spec for numbers, e.g. "{:.1f}%"
    kind: str = "num"  # num | text | badge | icon
    bar: str | None = None  # None | "pct" (0..100) | "rel" (share of the column max)
    tone: str = "accent"  # bar colour
    best: str | None = None  # "high" | "low": what sorts first
    help: str | None = None
    sort: str | None = None  # rows[sort] -> raw value used for sorting
    tones: Mapping[str, str] | None = None  # badge colour by raw/display text
    sticky: bool = False
    # rows[title_by]: an icon cell's tooltip and text fallback
    title_by: str | None = None
    # an icon cell also shows its name as text (where the name is the point)
    named: bool = False
    # a kill / death badge leads with the 2D replay's mark: crosshair / skull
    marks: bool = False
    # the column's least width (rem): a column whose text changes length (the
    # Matches action: Open / Downloading… / In queue) would make the table jump
    min_w: float | None = None
    # colour of the VALUE by quality (tier tokens):
    #   None            no colouring
    #   "auto"          position inside this column (>= 3 distinct values)
    #   (bad, good)     linear; the order sets the direction
    #   (bad, ok, good) `ok` is the neutral text colour
    grade: str | tuple[float, ...] | None = None


def _num(v: Any) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(x) or math.isinf(x)) else x


def _fmt(spec: str, x: float) -> str:
    try:
        return spec.format(x)
    except (ValueError, TypeError):
        return spec.format(int(round(x)))


_AUTO_MIN_VALUES = 3


def _grade(
    x: float | None, grade, lo: float | None, hi: float | None, best: str | None
):
    """Quality 0.0 (worst colour) .. 1.0 (best colour); None = do not colour."""
    if x is None or grade is None:
        return None
    if grade == "auto":
        if lo is None or hi is None or hi <= lo:
            return None
        s = (x - lo) / (hi - lo)
        return round(min(1.0, max(0.0, 1.0 - s if best == "low" else s)), 3)
    bad, good = grade[0], grade[-1]
    if bad == good:
        return None
    p = (x - bad) / (good - bad)  # progress along bad -> good
    if len(grade) == 3:
        po = (grade[1] - bad) / (good - bad)  # where "ok" sits on that line
        if 0.0 < po < 1.0:
            p = 0.6 * p / po if p <= po else 0.6 + 0.4 * (p - po) / (1.0 - po)
    return round(min(1.0, max(0.0, p)), 3)


def _rel_maxima(rows: Mapping[str, Sequence], cols: Sequence[Col]) -> dict[str, float]:
    """Per-column max of the numeric values (bar='rel' denominators)."""
    out: dict[str, float] = {}
    for c in cols:
        if c.bar == "rel":
            vals = [_num(v) for v in rows[c.key]]
            out[c.key] = max([v for v in vals if v is not None] or [0.0])
    return out


def _auto_ranges(
    rows: Mapping[str, Sequence], cols: Sequence[Col]
) -> dict[str, tuple[float | None, float | None]]:
    """Per-column (lo, hi) for grade='auto' (None until enough values)."""
    out: dict[str, tuple[float | None, float | None]] = {}
    for c in cols:
        if c.grade == "auto" and c.kind == "num":
            vals = sorted({v for v in (_num(v) for v in rows[c.key]) if v is not None})
            out[c.key] = (
                (vals[0], vals[-1]) if len(vals) >= _AUTO_MIN_VALUES else (None, None)
            )
    return out


def _col_payload(c: Col) -> dict:
    """The header entry for one column."""
    numeric = c.kind == "num"
    first = "asc" if (not numeric or c.best == "low") else "desc"
    return {
        "k": c.key,
        "l": c.label,
        "t": c.kind,
        "b": bool(c.bar),
        "tn": c.tone if c.tone in _TONES else "accent",
        "h": c.help or "",
        "f": first,
        "s": bool(c.sticky),
        "n": bool(c.named),
        "mk": bool(c.marks),
        "mw": c.min_w or 0,
        "g": (
            ({"bad": c.grade[0], "good": c.grade[1], "excellent": c.grade[2]}
             if c.key == "rating" and len(c.grade) == 3
             else {"bad": c.grade[1] if len(c.grade) == 3 else c.grade[0],
                   "good": c.grade[-1],
                   "lowerIsBetter": c.best == "low"})
            if isinstance(c.grade, tuple) else None
        ),
    }


def _num_cell(c: Col, src, col_max, col_rng) -> list:
    """A numeric cell: value, display, bar fraction, grade score."""
    x = _num(src)
    raw, disp = x, ("—" if x is None else _fmt(c.fmt, x))
    frac = None
    if x is not None and c.bar == "pct":
        frac = min(1.0, max(0.0, x / 100.0))
    elif x is not None and c.bar == "rel" and col_max.get(c.key, 0) > 0:
        frac = min(1.0, max(0.0, x / col_max[c.key]))
    lo, hi = col_rng.get(c.key, (None, None))
    return [raw, disp, frac, None, _grade(x, c.grade, lo, hi, c.best)]


def _icon_cell(c: Col, rows: Mapping[str, Sequence], i: int, src) -> list:
    """An icon cell: raw is the icon key (or the name), disp the localized name."""
    name = "" if src is None else str(src)
    disp = (
        str(rows[c.title_by][i])
        if c.title_by and rows[c.title_by][i] is not None
        else name
    ) or "—"
    return [name or None, disp, None, None, None]


def _text_cell(c: Col, rows: Mapping[str, Sequence], i: int, src) -> list:
    """A text/badge cell: sort value, display, optional tone mapping."""
    disp = "" if src is None else str(src)
    srt = rows[c.sort][i] if c.sort else src
    raw = (
        _num(srt)
        if c.sort and _num(srt) is not None
        else (None if srt is None else str(srt))
    )
    tone = None
    if c.tones:
        tone = c.tones.get(str(srt)) or c.tones.get(disp)
    return [raw, disp, None, tone, None]


def table_payload(
    rows: Mapping[str, Sequence],
    cols: Sequence[Col],
    *,
    selected: int | Collection[int] | None = None,
    stripe: Sequence[str | None] | None = None,
    empty: str = "",
    icons: Mapping[str, Sequence] | None = None,
    row_keys: Sequence[str] | None = None,
    scale_rows: Mapping[str, Sequence] | None = None,
    basic: Collection[str] | None = None,
    tint: bool = False,
) -> dict:
    """JSON-ready model of the table (web/src/components/DataTable.tsx draws it).

    ``selected``: one row index or several (all highlighted). ``icons``: {key: [data-uri,
    w, h]} the icon cells reference. ``row_keys`` identify the rows (default: the index).
    ``scale_rows``: the rows the bars and the auto grading are scaled on (default:
    ``rows``) - a table split in parts keeps one scale. ``basic``: the column keys of
    the compact view (None: every column is basic). ``tint``: the first cell takes the
    stripe colour."""
    n = len(next(iter(rows.values()))) if rows else 0
    col_max = _rel_maxima(scale_rows or rows, cols)
    col_rng = _auto_ranges(scale_rows or rows, cols)
    out_cols = [_col_payload(c) for c in cols]
    for c, out in zip(cols, out_cols, strict=True):
        out["bs"] = basic is None or c.key in basic
    out_rows = []
    for i in range(n):
        cells = []
        for c in cols:
            src = rows[c.key][i]
            if c.kind == "num":
                cells.append(_num_cell(c, src, col_max, col_rng))
            elif c.kind == "icon":
                cells.append(_icon_cell(c, rows, i, src))
            else:
                cells.append(_text_cell(c, rows, i, src))
        s = stripe[i] if stripe is not None else None
        key = str(row_keys[i]) if row_keys is not None and i < len(row_keys) else str(i)
        out_rows.append({"i": i, "s": s if s in _TONES else None, "c": cells, "k": key})
    return {
        "cols": out_cols,
        "rows": out_rows,
        "sel": selected if selected is None or isinstance(selected, int) else sorted(selected),
        "empty": empty,
        "icons": {str(k): list(v) for k, v in (icons or {}).items()},
        "tint": bool(tint),
    }
