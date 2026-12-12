"""Server-side localization and number formatting for dynamic Dashboard prose."""

from __future__ import annotations

import re

import core.aggregate as aggregate
import i18n
from ui.fmt import fmt_int, fmt_pct, fmt_ratio, fmt_signed, map_display, weapon_name


def _metric_decimals(metric: dict) -> int:
    match = re.search(r"\.(\d+)f", str(metric.get("fmt") or ""))
    return int(match.group(1)) if match else 0


def _format_kwargs(translate, values: dict) -> dict:
    metric_id = values.get("metric")
    metric = aggregate.METRICS.get(metric_id) if metric_id else None
    out = {}
    for key, value in values.items():
        if key == "metric" and metric:
            out[key] = translate(metric["label"])
        elif key == "map":
            out[key] = map_display(value) or str(value)
        elif key == "band":
            out[key] = translate(f"flt_dist_{value}")
        elif key == "weapon":
            out[key] = weapon_name(value)
        elif key == "side":
            out[key] = translate("side_ct") if value == "CT" else translate("side_t") if value == "T" else str(value)
        elif key == "dir":
            out[key] = translate(f"dc_{value}")
        elif key == "kd":
            out[key] = fmt_ratio(value)
        elif key in {"cur", "prev"} and metric:
            out[key] = metric["fmt"].format(float(value)) + metric["unit"] if value is not None else "—"
        elif key == "delta" and metric:
            out[key] = fmt_signed(value, _metric_decimals(metric), metric["unit"])
        elif key == "rate":
            out[key] = fmt_pct(value, 1)
        elif key in {"n", "n_prev"}:
            out[key] = fmt_int(value)
        else:
            out[key] = value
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
