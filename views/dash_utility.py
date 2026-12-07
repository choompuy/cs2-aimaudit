"""The Dashboard's Utility page: quality and quantity separately and
combined, the throws by kind as one 100% stacked bar (a colour per kind),
the flash numbers with their benchmark ranges in a 2x2 grid, the grenade
damage as KPI tiles with their units, the unused utility (the histogram
bins the per-death values by $100 and sums to the deaths, not to the
matches) and the quantity x quality scatter (square, one point per match)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import theme
import ui.layout as ul
from ui import cards as ucards
from ui import fmt as ufmt
from ui.charts import PAL, alpha, mini_hist
from views import dash_common as dc

_KINDS = ("flash", "smoke", "he", "molotov", "decoy")
_KIND_TOK = {
    "flash": "nade-flash", "smoke": "nade-smoke", "he": "nade-he",
    "molotov": "nade-molotov", "decoy": "nade-decoy",
}


def _kind_color(kind: str) -> str:
    try:
        return theme.tok(_KIND_TOK.get(kind, "context"))
    except Exception:  # noqa: BLE001
        return theme.tok("context")


def _scores(t, d) -> None:
    """The three utility scores as score cards: the number, the range bar,
 the delta and the <details> breakdown."""
    sc = d.data["scores"]
    prev = sc.get("prev") or {}
    u = d.data["util"]
    if not u["n"]:
        st.info(t("dc_util_none"), icon=":material/local_fire_department:")
        return

    def _delta(key):
        p, v = prev.get(key), sc.get(key)
        if p is None or v is None or pd.isna(p) or pd.isna(v):
            return None
        return float(v) - float(p)

    with ul.grid(3, 210):
        ucards.score_card(
            t, t("dc_util_quality"), sc["utility_quality"], delta=_delta("utility"),
            parts=[
                {"label": t(f"dc_part_{p['part']}"), "value": p["value"],
                 "weight": p["weight"]}
                for p in sc.get("utility_parts", [])
            ],
            bands=dc.bench_of(d.bench, "enemies_per_flash"),
            footnote=t("dc_bench_note"),
        )
        ucards.score_card(
            t, t("dc_util_quantity"), sc["utility_quantity"],
            parts=[{"label": t("dc_part_quantity"), "value": sc["utility_quantity"],
                    "weight": 1.0}],
            bands=dc.bench_of(d.bench, "nades_per_round"),
            footnote=t("dc_bench_note"),
        )
        ucards.score_card(
            t, t("dc_score_utility"), sc["utility"], delta=_delta("utility"),
            parts=[
                {"label": t("dc_util_quality"), "value": sc["utility_quality"],
                 "weight": 0.6},
                {"label": t("dc_util_quantity"), "value": sc["utility_quantity"],
                 "weight": 0.4},
            ],
            bands=dc.bench_of(d.bench, "enemies_per_flash"),
            footnote=t("dc_util_split", q="—", n="—"),
        )


def _quantity(t, d) -> None:
    """The throws by kind: ONE horizontal 100% stacked bar (each kind its own
 colour, its count in the hover), 'per round' in the caption."""
    u = d.data["util"]
    with ul.card():
        st.markdown(f"**{t('dc_nade_count')}**", help=t("dc_nade_count_help"))
        if not u["thrown"]:
            st.caption(t("dash_dist_empty"))
            return
        parts = [
            {
                "name": t(f"ut_kind_{k}"),
                "values": [100.0 * u[k] / u["thrown"]],
                "n": [u[k]],
                "color": _kind_color(k),
            }
            for k in _KINDS if u[k]
        ]
        fig = dc.share100_figure(t, parts, rows=[t("dc_share_of_throws")], height=150)
        dc.render_chart(fig, "dsh_nade_kinds")
        dc.card_footer(
            t(
                "dc_nade_totals", thrown=int(u["thrown"]), rounds=int(u["rounds"]),
                per_round=ufmt.fmt_val(u["per_round"], 2) if pd.notna(u["per_round"]) else "—",
            ),
            " · ".join(
                f"{t(f'ut_kind_{k}')}: {ufmt.fmt_int(u[k])}" for k in _KINDS if u[k]
            ),
        )


def _flash_quality(t, d) -> None:
    """The flash numbers in a 2x2 grid with their benchmark ranges (the value,
 the grade word and where it sits between weak and excellent)."""
    u = d.data["util"]
    bench = d.bench

    def _row(label, key, value, nd, unit, n):
        bands = dc.bench_of(bench, key)
        return {
            "label": label,
            "value_str": (
                ufmt.fmt_val(value, nd, unit) if value is not None and pd.notna(value)
                else "—"
            ),
            "unit": "",
            "note": (
                f"n={ufmt.fmt_int(n)}"
                + (
                    " · " + t("dc_bench_tag") + ": "
                    + dc.bench_grade(t, bench, key, value)
                    if dc.bench_grade(t, bench, key, value) else ""
                )
            ),
            "spark": [], "good_up": True, "delta": None,
            "tip": "",
        }

    rows = []
    if u["flash"]:
        rows.append(_row(t("col_u_efpf"), "enemies_per_flash", u["per_flash"], 2, "", u["flash"]))
        rows.append(_row(t("col_u_blind"), "blind_s_per_flash", u["per_enemy"], 1, " s", u["enemies_flashed"]))
        rows.append(_row(t("dc_assist_share"), "nades_per_round", u["assist_share"], 0, "%", u["flash"]))
    if u["n"]:
        rows.append(_row(
            t("col_u_tf"), "team_flashed_per_flash",
            u["team_flashed"] / u["n"], 1, "", u["n"],
        ))
    if not rows:
        st.caption(t("dash_dist_empty"))
        return
    with ul.card():
        st.markdown(f"**{t('dc_flash_quality')}**", help=t("dc_flash_quality_help"))
        ucards.kpi_grid(rows)


def _damage(t, d) -> None:
    """HE / molly damage and the team damage (lower is better) as KPI tiles
 with their units."""
    u = d.data["util"]
    ucards.kpi_grid(
        [
            {
                "label": t("col_u_he_avg"),
                "value_str": (
                    ufmt.fmt_val(u["he_dmg"] / u["he"], 0) if u["he"] else "—"
                ),
                "unit": t("dc_dmg_unit"),
                "note": f"n={ufmt.fmt_int(u['he'])}",
                "spark": [], "good_up": True, "delta": None, "tip": t("ut_caption"),
            },
            {
                "label": t("col_u_ud"),
                "value_str": ufmt.fmt_int(u["util_dmg"]),
                "unit": t("dc_dmg_unit"),
                "note": "", "spark": [], "good_up": True, "delta": None,
                "tip": t("ut_hint"),
            },
            {
                "label": t("col_u_tud"),
                "value_str": ufmt.fmt_int(u["team_util_dmg"]),
                "unit": t("dc_dmg_unit"),
                "note": t("dc_less_better"),
                "spark": [], "good_up": False, "delta": None,
                "tip": t("dc_team_dmg_help"),
            },
        ]
    )


def _unused(t, d) -> None:
    """The unused utility: the $-per-death KPI and the PER-DEATH histogram
: the values are discrete grenade-price sums, so the bins are $100
 wide and the columns sum to the deaths with data (never to the matches)."""
    u = d.data["util"]
    with ul.card():
        st.markdown(f"**{t('dc_unused_util')}**", help=t("dc_unused_util_help"))
        if not u["n"] or not u["deaths_held"]:
            st.caption(t("dash_dist_empty"))
            return
        vals = u.get("unused_values") or []
        grade = dc.bench_grade(t, d.bench, "unused_value_per_death",
                               u["unused_per_death"])
        ucards.kpi_grid(
            [
                {
                    "label": t("dc_unused_per_death"),
                    "value_str": ufmt.fmt_money(u["unused_per_death"]),
                    "unit": "",
                    "note": (
                        f"n={ufmt.fmt_int(u['deaths_held'])}"
                        + (f" · {t('dc_bench_tag')}: {grade}" if grade else "")
                    ),
                    "spark": [], "good_up": False, "delta": None,
                    "tip": t("dc_unused_per_death_help"),
                }
            ]
        )
        if not vals:
            st.caption(t("dc_unused_old_cache"))
            return
        top = int(max(vals)) + 100
        xbins = dict(start=0, end=top, size=100)
        fig = dc.hist_figure(
            t, vals, " $", float(np.median(vals)),
            float(np.percentile(vals, 25)), float(np.percentile(vals, 75)),
            mean=float(np.mean(vals)), xbins=xbins, height=230,
        )
        fig.update_xaxes(title_text=f"$ ({t('dc_bin_100')})")
        fig.update_yaxes(title_text=t("dc_deaths_n"))
        dc.render_chart(fig, "dsh_unused", height=230)
        dc.card_footer(
            t("dc_unused_hist_note", n=len(vals),
              s=ufmt.fmt_int(sum(1 for v in vals if v > 0))),
            t("dc_unused_insight", v=ufmt.fmt_int(u["unused_per_death"]),
              n=int(u["deaths_held"])),
        )


def _scatter(t, d) -> None:
    """The quantity x quality scatter: one point per match, the quadrant walls
 on MY medians, the quadrant names in the corners (square)."""
    u = d.data["util"]
    matches = u["matches"]
    if not len(matches) or matches["per_round"].isna().all():
        return
    with ul.card():
        st.markdown(f"**{t('dc_qty_quality')}**", help=t("dc_qty_quality_help"))
        x_med = float(matches["per_round"].median())
        y_med = float(matches["per_flash"].median())
        fig = dc.scatter_quadrants(
            t, matches, "per_round", "per_flash", x_med, y_med,
            t("dc_per_round"), t("col_u_efpf"),
            (
                t("dc_q_both"), t("dc_q_quality_only"),
                t("dc_q_neither"), t("dc_q_quantity_only"),
            ),
            hover="map",
        )
        dc.render_chart(fig, "dsh_util_scatter")
        dc.card_footer(t("dc_scatter_note", x=ufmt.fmt_val(x_med, 2),
                         y=ufmt.fmt_val(y_med, 2)))


def render(d) -> None:
    """Draw the Utility page."""
    t = d.t
    _scores(t, d)
    u = d.data["util"]
    if not u["n"]:
        return
    with ul.grid(2):
        _quantity(t, d)
        _flash_quality(t, d)
    st.caption(f"**:material/local_fire_department: {t('dc_util_damage')}**")
    _damage(t, d)
    _unused(t, d)
    _scatter(t, d)
