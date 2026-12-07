"""The Dashboard's Duels tab: the win rate with its interval (by type / side /
map), who fired first and what each case costs, the win rate against the aim
error, by distance and weapon, the weapon-vs-weapon matrix, the duel time /
shot distributions, the flag shares and the lost-duel causes by map and side."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
from ui.charts import PAL, style_figure
from ui.format import map_name
from views import dash_common as dc


def _wr_headline(t, d) -> None:
    """The overall duel win rate with its Wilson interval + the by-type /
    by-side split."""
    dd = d.v.duels
    n, k = len(dd), int((dd["res"] == "kill").sum()) if len(dd) else 0
    c1, c2, c3 = st.columns([1, 1, 1], gap="small")
    with c1:
        wr = 100.0 * k / n if n else np.nan
        st.metric(t("dc_duel_wr"), f"{wr:.0f}%" if n else "—",
                  help=t("dc_duel_wr_help"), border=True)
    with c2:
        rows = agg.by_duel_type(d.v)
        txt = " · ".join(
            f"{t(f'dash_type_{r['type']}')}: {r['kd']:.2f}"
            for _, r in rows.iterrows() if pd.notna(r["kd"])
        )
        st.metric(t("dc_dtype"), txt or "—", help=t("dash_type_note"), border=True)
    with c3:
        sides = agg.by_side(d.v)
        txt = " · ".join(
            f"{r['side']}: {r['kd']:.2f}"
            for _, r in sides.iterrows() if pd.notna(r["kd"])
        )
        st.metric(t("dc_sides"), txt or "—", help=t("dc_side_split_help"), border=True)
    if n:
        st.caption(t("dc_wr_ci_line", note=dc.wilson_note(t, k, n)))


def _first_shooter(t, d) -> None:
    """4.2a: who fired first (bar) + the win rate of each case + the two
    headline counters."""
    cw = d.data["cond"]
    with st.container(border=True):
        st.markdown(f"**{t('dc_who_first')}**", help=t("dc_who_first_help"))
        rows = cw.get("by_first") or []
        if not rows:
            st.caption(t("dash_dist_empty"))
            return
        labels = {
            "me": t("first_me"), "opp": t("first_opponent"),
            "simultaneous": t("first_simultaneous"), "none": t("first_none"),
        }
        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                x=[labels.get(r["case"], r["case"]) for r in rows],
                y=[r["n"] for r in rows],
                marker_color=PAL["you"],
                customdata=[[r["wr"], r["n"]] for r in rows],
                hovertemplate=(
                    "%{x}: %{y} · WR %{customdata[0]:.0f}%<extra></extra>"
                ),
                showlegend=False,
            )
        )
        style_figure(fig, height=260, y_title=t("dash_dist_y"))
        st.plotly_chart(fig, width="stretch", key="dsh_first_n")
        # the win rate of every case with its interval
        fig2 = dc.bar_ci_figure(
            t,
            [
                {"first": labels.get(r["case"], r["case"]), "n": r["n"],
                 "wins": r["wins"], "wr": r["wr"]}
                for r in rows
            ],
            x_key="first",
        )
        st.plotly_chart(fig2, width="stretch", key="dsh_first_wr")
        wf = {r["case"]: r for r in rows}
        lost = int(wf.get("me", {}).get("lost_opened", 0)) if isinstance(
            wf.get("me", {}), dict
        ) else 0
        won = int(wf.get("opp", {}).get("won_answered", 0)) if isinstance(
            wf.get("opp", {}), dict
        ) else 0
        st.caption(
            t("dc_first_counters", lost=lost, won=won)
        )


def _err_bins(t, d) -> None:
    """4.2c: the win rate (and the kill share) per aim-error bin."""
    rows = (d.data["cond"].get("by_err")) or []
    with st.container(border=True):
        st.markdown(f"**{t('dc_wr_by_err')}**", help=t("dc_wr_by_err_help"))
        if not rows:
            st.caption(t("dash_dist_empty"))
            return
        names = {
            "e1": "<1°", "e13": "1–3°", "e36": "3–6°", "e6": ">6°",
        }
        fig = dc.bar_ci_figure(
            t,
            [
                {"first": names.get(r["bin"], r["bin"]), "n": r["n"],
                 "wins": r["wins"], "wr": r["wr"]}
                for r in rows
            ],
            x_key="first",
        )
        st.plotly_chart(fig, width="stretch", key="dsh_wr_err")
        st.caption(
            " · ".join(
                f"{names.get(r['bin'], r['bin'])}: {r['wr']:.0f}% (n={r['n']})"
                for r in rows if r["n"]
            )
        )


def _by_band_weapon(t, d) -> None:
    """4.2d: the win rate by distance band + the weapon-vs-weapon matrix
    (heatmap, only the pairs with enough duels)."""
    by_band = d.data["cond"].get("by_band") or []
    c1, c2 = st.columns([1, 1], gap="small")
    with c1:
        with st.container(border=True):
            st.markdown(f"**{t('dc_wr_by_band')}**")
            if not by_band:
                st.caption(t("dash_dist_empty"))
            else:
                fig = dc.bar_ci_figure(
                    t,
                    [
                        {"first": t(f"flt_dist_{r['band']}"), "n": r["n"],
                         "wins": r["wins"], "wr": r["wr"]}
                        for r in by_band
                    ],
                    x_key="first",
                )
                st.plotly_chart(fig, width="stretch", key="dsh_wr_band")
    with c2:
        _weapon_matrix(t, d)


def _weapon_matrix(t, d) -> None:
    """My weapon vs theirs (rows: mine; columns: theirs): the win rate, the
    cells under MIN_N_DUELS drawn transparent."""
    dd = d.v.duels
    with st.container(border=True):
        st.markdown(f"**{t('dc_weapons_matrix')}**", help=t("dc_weapons_matrix_help"))
        if not len(dd) or "ow" not in dd.columns or "w" not in dd.columns:
            st.caption(t("dc_matrix_none"))
            return
        e = dd[dd["w"].notna() & dd["ow"].astype(bool) & (dd["ow"] != "")]
        if not len(e):
            st.caption(t("dc_matrix_none"))
            return
        top = e["w"].value_counts().head(6).index.tolist()
        top_o = e["ow"].value_counts().head(6).index.tolist()
        e = e[e["w"].isin(top) & e["ow"].isin(top_o)]
        g = e.assign(_k=e["res"] == "kill").groupby(["w", "ow"]).agg(
            n=("res", "size"), wr=("_k", "mean")
        )
        z, text = [], []
        for w in top:
            zrow, trow = [], []
            for ow in top_o:
                if (w, ow) in g.index:
                    cell = g.loc[(w, ow)]
                    zrow.append(float(cell["wr"]) * 100.0 if cell["n"] >= 8 else np.nan)
                    trow.append(
                        f"{int(cell['n'])} · {100 * cell['wr']:.0f}%"
                    )
                else:
                    zrow.append(np.nan)
                    trow.append("0")
            z.append(zrow)
            text.append(trow)
        fig = go.Figure(
            go.Heatmap(
                z=z, x=[str(x).title() for x in top_o],
                y=[str(y).title() for y in top],
                text=text, texttemplate="%{text}",
                colorscale="RdYlGn", zmin=0, zmax=100,
                xgap=2, ygap=2,
                hovertemplate="%{y} → %{x}: %{text}<extra></extra>",
                colorbar=dict(title="%"),
            )
        )
        style_figure(fig, height=340, x_title=t("dc_their_weapon"), y_title=t("col_weapon"))
        st.plotly_chart(fig, width="stretch", key="dsh_matrix")
        st.caption(t("dc_matrix_note", n=8))


def _duration_shots(t, d) -> None:
    """The duel duration and the shots-per-duel distributions (median + IQR in
    the caption)."""
    dur = d.data["dist_dur"]
    dd = d.v.duels
    shots = pd.to_numeric(dd.get("sh"), errors="coerce").dropna() if len(dd) else []
    c1, c2 = st.columns(2, gap="small")
    with c1:
        with st.container(border=True):
            st.markdown(f"**{t('m_dur')}**", help=t("m_dur_help"))
            if not dur["n"]:
                st.caption(t("dash_dist_empty"))
            else:
                fig = dc.hist_figure(
                    t, dur["values"], " s", dur["median"], dur["p25"], dur["p75"],
                    dur["mean"],
                )
                style_figure(fig, height=250, x_title=f"{t('m_dur')}, с", y_title=t("dash_dist_y"))
                st.plotly_chart(fig, width="stretch", key="dsh_dur")
                st.caption(t("dc_med_iqr", med=f"{dur['median']:.2f}", p25=f"{dur['p25']:.2f}", p75=f"{dur['p75']:.2f}"))
    with c2:
        with st.container(border=True):
            st.markdown(f"**{t('col_my_shots')}**")
            if not len(shots):
                st.caption(t("dash_dist_empty"))
            else:
                fig = go.Figure()
                fig.add_trace(
                    go.Bar(
                        x=sorted({int(x) for x in shots}),
                        y=[int((shots == i).sum()) for i in sorted({int(x) for x in shots})],
                        marker_color=PAL["you"], showlegend=False,
                        hovertemplate="%{x} → %{y}<extra></extra>",
                    )
                )
                style_figure(fig, height=250, x_title=t("dc_shots_in_duel"), y_title=t("dash_dist_y"))
                st.plotly_chart(fig, width="stretch", key="dsh_shots")
                st.caption(t("dc_med_iqr", med=f"{np.median(shots):.0f}",
                             p25=f"{np.percentile(shots, 25):.0f}",
                             p75=f"{np.percentile(shots, 75):.0f}"))


def _flags_block(t, d) -> None:
    """The flag shares (no-scope / smoke / blind / wallbang / low confidence)
    and what each flag does to the win rate."""
    dd = d.v.duels
    with st.container(border=True):
        st.markdown(f"**{t('col_flags')}**", help=t("du_caption"))
        if not len(dd):
            st.caption(t("dash_dist_empty"))
            return
        flags = (
            ("ns", t("flag_noscope")), ("ts", t("flag_thrusmoke")),
            ("ab", t("flag_attackerblind")), ("pn", t("flag_penetrated")),
            ("lc", t("flag_lowconf")),
        )
        rows = []
        for key, label in flags:
            if key not in dd.columns:
                continue
            v = dd[key].dropna()
            if not len(v):
                continue
            on = dd[dd[key].fillna(False).astype(bool)]
            off = dd[~dd[key].fillna(False).astype(bool)]
            rows.append(
                {
                    "flag": label, "n": int(len(on)),
                    "share": 100.0 * len(on) / len(v),
                    "wr_on": 100.0 * (on["res"] == "kill").mean() if len(on) else np.nan,
                    "wr_off": 100.0 * (off["res"] == "kill").mean() if len(off) else np.nan,
                }
            )
        if not rows:
            st.caption(t("dash_dist_empty"))
            return
        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                y=[r["flag"] for r in rows], x=[r["share"] for r in rows],
                orientation="h", marker_color=PAL["ctx"],
                customdata=[[r["n"], r["wr_on"], r["wr_off"]] for r in rows],
                hovertemplate=(
                    "%{y}: %{x:.1f}% (n=%{customdata[0]}) · WR %{customdata[1]:.0f}%"
                    " (" + t("dc_without") + " %{customdata[2]:.0f}%)<extra></extra>"
                ),
                showlegend=False,
            )
        )
        fig.update_yaxes(autorange="reversed")
        style_figure(fig, height=250, x_title="%")
        st.plotly_chart(fig, width="stretch", key="dsh_flags")
        st.caption(
            " · ".join(
                f"{r['flag']}: {r['share']:.0f}% (n={r['n']})" for r in rows
            )
        )


def _loss_split(t, d) -> None:
    """The lost-duel causes by map and by side (the same exclusive rules)."""
    for which, frame, key in (
        ("dash_maps", d.data["loss_map"], "map"),
        ("dash_side", d.data["loss_side"], "s"),
    ):
        if not len(frame):
            continue
        st.markdown(f"**{t('dc_why_lose')} · {t(which)}**")
        groups = list(frame[frame["cause"] != "lowconf"].groupby(key))
        fig = go.Figure()
        for cause in ("blinded", "opponent_first", "bad_aim", "moving", "spray"):
            ys, labels = [], []
            for gname, g in groups:
                cell = g[g["cause"] == cause]
                tot = float(g["n"].sum())
                ys.append(100.0 * float(cell["n"].iloc[0]) / tot if len(cell) and tot else 0.0)
                labels.append(gname)
            disp = [map_name(str(x)) or str(x) for x in labels]
            fig.add_trace(
                go.Bar(
                    x=disp, y=ys, name=t(f"dc_cause_{cause}"),
                    hovertemplate="%{x}: %{y:.0f}%<extra></extra>",
                )
            )
        fig.update_layout(barmode="stack")
        style_figure(fig, height=300, y_title="%")
        st.plotly_chart(fig, width="stretch", key=f"dsh_loss_{key}")
    st.caption(t("dc_classifier_note"))


def _weapon_extras(v) -> dict:
    """The v4 per-weapon numbers from the weapons frame (medians / shares)."""
    out: dict[str, dict] = {}
    w = v.weapons
    if not len(w):
        return out
    g = w.groupby("w").agg(
        med_d=("med_d", "median"), med_s=("med_s", "median"),
        mov=("mov", "mean"), rsk=("rsk", "mean"), err_med=("err_med", "median"),
    )
    for gw in g.index:
        out[str(gw)] = {
            k: g.at[gw, k] for k in ("med_d", "med_s", "mov", "rsk", "err_med")
        }
    return out


def _breakdown(t, d) -> None:
    """One breakdown at a time (map / side / weapon / distance / duel type) in the
    app's own table: the kept block of the old page (a fragment: the switch
    redraws only this card)."""
    from ui import schema

    view = d.v
    with st.container(border=True):
        with st.container(horizontal=True, gap="small", vertical_alignment="center"):
            st.markdown(f"**{t('dash_breakdowns')}**", width="content")
            st.space("stretch")
            if st.session_state.get("dsh_break") not in ("map", "side", "weapon", "band", "type"):
                st.session_state["dsh_break"] = "map"
            st.segmented_control(
                t("dash_breakdowns"),
                ["map", "side", "weapon", "band", "type"],
                format_func=lambda b: t(f"dash_tab_{b}"),
                key="dsh_break",
                label_visibility="collapsed",
                persist_state="session",
                required=True,
            )
        if view is None or not len(view.matches):
            st.caption(t("dash_no_filters"))
            return
        which = st.session_state.get("dsh_break") or "map"
        got = _break_rows(t, view, which)
        if got is None:
            st.caption(t("dash_empty_tab"))
            return
        table_id, rows, icn, note = got
        schema.table(table_id, rows, key=f"dsh_tbl_{which}", icons=icn)
        if which != "side":
            st.caption(
                t("dash_break_note", tag=t("dash_low_tag"), nm=agg.MIN_N_MATCHES,
                  nd=agg.MIN_N_DUELS)
            )
        if note:
            st.caption(t(note))


def _break_rows(t, v, which: str):
    """(table id, rows, icons, note) of one breakdown, or None when it is empty."""
    from ui import icons

    def _num(col):
        return [None if pd.isna(x) else float(x) for x in col]

    def _low(label, low):
        return f"{label} · {t('dash_low_tag')}" if low else label

    if which == "map":
        rows = agg.by_map(v)
        if not len(rows):
            return None
        low = [int(n) < agg.MIN_N_MATCHES for n in rows["n"]]
        return "dash_maps", {
            "dlabel": [
                _low(map_name(m) or m, lo)
                for m, lo in zip(rows["map"], low, strict=True)
            ],
            "dmatches": _num(rows["n"]),
            "win_rate": _num(rows["win_rate"]),
            "rating": _num(rows["rating"]),
            "kdr": _num(rows["kd"]),
            "adr": _num(rows["adr"]),
            "kast": _num(rows["kast"]),
            "ct_round_win": _num(rows["ct_round_win"]),
            "t_round_win": _num(rows["t_round_win"]),
            "open_rate": _num(rows["open_win_pct"]),
            "low_raw": ["low" if lo else "" for lo in low],
        }, None, None
    if which == "side":
        rows = agg.by_side(v)
        if not len(rows):
            return None
        return "dash_sides", {
            "dlabel": list(rows["side"]),
            "side_raw": list(rows["side"]),
            "drounds": _num(rows["rounds"]),
            "round_win": _num(rows["round_win"]),
            "rating": _num(rows["rating"]),
            "kdr": _num(rows["kd"]),
            "adr": _num(rows["adr"]),
            "kast": _num(rows["kast"]),
            "clutch_wa": [
                f"{int(w)}/{int(a)}" if a else "—"
                for w, a in zip(rows["clutch_won"], rows["clutch_att"], strict=True)
            ],
            "clutch_sort": [
                w / a if a else None
                for w, a in zip(rows["clutch_won"], rows["clutch_att"], strict=True)
            ],
            "cs_pct": _num(rows["cs_pct"]),
            "open_rate": _num(rows["open_win_pct"]),
        }, None, None
    if which == "weapon":
        rows = agg.by_weapon(v)
        if not len(rows):
            return None
        extra = _weapon_extras(v)
        low = [int(n) < agg.MIN_N_DUELS for n in rows["duels"]]
        vals, labels, icn = icons.weapon_cells(list(rows["weapon"]))
        return "dash_weapons", {
            "weapon": vals,
            "weapon_disp": [
                _low(lab, lo) for lab, lo in zip(labels, low, strict=True)
            ],
            "dduels": _num(rows["duels"]),
            "kdr": _num(rows["kd"]),
            "hs_kills": _num(rows["hs_pct"]),
            "dfirst": _num(rows["first_pct"]),
            "open_rate": _num(rows["open_win_pct"]),
            "accuracy": _num(rows["accuracy"]),
            "w_err": _num([extra.get(w, {}).get("err_med") for w in rows["weapon"]]),
            "w_med_d": _num([extra.get(w, {}).get("med_d") for w in rows["weapon"]]),
            "w_mov": _num([extra.get(w, {}).get("mov") for w in rows["weapon"]]),
            "w_rsk": _num([extra.get(w, {}).get("rsk") for w in rows["weapon"]]),
            "low_raw": ["low" if lo else "" for lo in low],
        }, icn, None
    if which == "band":
        rows = agg.by_band(v)
        if not len(rows):
            return None
        low = [int(n) < agg.MIN_N_DUELS for n in rows["duels"]]
        return "dash_bands", {
            "dlabel": [
                _low(t(f"flt_dist_{b}"), lo)
                for b, lo in zip(rows["band"], low, strict=True)
            ],
            "dduels": _num(rows["duels"]),
            "kdr": _num(rows["kd"]),
            "hs_kills": _num(rows["hs_pct"]),
            "open_rate": _num(rows["open_win_pct"]),
            "aim_err": _num(rows["err_med"]),
            "duration": _num(rows["dur_med"]),
            "low_raw": ["low" if lo else "" for lo in low],
        }, None, "dash_band_note"
    rows = agg.by_duel_type(v)
    low = [
        tp != "trades" and int(n) < agg.MIN_N_DUELS
        for tp, n in zip(rows["type"], rows["duels"], strict=True)
    ]
    return "dash_types", {
        "dlabel": [
            _low(t(f"dash_type_{tp}"), lo)
            for tp, lo in zip(rows["type"], low, strict=True)
        ],
        "dduels": _num(rows["duels"]),
        "kdr": _num(rows["kd"]),
        "hs_kills": _num(rows["hs_pct"]),
        "open_rate": _num(rows["open_win_pct"]),
        "dtraded": _num(rows["traded"]),
        "low_raw": ["low" if lo else "" for lo in low],
    }, None, "dash_type_note"


def render(d) -> None:
    """Draw the Duels tab."""
    t = d.t
    _wr_headline(t, d)
    _first_shooter(t, d)
    _err_bins(t, d)
    _by_band_weapon(t, d)
    _duration_shots(t, d)
    _flags_block(t, d)
    _loss_split(t, d)
    _breakdown(t, d)
