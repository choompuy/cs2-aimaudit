"""Server-side localization and number formatting for dynamic Dashboard prose."""

from __future__ import annotations

import re

import core.aggregate as aggregate
import i18n
from ui.fmt import fmt_int, fmt_pct, fmt_ratio, fmt_signed, map_display, weapon_name


def _metric_decimals(metric: dict) -> int:
    match = re.search(r"\.(\d+)f", str(metric.get("fmt") or ""))
    return int(match.group(1)) if match else 0


def _side_label(value, translate) -> str:
    return translate("side_ct") if value == "CT" else translate("side_t") if value == "T" else str(value)


def _metric_value_text(value, metric: dict) -> str:
    return metric["fmt"].format(float(value)) + metric["unit"] if value is not None else "—"


# key -> how the value reads in a sentence; `m` is the row's metric spec (or None)
_PLAIN_FORMATS = {
    "map": lambda v, t, m: map_display(v) or str(v),
    "band": lambda v, t, m: t(f"flt_dist_{v}"),
    "weapon": lambda v, t, m: weapon_name(v),
    "side": lambda v, t, m: _side_label(v, t),
    "dir": lambda v, t, m: t(f"dc_{v}"),
    "kd": lambda v, t, m: fmt_ratio(v),
    "rate": lambda v, t, m: fmt_pct(v, 1),
    "n": lambda v, t, m: fmt_int(v),
    "n_prev": lambda v, t, m: fmt_int(v),
}
# only meaningful next to a known metric
_METRIC_FORMATS = {
    "metric": lambda v, t, m: t(m["label"]),
    "cur": lambda v, t, m: _metric_value_text(v, m),
    "prev": lambda v, t, m: _metric_value_text(v, m),
    "delta": lambda v, t, m: fmt_signed(v, _metric_decimals(m), m["unit"]),
}


def _format_kwargs(translate, values: dict) -> dict:
    metric_id = values.get("metric")
    metric = aggregate.METRICS.get(metric_id) if metric_id else None
    out = {}
    for key, value in values.items():
        fmt = (_METRIC_FORMATS.get(key) if metric else None) or _PLAIN_FORMATS.get(key)
        out[key] = fmt(value, translate, metric) if fmt else value
    return out


def _localize_insight(item: dict, translate) -> dict:
    kwargs = _format_kwargs(translate, item.get("kw") or {})
    hint_kwargs = _format_kwargs(translate, item.get("hint_kw") or {})
    key = item.get("key") or "dash_ins_none"
    hint_key = item.get("hint") or "dhint_generic"
    count = (item.get("kw") or {}).get("n")
    return {
        **item,
        "text": translate(key, **kwargs),
        "hint_text": translate(hint_key, **hint_kwargs),
        "low_n_text": translate("dash_low_n", n=fmt_int(count)) if count is not None else "",
        "sample_n": fmt_int(count) if count is not None else None,
    }


def localize_dashboard_bundle(bundle: dict, lang: str = "en") -> dict:
    """Add localized insight text without mutating the cached language-neutral bundle."""
    lang = lang if lang in i18n.STR else "en"
    translate = i18n.make_t(lang)
    data = bundle.get("data") or {}
    focus_raw = data.get("focus")
    focus = _localize_insight(focus_raw, translate) if focus_raw else None
    insights = [
        _localize_insight(item, translate) for item in data.get("insights") or []
        if not (focus_raw and item.get("kind") == focus_raw.get("kind"))
    ]
    result = dict(bundle)
    result["localized"] = {"lang": lang, "insights": insights, "focus": focus}
    return result
