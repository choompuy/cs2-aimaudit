"""The Dashboard's Overview page: the headline line, the three composite scores
(Aim / Utility / Impact 0-100, transparently built from benchmarks.json), the
12-tile key-metric grid with the adaptive deltas, the WHAT-TO-TRAIN block
(focus of the week + 2-4 insight cards), the why-I-lose-duels 100% bar, the
profile radar, the strengths / weaknesses card, the form and personal
records."""

from __future__ import annotations

import html
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
import shell
import ui.layout as ul
import theme
from ui import cards as ucards
from ui import fmt as ufmt
from ui.charts import PAL, alpha, style_figure
from ui.fmt import map_display
from views import dash_common as dc

_KEY_GROUPS = (
    ("dash_g_overall", (
        ("rating", "rating"), ("kd", "kd"), ("adr", "adr"), ("kast", "kast_pct"),
    )),
    ("dash_g_aim", (
        ("aim_err", "aim_err_deg"), ("first_acc", "first_acc_pct"),
        ("accuracy", "accuracy_pct"), ("onhead", "onhead_pct"),
        ("hs_pct", "hs_kills_pct"),
    )),
    ("dash_g_impact", (
        ("open_win_pct", "open_wr_pct"), ("traded_pct", "traded_pct"),
        ("clutch_pct", "clutch_pct"), ("kpr", "kpr"),
    )),
)


def _headline(t, d) -> None:
    """The player line: the win rate (with its interval) / K/D / ADR / KAST /
 Rating 1.0 (+ the approximate 2.0 beside it, never replacing it). The
 counts line lives in the filter row only - once ."""
    from core.model import wilson_ci

    v, s = d.v, d.s
    cur = s["cur"]
    won = int(v.matches["result"].eq("win").sum())
    known = int(v.matches["result"].notna().sum())
    lo, hi = wilson_ci(won, known) if known else (np.nan, np.nan)
    r10 = cur.get("rating")
    r2 = np.nan
    if all(pd.notna(cur.get(k)) for k in ("kast", "kpr", "apr", "adr")):
        kpr, apr, kast = cur["kpr"], cur["apr"], cur["kast"]
        dpr = s["deaths"] / s["rounds"] if s["rounds"] else np.nan
        impact = 2.13 * kpr + 0.42 * apr - 0.41
        r2 = 0.0073 * kast + 0.3591 * kpr - 0.5329 * dpr + 0.2372 * impact + 0.0032 * cur["adr"] + 0.1587
    parts = [
        t("dc_head_wr", v=ufmt.fmt_pct(cur.get("win_rate", np.nan), 0), lo=lo, hi=hi),
        "K/D " + dc.fmt("kd", cur.get("kd")),
        "ADR " + dc.fmt("adr", cur.get("adr")),
        t("dash_kast", v=dc.fmt("kast", cur.get("kast"))),
        t("dash_rating", v=ufmt.fmt_ratio(r10) if pd.notna(r10) else "—"),
    ]
    if pd.notna(r2):
        parts.append(t("dc_rating2", v=ufmt.fmt_ratio(r2)))
    st.caption(" · ".join(parts), help=t("dc_rating2_help"))
    dc.show_grade(t, d.bench, "win_rate", cur.get("win_rate"))


def _score_row(t, d) -> None:
    """The three composite 0-100 scores: the number, the benchmark range bar
 ('слабо/средне/хорошо/отлично'), the delta to the previous window and a
 <details> of what each is made of. A score without data stays hidden - it
 is never guessed."""
    sc = d.data["scores"]
    prev = sc.get("prev") or {}

    def _delta(key: str):
        p = prev.get(key)
        v = sc.get(key)
        if (
            p is None or v is None or pd.isna(p) or pd.isna(v)
        ):
            return None
        return float(v) - float(p)

    with ul.grid(3, 210):
        for key, parts_id, bands_key in (
            ("aim", "aim_parts", "aim_err_deg"),
            ("utility", "utility_parts", "enemies_per_flash"),
            ("impact", "impact_parts", "open_wr_pct"),
        ):
            ucards.score_card(
                t, t(f"dc_score_{key}"), sc[key], delta=_delta(key),
                parts=[
                    {"label": t(f"dc_part_{p['part']}"), "value": p["value"],
                     "weight": p["weight"]}
                    for p in sc.get(parts_id, [])
                ],
                bands=dc.bench_of(d.bench, bands_key),
                footnote=t("dc_bench_note"),
            )


def _key_tiles(t, d, groups=None, *, show_note: bool = True) -> None:
    """The key-metric grid: 12 tiles in three groups (Aim / Impact / Общее),
 each with its unit, its adaptive delta (the last W matches against the
 W before them - never a missing delta at 8 matches) and its sparkline."""
    s = d.s
    delta = s.get("delta") or {}
    selected = set(groups) if groups else None
    for label, tiles in _KEY_GROUPS:
        if selected is not None and label not in selected:
            continue
        st.caption(f":material/label: {t(label)}")
        ucards.kpi_grid(
            [
                dc.kpi_dict(
                    t, mid, s["cur"].get(mid), delta=delta.get(mid),
                    spark=d.sparks.get(mid), spark_dates=d.spark_dates.get(mid),
                    bench_key=bk or "", bench=d.bench,
                )
                for mid, bk in tiles
            ]
        )
    if show_note:
        st.caption(dc.delta_note(t, s) + " · " + t("dc_bench_editable"))


def _performance_trend(t, d) -> None:
    """Four-metric chronological trend; index mode normalizes each series to its own median."""
    with ul.card():
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.markdown(f"**{t('dash_performance_trend')}**")
            st.space("stretch")
            st.segmented_control(
                t("dash_trend_mode"), ["index", "single"],
                format_func=lambda value: t(f"dash_trend_{value}"),
                key="dsh_overview_trend_mode", label_visibility="collapsed",
                default="index", width="content",
            )
            mode = st.session_state.get("dsh_overview_trend_mode", "index")
            metric = None
            if mode == "single":
                mids = ("rating", "kd", "adr", "kast")
                metric = st.selectbox(
                    t("dash_trend_metric"), mids,
                    format_func=lambda mid: t(agg.METRICS[mid]["label"]),
                    key="dsh_overview_trend_metric", label_visibility="collapsed",
                    width=150,
                )
        mids = (metric,) if metric else ("rating", "kd", "adr", "kast")
        fig = go.Figure()
        added = 0
        for mid in mids:
            tr = agg.trend(d.v, mid, 1)
            if not len(tr) or tr["value"].dropna().empty:
                continue
            values = pd.to_numeric(tr["value"], errors="coerce")
            median = float(values.median())
            if mode == "index":
                if not np.isfinite(median) or median == 0:
                    continue
                plotted = values / median * 100.0
            else:
                plotted = values
            color = theme.METRIC_COLOR.get(mid, theme.tok("primary"))
            spec = agg.METRICS[mid]
            custom = [
                [
                    pd.to_datetime(row.date).strftime("%d.%m.%y")
                    if pd.notna(row.date) else "—",
                    (map_display(str(row.map)) or str(row.map)) if pd.notna(row.map) else "—",
                    str(row.result or "—"),
                    spec["fmt"].format(float(row.value)) + spec["unit"]
                    if pd.notna(row.value) else "—",
                ]
                for row in tr.itertuples(index=False)
            ]
            fig.add_trace(go.Scatter(
                x=tr["i"], y=plotted, mode="lines+markers", name=t(spec["label"]),
                line=dict(color=color, width=2), marker=dict(size=5, color=color),
                customdata=custom,
                hovertemplate=(
                    "%{customdata[0]} · %{customdata[1]} · %{customdata[2]}<br>"
                    + t(spec["label"]) + ": %{customdata[3]}<extra></extra>"
                ),
            ))
            added += 1
        if not added:
            st.caption(t("dash_trend_empty"))
            return
        style_figure(
            fig, height=300, legend=(mode == "index"),
            y_title=t("dash_trend_index_axis") if mode == "index" else t(agg.METRICS[metric]["label"]),
            x_title=t("dash_trend_x"),
        )
        if mode == "index":
            fig.add_hline(y=100, line=dict(color=theme.tok("text-muted"), dash="dot", width=1))
        fig.update_xaxes(dtick=1 if len(d.v.matches) <= 20 else None)
        dc.render_chart(fig, "dsh_overview_performance", height=300)


def _open_map_filter(map_id: str) -> None:
    st.session_state["dsh_maps"] = [map_id]
    shell.go_page("maps")


def _open_all_maps() -> None:
    st.session_state["dsh_maps"] = []
    shell.go_page("maps")


def _map_performance(t, d) -> None:
    """Compact map summary: one shared header and dense, aligned rows."""
    with ul.card():
        with st.container(horizontal=True, vertical_alignment="center"):
            st.markdown(f"**:material/map: {t('dash_map_performance')}**")
            st.space("stretch")
            st.button(t("dash_map_view_all"), key="dsh_map_view_all", type="tertiary",
                      on_click=_open_all_maps, width="content")
        maps = agg.by_map(d.v)
        if not len(maps):
            st.caption(t("dash_map_no_data"))
            return
        maps = maps.sort_values("n", ascending=False).head(6)

        # Labels are shared by every row; avoid repeating large st.metric
        # blocks and nested bordered cards in this narrow dashboard column.
        header = st.columns([1.15, 0.72, 0.72, 0.28], gap="small")
        header[1].markdown(
            f'<div class="aa-map-perf-label">{html.escape(t("dash_rating"))}</div>',
            unsafe_allow_html=True,
        )
        header[2].markdown(
            f'<div class="aa-map-perf-label">{html.escape(t("dash_win_rate"))}</div>',
            unsafe_allow_html=True,
        )
        for index, row in enumerate(maps.itertuples(index=False)):
            raw = str(row.map) if pd.notna(row.map) else ""
            label = (map_display(raw) or raw) if raw else "—"
            n = int(row.n) if pd.notna(row.n) else 0
            rating = ufmt.fmt_ratio(row.rating) if pd.notna(row.rating) else "—"
            wr = ufmt.fmt_pct(row.win_rate, 0) if pd.notna(row.win_rate) else "—"
            cols = st.columns([1.15, 0.72, 0.72, 0.28], gap="small", vertical_alignment="center")
            cols[0].markdown(
                '<div class="aa-map-perf-name">' + html.escape(label) + '</div>'
                + '<div class="aa-map-perf-count">'
                + html.escape(t("dash_w_matches", n=ufmt.fmt_int(n))) + '</div>',
                unsafe_allow_html=True,
            )
            rating_badge = dc.grade_badge(t, d.bench, "rating", row.rating) if n >= agg.MIN_N_MATCHES and pd.notna(row.rating) else ""
            wr_badge = dc.grade_badge(t, d.bench, "win_rate", row.win_rate) if n >= agg.MIN_N_MATCHES and pd.notna(row.win_rate) else ""
            cols[1].markdown(
                '<div class="aa-map-perf-value">' + html.escape(rating) + '</div>' + rating_badge,
                unsafe_allow_html=True,
            )
            cols[2].markdown(
                '<div class="aa-map-perf-value">' + html.escape(wr) + '</div>' + wr_badge,
                unsafe_allow_html=True,
            )
            with cols[3]:
                st.button(
                    "↗", key=f"dsh_map_open_{raw}", help=t("dash_map_open", map=label),
                    on_click=_open_map_filter, args=(raw,), type="tertiary",
                    width="content", disabled=not raw,
                )
            if index < len(maps) - 1:
                st.markdown('<div class="aa-map-perf-divider"></div>', unsafe_allow_html=True)


def _insight_card(t, d) -> None:
    """WHAT TO TRAIN: the focus-of-the-week card on top, then 2-4 insight
 cards in a grid (numbers through the formatter; every card carries its n
 and a 'show on the chart' jump). The focus never repeats as the first
 insight ."""
    ins = d.data["insights"]
    focus = d.data["focus"]

    if focus:
        kw = _kw(t, focus["kw"])
        with ul.card():
            st.markdown(f"**:material/flag: {t('dc_focus_of_week')}**")
            st.markdown(t(focus["key"], **kw))
            hint = t(
                focus.get("hint") or "dhint_generic",
                **_kw(t, focus.get("hint_kw") or {}),
            )
            st.caption(f"{t('dash_train')} {hint}")
    cards = [one for one in ins if not (focus and one["kind"] == focus["kind"])]
    if not cards:
        if not focus:
            st.caption(t("dash_ins_none"))
        return
    with ul.grid(len(cards), ul.W_SMALL):
        for one in cards:
            kw = _kw(t, one["kw"])
            with ul.card():
                if one.get("low"):
                    st.caption(
                        f":material/hourglass_empty: {t(one['key'], **kw)} "
                        + t("dash_low_n", n=one["kw"].get("n"))
                    )
                    continue
                ucards.insight_card(
                    t, one, t(one["key"], **kw),
                    t(one.get("hint") or "dhint_generic",
                      **_kw(t, one.get("hint_kw") or {})),
                    n=one["kw"].get("n"), on_chart=_goto_chart,
                    chart_args=one.get("chart") or (None, None),
                )


def _goto_chart(tab, metric) -> None:
    """The 'show on the chart' jump: switch to the analysis page (and preset
 its trend metric), in a callback, so the picks apply on the next run."""
    from views.dashboard import goto_analysis

    if tab:
        goto_analysis(tab)
    if metric:
        st.session_state["dsh_trend_metric"] = metric


def _kw(t, kw: dict) -> dict:
    """An insight's kwargs rendered for display: every number through the
 formatter (- no raw float ever reaches a card), metric labels, maps
 and weapons through their dictionaries, directions translated."""
    import core.aggregate as a

    mid = kw.get("metric")
    m = a.METRICS.get(mid) if mid else None
    out = {}
    for k, v in kw.items():
        if k == "metric" and v in a.METRICS:
            out[k] = t(a.METRICS[v]["label"])
        elif k == "map":
            out[k] = map_display(str(v)) or str(v)
        elif k in ("band",):
            out[k] = t(f"flt_dist_{v}")
        elif k == "weapon":
            out[k] = ufmt.weapon_name(v)
        elif k == "side":
            out[k] = t("side_ct") if v == "CT" else t("side_t") if v == "T" else str(v)
        elif k in ("hi_side", "lo_side"):
            out[k] = str(v)
        elif k == "dir":
            out[k] = t(f"dc_{v}")
        elif k in ("kd",) and isinstance(v, (int, float)) and not pd.isna(v):
            out[k] = ufmt.fmt_ratio(v)
        elif k in ("cur", "prev") and m is not None and pd.notna(v):
            out[k] = m["fmt"].format(float(v)) + m["unit"]
        elif k == "delta" and m is not None and pd.notna(v):
            out[k] = dc.fmt_delta(str(mid), v)
        elif k == "rate" and pd.notna(v):
            out[k] = ufmt.fmt_pct(v, 1)
        elif k in ("n", "n_prev") and isinstance(v, int):
            out[k] = ufmt.fmt_int(v)
        else:
            out[k] = v
    return out


# one colour, on every page


def _why_lose(t, d) -> None:
    """The 'why I lose duels' bar: ONE horizontal 100%-stacked bar with every
 segment - including 'неопределённо' (it is a real share, not something
 to hide) - a legend, and the counters under it."""
    loss = d.data["loss"]
    with ul.card():
        st.markdown(f"**:material/help: {t('dc_why_lose')}**", help=t("dc_why_lose_help"))
        if not len(loss):
            st.caption(t("dash_dist_empty"))
            return
        labels = [t(f"dc_cause_{r['cause']}") for _, r in loss.iterrows()]
        fig = dc.share100_figure(
            t,
            [
                {
                    "name": lab,
                    "values": [float(r["share"])],
                    "n": [int(r["n"])],
                    "color": dc.cause_color(r["cause"]),
                }
                for (_, r), lab in zip(loss.iterrows(), labels, strict=True)
            ],
            rows=[t("dc_loss_share")],
            height=170,
        )
        dc.render_chart(fig, "dsh_why_lose")
        st.caption(
            " · ".join(
                f"{t(f'dc_cause_{r["cause"]}')} "
                f"{ufmt.fmt_pct(r['share'], 0)} (n={ufmt.fmt_int(r['n'])})"
                for _, r in loss.iterrows()
            )
        )
        cls = d.data.get("classified")
        if cls is not None and not pd.isna(cls):
            st.caption(t("dc_classifier_note") + " · " + t("dc_classified_share", v=ufmt.fmt_pct(cls * 100, 0)))


def _radar_card(t, d) -> None:
    """The profile radar: the current window against the previous one (the
 previous only when it exists - A15: the card has its title too)."""
    with ul.card():
        st.markdown(f"**:material/radar: {t('dc_profile_radar')}**", help=t("dc_radar_help"))
        prof = d.data["radar"]
        if not prof.get("cur"):
            st.caption(t("dash_dist_empty"))
            return
        labels = {
            "aim": t("dc_score_aim"),
            "utility": t("dc_score_utility"),
            "opening": t("dc_ax_opening"),
            "trades": t("dc_ax_trades"),
            "clutch": t("dc_ax_clutch"),
            "movement": t("dc_ax_movement"),
        }
        fig = dc.radar_figure(t, prof["cur"], prof.get("prev"), labels)
        dc.render_chart(fig, "dsh_radar")
        if d.s.get("n_prev"):
            st.caption(t("dc_radar_note", prev=d.s["n_prev"]))


def _bw_card(t, d) -> None:
    """The strong / weak sides: best and worst map, side and weapon by K/D,
 each with its n - and 'too few data' when nothing clears the threshold
 (never a bare dash)."""
    bw = agg.best_worst(d.v)
    with ul.card():
        st.markdown(f"**:material/swap_vert: {t('dash_bw')}**")
        st.caption(
            f":green[:material/arrow_upward: {t('dash_best')}] · "
            f":red[:material/arrow_downward: {t('dash_worst')}]"
        )
        for key, label in (("map", "map"), ("side", "dash_side"), ("weapon", "col_weapon")):
            best, worst = bw.get(key, (None, None))
            st.caption(t(label))
            if best is None and worst is None:
                st.markdown(f":gray-badge[:material/hourglass_empty: {t('dash_low_data')}]")
                continue
            st.markdown(f"{_badge(t, key, best, True)} {_badge(t, key, worst, False)}")
        st.caption(t("dash_bw_note", nm=agg.MIN_N_MATCHES, nd=agg.MIN_N_DUELS))


def _badge(t, key: str, cell, good: bool) -> str:
    if cell is None:
        return ":gray-badge[—]"
    lab = cell["label"]
    if key == "map":
        lab = map_display(lab) or lab
    elif key == "weapon":
        lab = ufmt.weapon_name(lab)
    n = (
        t("dash_dist_n", n=cell["n"]) if key == "weapon"
        else t("dash_w_matches", n=cell["n"])
    )
    color, icon = ("green", "arrow_upward") if good else ("red", "arrow_downward")
    return f":{color}-badge[:material/{icon}: {lab} · K/D {ufmt.fmt_ratio(cell['value'])} · {n}]"


def _form_card(t, d) -> None:
    """The form: compact W/L/T badges with the streak (pluralized)."""
    from views.dashboard import _RES_BADGE

    form = d.more["form"]
    with ul.card():
        st.markdown(f"**:material/flag: {t('dash_form')}**")
        badges = []
        for one in form["last"]:
            color, key = _RES_BADGE.get(one["result"] or "", ("gray", "dash_res_u"))
            badges.append(f":{color}-badge[{t(key)}]")
        if badges:
            st.markdown(" ".join(badges), help=t("dash_form_help"))
        line = t("dash_wlt", w=form["w"], l=form["l"], d=form["t"])
        if form["streak"]:
            res, n = form["streak"]
            from views.dash_common import lang as _lang

            lg = _lang()
            phrase = {
                "win": ufmt.n_wins(n, lg),
                "loss": ufmt.n_losses(n, lg),
                "tie": ufmt.n_ties(n, lg),
            }[res]
            line += " · " + t(f"dash_streak_{res}", s=phrase)
        st.caption(line)


def _records_card(t, d) -> None:
    """The personal records as a compact grid (value, map, date)."""
    recs = d.more["records"]
    if not recs:
        return
    with ul.card():
        st.markdown(f"**:material/emoji_events: {t('dash_records')}**")
        rows = []
        for r in recs:
            val = {
                "rating": "{:.2f}", "kills": "{:.0f}", "adr": "{:.0f}",
                "kast": "{:.0f}%", "hs_pct": "{:.0f}%",
                "win_streak": "{:.0f}",
            }[r["id"]].format(r["value"])
            where = ""
            if r["map"] is not None:
                when = pd.to_datetime(r["played_at"]).strftime("%d.%m.%y")
                where = f"{map_display(r['map']) or r['map']} · {when}"
            rows.append(
                {"label": t("dash_rec_" + r["id"]), "value_str": val,
                 "unit": "", "spark": [], "note": where or "—"}
            )
        ucards.kpi_grid(rows)



def render(d) -> None:
    """Draw the Overview page."""
    t = d.t
    _headline(t, d)
    st.caption(f"**:material/key: {t('dc_key_metrics')}**")
    _key_tiles(t, d, ("dash_g_overall",), show_note=False)
    cols = st.columns([2, 1], gap="medium")
    with cols[0]:
        _performance_trend(t, d)
    with cols[1]:
        _map_performance(t, d)
    _score_row(t, d)
    _insight_card(t, d)
    _key_tiles(t, d, ("dash_g_aim", "dash_g_impact"))
    with ul.grid(2):
        _why_lose(t, d)
        _radar_card(t, d)
    with ul.grid(2, ul.W_SMALL):
        _bw_card(t, d)
        _form_card(t, d)
    _records_card(t, d)
