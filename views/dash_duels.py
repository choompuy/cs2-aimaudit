"""The Dashboard's Duels page: the win rate with its interval, who fired first
(one card: the 100% bars per case with their intervals, the 3x2 outcome table
that sums to n and the significance line), the win-rate FACTORS forest
(who first / standing / error bins / distance / side), the weapon-CLASS
matrix, the duel time / shot distributions, the flag shares and the
lost-duel causes with a map / side / weapon switch ."""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import core.aggregate as agg
import ui.layout as ul
from ui import fmt as ufmt
from ui.charts import PAL, alpha, labeled_heatmap
from ui.fmt import map_display
from views import dash_common as dc

_LOSS_VIEWS = ("map", "side", "weapon")


def _wr_headline(t, d) -> None:
    """The overall duel win rate with its Wilson interval + the by-type /
 by-side K/D splits (each labelled - no truncated metric text)."""
    dd = d.v.duels
    n, k = len(dd), int((dd["res"] == "kill").sum()) if len(dd) else 0
    with ul.grid(3, 220):
        with ul.card():
            st.markdown(f"**{t('dc_duel_wr')}**", help=t("dc_duel_wr_help"))
            st.metric(
                t("dc_wr_of_duels"),
                ufmt.fmt_pct(100.0 * k / n, 1) if n else "—",
                help=dc.wilson_note(t, k, n) if n else t("dc_duel_wr_help"),
                border=False,
            )
            if n:
                st.caption(dc.wilson_note(t, k, n))
        with ul.card():
            st.markdown(f"**{t('dc_dtype')}**", help=t("dash_type_note"))
            rows = agg.by_duel_type(d.v)
            for _, r in rows.iterrows():
                if pd.notna(r["kd"]):
                    st.caption(
                        f"{t(f'dash_type_{r["type"]}')}: "
                        f"K/D {ufmt.fmt_ratio(r['kd'])} · n={ufmt.fmt_int(r['duels'])}"
                    )
        with ul.card():
            st.markdown(f"**{t('dc_sides')}** (K/D)", help=t("dc_side_split_help"))
            sides = agg.by_side(d.v)
            for _, r in sides.iterrows():
                if pd.notna(r["kd"]):
                    st.caption(
                        f"{r['side']}: K/D {ufmt.fmt_ratio(r['kd'])} · "
                        f"n={ufmt.fmt_int(r['n'])}"
                    )


def _first_shooter(t, d) -> None:
    """ONE card - the win rate KPI, one 100% bar per first-shooter
 case with its own interval, the 3x2 'who first x outcome' table (its sum
 is exactly n - simultaneous/none included) and the significance line."""
    cw = d.data["cond"]
    with ul.card():
        st.markdown(f"**{t('dc_who_first')}**", help=t("dc_who_first_help"))
        rows = cw.get("by_first") or []
        if not rows:
            st.caption(t("dash_dist_empty"))
            return
        dd = d.v.duels
        n, k = len(dd), int((dd["res"] == "kill").sum()) if len(dd) else 0
        base = 100.0 * k / n if n else None
        st.markdown(
            f"**{t('dc_wr_of_duels')}: "
            f"{ufmt.fmt_pct(base, 1) if base is not None else '—'}** "
            f"({dc.wilson_note(t, k, n) if n else '—'})"
        )
        from core.model import wilson_ci, share_diff_significant

        labels = {
            "me": t("first_me"), "opp": t("first_opponent"),
            "simultaneous": t("first_simultaneous"), "none": t("first_none"),
        }
        parts, bar_rows, table_rows = [], [], []
        me_row = next((r for r in rows if r["case"] == "me"), None)
        opp_row = next((r for r in rows if r["case"] == "opp"), None)
        for r in rows:
            case = r["case"]
            wins = 100.0 * r["wins"] / r["n"] if r["n"] else 0.0
            parts.append(
                {
                    "name": labels.get(case, case),
                    "values": [wins, 100.0 - wins],
                    "n": [r["n"], r["n"] - r["wins"]],
                    "color": PAL["win"] if case in ("me", "opp") else alpha(PAL["neutral"], 0.55),
                }
            )
            table_rows.append(
                {
                    "case": labels.get(case, case),
                    "kills": int(r["wins"]),
                    "deaths": int(r["n"] - r["wins"]),
                    "n": int(r["n"]),
                    "wr": r["wr"],
                }
            )
        fig = dc.share100_figure(
            t,
            [
                {"name": t("res_kill"), "values": [p["values"][0] for p in parts],
                 "n": [p["n"][0] for p in parts], "color": PAL["kill"]},
                {"name": t("res_death"), "values": [p["values"][1] for p in parts],
                 "n": [p["n"][1] for p in parts], "color": PAL["death"]},
            ],
            rows=[labels.get(r["case"], r["case"]) for r in rows],
            height=36 * len(rows) + 110,
        )
        dc.render_chart(fig, "dsh_first_wr")
        tbl = pd.DataFrame(table_rows)
        st.dataframe(
            tbl.assign(
                wr=[ufmt.fmt_pct(x, 0) if pd.notna(x) else "—" for x in tbl["wr"]],
            ).rename(columns={
                "case": t("dc_who_first_col"), "kills": t("res_kill"),
                "deaths": t("res_death"), "n": "n", "wr": t("dc_wr_short"),
            }).set_index(t("dc_who_first_col")),
            width="stretch", hide_index=False,
        )
        lost = int((me_row or {}).get("lost_opened", 0))
        won = int((opp_row or {}).get("won_answered", 0))
        st.caption(t("dc_first_counters", lost=lost, won=won))
        if me_row and opp_row and base is not None:
            sig = share_diff_significant(
                me_row["wins"], me_row["n"], opp_row["wins"], opp_row["n"]
            )
            pp = me_row["wr"] - opp_row["wr"] if pd.notna(me_row["wr"]) and pd.notna(opp_row["wr"]) else np.nan
            if sig is None:
                st.caption(t("dc_wr_no_data"))
            elif sig:
                st.caption(t("dc_first_sig", pp=ufmt.fmt_signed(pp, 1)))
            else:
                st.caption(t("dc_first_not_sig", n=me_row["n"] + opp_row["n"]))


def _factors_forest(t, d) -> None:
    """The win-rate factors as ONE forest: who fired first, standing vs
 moving, the aim-error bins, the distance bands and the side - a dot with
 its interval per row, the overall rate as the base line, n on the right,
 small-n rows dimmed."""
    cw = d.data["cond"]
    dd = d.v.duels
    if not len(dd):
        st.caption(t("dash_dist_empty"))
        return
    n, k = len(dd), int((dd["res"] == "kill").sum()) if len(dd) else 0
    base = 100.0 * k / n if n else None
    rows = []

    def _row(label, r):
        if r.get("n"):
            rows.append(
                {"label": label, "n": r["n"], "wins": r.get("wins", r.get("k", 0)),
                 "wr": r.get("wr", r.get("acc"))}
            )

    labels = {
        "me": t("first_me"), "opp": t("first_opponent"),
        "simultaneous": t("first_simultaneous"), "none": t("first_none"),
    }
    for r in cw.get("by_first") or []:
        _row(labels.get(r["case"], r["case"]), r)
    sn, sk, swr = cw["standing"]
    mn, mk, mwr = cw["moving"]
    _row(t("dc_wr_standing"), {"n": sn, "wins": sk, "wr": swr})
    _row(t("dc_wr_moving"), {"n": mn, "wins": mk, "wr": mwr})
    names = {"e1": "<1°", "e13": "1–3°", "e36": "3–6°", "e6": ">6°"}
    for r in cw.get("by_err") or []:
        _row(t("dc_err_bin", b=names.get(r["bin"], r["bin"])), r)
    for r in cw.get("by_band") or []:
        _row(t(f"flt_dist_{r['band']}"), r)
    if "s" in dd.columns:
        for side in ("CT", "T"):
            part = dd[dd["s"] == side]
            kk = int((part["res"] == "kill").sum())
            _row(side, {"n": len(part), "wins": kk,
                        "wr": 100.0 * kk / len(part) if len(part) else np.nan})
    if not rows:
        st.caption(t("dash_dist_empty"))
        return
    fig = dc.forest_figure(
        t, rows, base=base, base_label=t("dc_base_wr", v=ufmt.fmt_pct(base, 0) if base else ""),
        height=None,
    )
    dc.render_chart(fig, "dsh_factors")
    dc.card_footer(t("dc_forest_note", n=agg.MIN_N_DUELS))


def _weapon_matrix(t, d) -> None:
    """My weapon CLASS vs theirs: the individual pairs are too thin -
 the classes (rifle / AWP / SMG / pistol / ...) keep enough duels per cell.
 n in every cell, the small-n cells dimmed."""
    from core.model import weapon_class

    dd = d.v.duels
    with ul.card():
        st.markdown(f"**{t('dc_weapons_matrix')}**", help=t("dc_weapons_matrix_help"))
        if not len(dd) or "w" not in dd.columns:
            st.caption(t("dc_matrix_none"))
            return
        e = dd[dd["w"].notna()].copy()
        if "ow" not in e.columns:
            st.caption(t("dc_matrix_none"))
            return
        e["oc"] = e["ow"].map(lambda w: weapon_class(w) if w else "other")
        e = e[e["oc"] != "other"]
        e = e[e["c"].notna() & (e["c"] != "other")]
        if not len(e):
            st.caption(t("dc_matrix_none"))
            return
        order = [c for c in ("rifle", "sniper", "smg", "pistol", "shotgun", "lmg")
                 if c in set(e["c"]) | set(e["oc"])]
        g = e.assign(_k=e["res"] == "kill").groupby(["c", "oc"]).agg(
            n=("res", "size"), wr=("_k", "mean")
        )
        z, text, dim = [], [], []
        for mine in order:
            zrow, trow, drow = [], [], []
            for theirs in order:
                if (mine, theirs) in g.index:
                    cell = g.loc[(mine, theirs)]
                    zrow.append(float(cell["wr"]) * 100.0)
                    trow.append(
                        f"{ufmt.fmt_int(cell['n'])} · "
                        f"{ufmt.fmt_pct(100.0 * cell['wr'], 0)}"
                    )
                    drow.append(int(cell["n"]) < agg.MIN_N_DUELS)
                else:
                    zrow.append(np.nan)
                    trow.append("")
                    drow.append(False)
            z.append(zrow)
            text.append(trow)
            dim.append(drow)
        fig = labeled_heatmap(
            z, x=[t(f"wc_{c}") for c in order], y=[t(f"wc_{c}") for c in order],
            text=text, dim=dim, height=320,
        )
        fig.update_xaxes(title_text=t("dc_their_weapon"))
        fig.update_yaxes(title_text=t("col_weapon"))
        dc.render_chart(fig, "dsh_matrix")
        dc.card_footer(t("dc_matrix_note", n=agg.MIN_N_DUELS))


def _duration_shots(t, d) -> None:
    """The duel duration and the shots-per-duel distributions: two small
 histograms side by side, the seconds labelled one way."""
    dur = d.data["dist_dur"]
    dd = d.v.duels
    shots = pd.to_numeric(dd.get("sh"), errors="coerce").dropna() if len(dd) else []
    with ul.grid(2):
        with ul.card():
            st.markdown(f"**{t('m_dur')}**", help=t("m_dur_help"))
            if not dur["n"]:
                st.caption(t("dash_dist_empty"))
            else:
                fig = dc.hist_figure(
                    t, dur["values"], " s", dur["median"], dur["p25"], dur["p75"],
                    dur["mean"], height=230,
                )
                fig.update_xaxes(title_text=f"{t('m_dur')}, s")
                fig.update_yaxes(title_text=t("dash_dist_y"))
                dc.render_chart(fig, "dsh_dur", height=230)
                dc.card_footer(t("dc_med_iqr", med=ufmt.fmt_s(dur["median"]),
                                 p25=ufmt.fmt_s(dur["p25"]),
                                 p75=ufmt.fmt_s(dur["p75"])))
        with ul.card():
            st.markdown(f"**{t('col_my_shots')}**")
            if not len(shots):
                st.caption(t("dash_dist_empty"))
            else:
                uniq = sorted({int(x) for x in shots})
                fig = go.Figure()
                fig.add_trace(
                    go.Bar(
                        x=uniq,
                        y=[int((shots == i).sum()) for i in uniq],
                        marker_color=PAL["neutral"], showlegend=False,
                        hovertemplate="%{x} → %{y}<extra></extra>",
                    )
                )
                fig.update_xaxes(title_text=t("dc_shots_in_duel"), dtick=1)
                fig.update_yaxes(title_text=t("dash_dist_y"))
                dc.render_chart(fig, "dsh_shots", height=230)
                dc.card_footer(t("dc_med_iqr", med=ufmt.fmt_int(np.median(shots)),
                                 p25=ufmt.fmt_int(np.percentile(shots, 25)),
                                 p75=ufmt.fmt_int(np.percentile(shots, 75))))


def _flags_block(t, d) -> None:
    """The flag shares (no-scope / smoke / blind / wallbang / low confidence)
 and what each flag does to the win rate - compact bars with their n."""
    dd = d.v.duels
    with ul.card():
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
            if not len(v) or (key == "lc" and st.session_state.get("dsh_nolow", True)):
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
                orientation="h", marker_color=PAL["neutral"],
                customdata=[[r["n"], r["wr_on"], r["wr_off"]] for r in rows],
                hovertemplate=(
                    "%{y}: %{x:.1f}% (n=%{customdata[0]}) · WR %{customdata[1]:.0f}%"
                    " (" + t("dc_without") + " %{customdata[2]:.0f}%)<extra></extra>"
                ),
                showlegend=False,
            )
        )
        fig.update_yaxes(autorange="reversed", automargin=True)
        fig.update_xaxes(title_text="%")
        dc.render_chart(fig, "dsh_flags", height=250)
        dc.card_footer(
            " · ".join(
                f"{r['flag']}: {ufmt.fmt_pct(r['share'], 1)} (n={ufmt.fmt_int(r['n'])})"
                for r in rows
            )
        )


def _loss_split(t, d) -> None:
    """The lost-duel causes in ONE card with a switch (maps / sides / weapons):
 every bar is 100% of THAT group's losses (the 'неопределённо' segment
 included - so the classified shares never hide the rest), the n rides
 above each bar and every map shows."""
    frames = {"map": d.data["loss_map"], "side": d.data["loss_side"],
              "weapon": d.data.get("loss_weapon")}
    with ul.card():
        st.markdown(f"**{t('dc_why_lose')}**", help=t("dc_why_lose_help"))
        if st.session_state.get("dsh_loss_view") not in _LOSS_VIEWS:
            st.session_state["dsh_loss_view"] = "map"
        st.segmented_control(
            t("dc_split_by"),
            list(_LOSS_VIEWS),
            format_func=lambda v: t(f"dash_tab_{v}"),
            key="dsh_loss_view",
            label_visibility="collapsed",
            persist_state="session",
            required=True,
        )
        which = st.session_state.get("dsh_loss_view", "map")
        frame = frames.get(which)
        if frame is None or not len(frame):
            st.caption(t("dash_dist_empty"))
            dc.card_footer(t("dc_classifier_note"))
            return
        key = {"map": "map", "side": "s", "weapon": "w"}[which]
        if key not in frame.columns:
            st.caption(t("dash_dist_empty"))
            dc.card_footer(t("dc_classifier_note"))
            return
        groups = [gname for gname, _ in frame.groupby(key, sort=True)]
        causes = ("blinded", "opponent_first", "bad_aim", "moving", "spray",
                  "lowconf")
        disp = []
        if which == "map":
            disp = [map_display(str(x)) or str(x) for x in groups]
        elif which == "weapon":
            disp = [ufmt.weapon_name(x) for x in groups]
        else:
            disp = [str(x) for x in groups]
        parts, ns = [], []
        for cause in causes:
            vals, cn = [], []
            for gname in groups:
                g = frame[frame[key] == gname]
                tot = float(g["n"].sum())
                cell = g[g["cause"] == cause]
                vals.append(100.0 * float(cell["n"].iloc[0]) / tot
                            if len(cell) and tot else 0.0)
                cn.append(int(cell["n"].iloc[0]) if len(cell) else 0)
            parts.append(
                {
                    "name": t(f"dc_cause_{cause}"),
                    "values": vals, "n": cn,
                    "color": dc.cause_color(cause),
                }
            )
        for gname in groups:
            g = frame[frame[key] == gname]
            ns.append(int(g["n"].sum()))
        fig = dc.share100_figure(
            t, parts, rows=[f"{d} · n={n}" for d, n in zip(disp, ns, strict=True)],
            height=34 * len(groups) + 120,
        )
        dc.render_chart(fig, f"dsh_loss_{which}")
        cls = d.data.get("classified")
        dc.card_footer(
            t("dc_classifier_note")
            + (
                " · " + t("dc_classified_share",
                          v=ufmt.fmt_pct(cls * 100, 0))
                if cls is not None and not pd.isna(cls) else ""
            )
        )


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
 app's own table (a fragment: the switch redraws only this card)."""
    from ui import schema

    view = d.v
    with ul.card():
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
                _low(map_display(m) or m, lo)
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
    """Draw the Duels page."""
    t = d.t
    _wr_headline(t, d)
    _first_shooter(t, d)
    _factors_forest(t, d)
    _weapon_matrix(t, d)
    _duration_shots(t, d)
    _flags_block(t, d)
    _loss_split(t, d)
    _breakdown(t, d)
