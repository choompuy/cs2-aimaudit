"""The Dashboard's Overview tab: the headline line, the three composite scores
(Aim / Utility / Impact 0-100, transparently built from benchmarks.json), the
key metric cards with their context, the WHAT-TO-TRAIN engine, the profile
radar, the why-I-lose-duels stacked bar, the best / worst card and the recent
matches."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
from ui import schema
from ui.charts import style_figure
from ui.format import map_name
from views import dash_common as dc


def _headline(t, d) -> None:
    """The player line: n / win rate (with its interval) / K/D / ADR / KAST /
    Rating 1.0 (+ the approximate 2.0 beside it, never replacing it)."""
    from core.model import wilson_ci

    v, s = d.v, d.s
    cur = s["cur"]
    won = int(v.matches["result"].eq("win").sum())
    known = int(v.matches["result"].notna().sum())
    lo, hi = wilson_ci(won, known) if known else (np.nan, np.nan)
    # Rating 2.0, the community approximation (reverse-engineered weights):
    # 0.0073*KAST + 0.3591*KPR - 0.5329*DPR + 0.2372*Impact + 0.0032*ADR + 0.1587,
    # Impact = 2.13*KPR + 0.42*APR - 0.41 (HLTV's own published impact formula)
    r10 = cur.get("rating")
    r2 = np.nan
    if all(pd.notna(cur.get(k)) for k in ("kast", "kpr", "apr", "adr")):
        kpr, apr, kast = cur["kpr"], cur["apr"], cur["kast"]
        dpr = s["deaths"] / s["rounds"] if s["rounds"] else np.nan
        impact = 2.13 * kpr + 0.42 * apr - 0.41
        r2 = 0.0073 * kast + 0.3591 * kpr - 0.5329 * dpr + 0.2372 * impact + 0.0032 * cur["adr"] + 0.1587
    parts = [
        t("dc_head_wr", v=f"{cur.get('win_rate', np.nan):.0f}%", lo=lo, hi=hi),
        t("dash_kast", v=f"{cur.get('kast', np.nan):.0f}%"),
        t("dash_rating", v=f"{r10:.2f}" if pd.notna(r10) else "—"),
    ]
    if pd.notna(r2):
        parts.append(t("dc_rating2", v=f"{r2:.2f}"))
    st.markdown("**" + t("dc_head", n=s["n"], r=int(s["rounds"]), du=s["duels_n"]) + "**")
    st.caption(" · ".join(parts), help=t("dc_rating2_help"))


def _score_row(t, d) -> None:
    """The three composite 0-100 scores with a popover of what they are made of.
    A score without data stays hidden - it is never guessed."""
    sc = d.data["scores"]

    def _card(name: str, value, parts, weights_label: str) -> None:
        if value is None or pd.isna(value):
            st.metric(name, "—", help=t("dc_score_nodata"))
            return
        rows = "\n".join(
            f"- {t(f'dc_part_{p["part"]}')} ({p['weight'] * 100:.0f}%): "
            f"{p['value']:.0f}/100"
            for p in parts
        ) if parts else ""
        st.metric(
            name,
            f"{value:.0f}",
            help=t("dc_score_help", name=name) + "\n\n" + rows
            + "\n\n" + weights_label,
            border=True,
        )

    c1, c2, c3 = st.columns(3, gap="small")
    with c1:
        _card(t("dc_score_aim"), sc["aim"], sc["aim_parts"],
              t("dc_bench_note"))
    with c2:
        q = sc["utility_quality"]
        qty = sc["utility_quantity"]
        _card(
            t("dc_score_utility"),
            sc["utility"],
            sc["utility_parts"],
            t("dc_util_split", q="—" if pd.isna(q) else f"{q:.0f}",
              n="—" if pd.isna(qty) else f"{qty:.0f}"),
        )
    with c3:
        _card(t("dc_score_impact"), sc["impact"], sc["impact_parts"],
              t("dc_bench_note"))


def _key_tiles(t, d) -> None:
    """The key metric cards: the value with its unit, the delta to the previous
    window, the sparkline and the benchmark grade in the tooltip."""
    tiles = (
        ("aim_err", "aim_err_deg"),
        ("onhead", "onhead_pct"),
        ("first_acc", "first_acc_pct"),
        ("cs_pct", "cs_pct"),
        ("open_win_pct", "open_wr_pct"),
        ("traded_pct", "traded_pct"),
    )
    cur, prev = d.s["cur"], d.s["prev"]
    has_prev = d.s["n_prev"] > 0
    for mid, bench_key in tiles:
        delta = (
            float(cur[mid]) - float(prev[mid])
            if has_prev and pd.notna(cur.get(mid)) and pd.notna(prev.get(mid))
            else None
        )
        dc.tile(
            t, mid, cur.get(mid), delta=delta, spark=d.sparks.get(mid),
            bench_key=bench_key, bench=d.bench,
        )
    st.caption(
        t("dc_tile_note", nm=agg.MIN_WINDOW_MATCHES)
        + " · " + t("dc_bench_editable")
    )


def _insight_card(t, d) -> None:
    """WHAT TO TRAIN: the 8-rule engine's findings - the effect, its n, a train
    hint and a jump to the chart - plus the focus-of-the-week on top."""
    ins = d.data["insights"]
    focus = d.data["focus"]
    with st.container(border=True):
        st.markdown(f"**:material/fitness_center: {t('dc_train_title')}**")
        if focus:
            st.markdown(
                t("dc_focus_of_week") + ": **"
                + t(focus["key"], **_kw(t, focus["kw"])) + "**"
            )
        if not ins:
            st.caption(t("dash_ins_none"))
            return
        for one in ins:
            kw = _kw(t, one["kw"])
            good = bool(one.get("good"))
            if one.get("low"):
                st.caption(
                    f":material/hourglass_empty: {t(one['key'], **kw)} "
                    + t("dash_low_n", n=one["kw"].get("n"))
                )
                continue
            icon = ":material/trending_up:" if good else ":material/trending_down:"
            color = "green" if good else "red"
            hint = t(
                one.get("hint") or "dhint_generic", **_kw(t, one.get("hint_kw") or {})
            )
            st.markdown(f":{color}[{icon}] **{t(one['key'], **kw)}**")
            st.caption(f"{t('dash_train')} {hint} · n={one['kw'].get('n')}")
            tab, metric = one.get("chart") or (None, None)
            if tab or metric:
                st.button(
                    t("dc_show_on_chart"), key=f"dins_goto_{one['kind']}",
                    icon=":material/insights:", type="tertiary",
                    on_click=_goto_chart, args=(tab, metric),
                )


def _goto_chart(tab, metric) -> None:
    """The 'show on the chart' jump: switch the Dashboard tab (and the trend
    metric), like the repo's own tab switches - in a callback, so the widget
    picks apply on the next run."""
    if tab:
        st.session_state["dsh_tab"] = tab
    if metric:
        st.session_state["dsh_trend_metric"] = metric


def _kw(t, kw: dict) -> dict:
    """An insight's kwargs rendered for display (metric labels, maps, numbers)."""
    import core.aggregate as a

    out = {}
    for k, v in kw.items():
        if k == "metric" and v in a.METRICS:
            out[k] = t(a.METRICS[v]["label"])
        elif k == "map":
            out[k] = map_name(str(v)) or str(v)
        elif k in ("band",):
            out[k] = t(f"flt_dist_{v}")
        elif k == "weapon":
            out[k] = str(v).title()
        else:
            out[k] = v
    return out


def _why_lose(t, d) -> None:
    """The stacked 'why I lose duels' bar (the exclusive-cause classifier)."""
    loss = d.data["loss"]
    with st.container(border=True):
        st.markdown(f"**:material/help: {t('dc_why_lose')}**", help=t("dc_why_lose_help"))
        if not len(loss):
            st.caption(t("dash_dist_empty"))
            return
        labels = [t(f"dc_cause_{r['cause']}") for _, r in loss.iterrows()]
        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                x=[t("dc_loss_share")],
                y=list(loss["share"]),
                marker_color=[_cause_color(c) for c in loss["cause"]],
                customdata=list(zip(labels, loss["n"], strict=True)),
                hovertemplate="%{customdata[0]}: %{y:.0f}% (n=%{customdata[1]})<extra></extra>",
                showlegend=False,
            )
        )
        style_figure(fig, height=240, y_title=t("dc_share_title"))
        st.plotly_chart(fig, width="stretch", key="dsh_why_lose")
        st.markdown(
            " · ".join(
                f"{t(f'dc_cause_{r["cause"]}')} {r['share']:.0f}% (n={int(r['n'])})"
                for _, r in loss.iterrows()
            )
        )
        st.caption(t("dc_classifier_note"))


def _cause_color(cause: str) -> str:
    import theme
    from ui.charts import CHART_COLORS, PAL

    return {
        "blinded": CHART_COLORS[4 % len(CHART_COLORS)],
        "opponent_first": PAL["ctx"],
        "bad_aim": PAL["bad"],
        "moving": theme.tok("warning"),
        "spray": theme.tok("chart-grid"),
        "lowconf": theme.tok("border-strong"),
    }.get(cause, PAL["ctx"])


def _radar_card(t, d) -> None:
    """The profile radar: the current window against the previous one."""
    with st.container(border=True):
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
        st.plotly_chart(fig, width="stretch", key="dsh_radar")
        st.caption(t("dc_radar_note", prev=d.s["n_prev"]))


def _bw_card(t, d) -> None:
    """The strong / weak sides: best and worst map, side and weapon by K/D."""
    bw = agg.best_worst(d.v)
    with st.container(border=True):
        st.markdown(f"**:material/swap_vert: {t('dash_bw')}**")
        st.caption(
            f":green[:material/arrow_upward: {t('dash_best')}] · "
            f":red[:material/arrow_downward: {t('dash_worst')}]"
        )
        for key, label in (("map", "map"), ("side", "dash_side"), ("weapon", "col_weapon")):
            best, worst = bw.get(key, (None, None))
            st.caption(t(label))
            if best is None and worst is None:
                st.markdown(":gray-badge[—]")
                continue
            st.markdown(f"{_badge(t, key, best, True)} {_badge(t, key, worst, False)}")
        st.caption(t("dash_bw_note", nm=agg.MIN_N_MATCHES, nd=agg.MIN_N_DUELS))


def _badge(t, key: str, cell, good: bool) -> str:
    if cell is None:
        return ":gray-badge[—]"
    lab = cell["label"]
    if key == "map":
        lab = map_name(lab) or lab
    elif key == "weapon":
        lab = str(lab).title()
    n = (
        t("dash_dist_n", n=cell["n"]) if key == "weapon"
        else t("dash_w_matches", n=cell["n"])
    )
    color, icon = ("green", "arrow_upward") if good else ("red", "arrow_downward")
    return f":{color}-badge[:material/{icon}: {lab} · K/D {cell['value']:.2f} · {n}]"


def _recent(t, d) -> None:
    """The recent matches (the app's grid; a row click opens that match)."""
    v = d.v
    with st.container(border=True):
        st.markdown(f"**:material/history: {t('dash_recent')}**")
        rows = v.matches.iloc[::-1].reset_index(drop=True)  # newest first
        rating = agg._rating_rows(rows)
        kast = [
            100.0 * k / r if pd.notna(k) and pd.notna(r) and r > 0 else None
            for k, r in zip(rows["kast_rounds"], rows["rounds"], strict=True)
        ]

        def _i(x) -> str:
            return "—" if pd.isna(x) else f"{int(x)}"

        dates = pd.to_datetime(rows["played_at"])
        ids = [str(x) for x in rows["demo_id"]]

        def _score(sc, r) -> str:
            a, b = (sc[0], sc[1]) if sc else (0, 0)
            return f"{a}:{b} · {t(f'mt_result_{r}')}" if r else "—"

        cells = {
            "mmap": [map_name(m) or m or "—" for m in rows["map"]],
            "mdate": [dt.strftime("%d.%m.%y %H:%M") for dt in dates],
            "date_sort": [-dt.timestamp() for dt in dates],
            "mscore": [_score(sc, r) for sc, r in zip(rows["score"], rows["result"], strict=True)],
            "result_raw": [str(r or "") for r in rows["result"]],
            "kda": [
                f"{_i(k)} / {_i(dd)} / {_i(a)}"
                for k, dd, a in zip(
                    rows["kills"], rows["deaths"], rows["assists"], strict=True
                )
            ],
            "kda_sort": [None if pd.isna(x) else float(x) for x in rows["kills"]],
            "rating": [None if pd.isna(x) else float(x) for x in rating],
            "adr": [None if pd.isna(x) else float(x) for x in rows["adr"]],
            "kast": [None if x is None else float(x) for x in kast],
            "hs_kills": [None if pd.isna(x) else float(x) for x in rows["hs_pct"]],
            "aim_err": [None if pd.isna(x) else float(x) for x in rows["aim_err"]],
            "duration": [None if pd.isna(x) else float(x) for x in rows["duration"]],
            "demo_id": ids,
        }

        def _open(i: int) -> None:
            if 0 <= int(i) < len(ids):
                st.session_state["dsh_open_id"] = ids[int(i)]

        schema.table("dash_recent", cells, key="dsh_recent", on_click=_open, row_keys=ids)
        st.caption(t("dash_recent_note"))


def render(d) -> None:
    """Draw the Overview tab."""
    t = d.t
    _headline(t, d)
    _score_row(t, d)
    _key_tiles(t, d)
    c1, c2 = st.columns([3, 2], gap="small")
    with c1:
        _insight_card(t, d)
    with c2:
        _why_lose(t, d)
    c3, c4, c5 = st.columns([2, 2, 2], gap="small")
    with c3:
        _radar_card(t, d)
    with c4:
        _bw_card(t, d)
    with c5:
        _form_card(t, d)
    _recent(t, d)
    from views.dashboard import _summary_tiles

    with st.expander(f"**:material/grid_view: {t('all_metrics')}**"):
        _summary_tiles(t, d)


def _form_card(t, d) -> None:
    """The form, the personal records and the role of the view."""
    from views.dashboard import _RES_BADGE

    form = d.more["form"]
    with st.container(border=True, height="stretch"):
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
            line += " · " + t(f"dash_streak_{res}", n=n)
        st.caption(line)
        role = d.data.get("role")
        if role:
            st.caption(t("dc_role_line", role=t(f"dc_role_{role}"))
                       + " " + t(f"dc_role_{role}_why"))
        if not d.more["records"]:
            return
        st.markdown(f"**{t('dash_records')}**")
        for r in d.more["records"]:
            val = {
                "rating": "{:.2f}", "kills": "{:.0f}", "adr": "{:.0f}",
                "kast": "{:.0f}%", "hs_pct": "{:.0f}%",
                "win_streak": "{:.0f}",
            }[r["id"]].format(r["value"])
            where = ""
            if r["map"] is not None:
                when = pd.to_datetime(r["played_at"]).strftime("%d.%m.%y")
                where = f" · {map_name(r['map']) or r['map']} · {when}"
            st.markdown(f"{t('dash_rec_' + r['id'])}: **{val}**{where}")
