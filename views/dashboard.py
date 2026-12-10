"""The Dashboard pages' shared shell: cross-match aggregates for the saved
player, over the cached per-match summaries (core/matchstats) - the pages
themselves never parse a demo. Matches without a usable summary are recomputed
on a background thread (aggqueue).

Every analysis page (Обзор / Стрельба / Дуэли / Утилити / Импакт /
Карты / Прогресс) runs through render_page(ctx, tab):

- the header row: the player picker, the library line and the CSV export, with
 the background queue's progress under it (the sidebar holds only the
 navigation and the language);
- the PAGE-LEVEL filter row: the side segmented control, the period, a
 'Фильтры ' popover with the rest (maps / source / weapon / class / duel
 type / distance / exclude multi-target) and ONE counts line - the only place
 the matches / rounds / duels numbers appear ;
- then the tab module's render(dc).

The filters hold their session keys (dsh_*) across pages and are mirrored
into the URL (?dfs&dfp&...), so a page link carries the whole view ."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace

import html
import pandas as pd
import streamlit as st

import aggqueue
import core
import core.aggregate as agg
import core.dashagg as dsg
import shell
import state
import store
from ui import fmt as ufmt
from ui.fmt import map_display
from views import (
    dash_duels,
    dash_impact,
    dash_maps,
    dash_overview,
    dash_progress,
    dash_shooting,
    dash_utility,
)
from views.dash_common import t_of

_RES_BADGE = {"win": ("green", "dash_res_w"), "loss": ("red", "dash_res_l"),
              "tie": ("gray", "dash_res_t")}

_TABS = {
    "overview": dash_overview,
    "shooting": dash_shooting,
    "duels": dash_duels,
    "utility": dash_utility,
    "impact": dash_impact,
    "maps": dash_maps,
    "progress": dash_progress,
}
DASH_PAGES = ("dashboard", "shooting", "duels", "utility", "impact", "maps", "progress")


def goto_analysis(tab: str) -> None:
    """The 'show on the chart' jumps: switch to the analysis page of a tab id
 ('shooting', 'duels', ...; 'overview' means the Dashboard itself)."""
    if tab == "overview":
        shell.go_page("dashboard")
    elif tab in _TABS:
        shell.go_page(tab)


# ------------------------------------------------------------------- profile
def _save_player(sid: str, name: str) -> None:
    """The identity the whole app resolves matches by (accounts.steam_id64), plus the
 display name the Dashboard shows. Switching it recomputes the summaries in the
 background queue: one match's cache holds one player's numbers."""
    accounts = store.read_accounts()
    accounts["steam_id64"] = sid.strip()
    accounts["display_name"] = name.strip()
    accounts.setdefault("version", 1)
    store.write_accounts(accounts)
    st.session_state["dsh_player"] = sid.strip()


def _apply_pick(sid: str, name: str, t) -> None:
    sid = str(sid or "").strip()
    if not (sid.isdigit() and len(sid) == 17):
        st.session_state["dsh_pick_err"] = t("dash_bad_sid")
        return
    _save_player(sid, name)


def _profile_popover(t, players: dict, cur: str, cur_name: str) -> None:
    """The identity popover: pick a known player or keep the typed one."""
    cands = dict(players)
    if cur:
        cands.setdefault(cur, cur_name or cur)
    with st.popover(
        cur_name or cur or t("player"),
        icon=":material/manage_accounts:",
        help=t("dash_change_help"),
        width="content",
    ):
        st.caption(t("dash_change"))
        pick = st.selectbox(
            t("dash_pick"),
            list(cands),
            index=list(cands).index(cur) if cur in cands else 0,
            format_func=lambda s: f"{cands.get(s, s)} · …{s[-10:]}",
            key="dsh_pick",
            label_visibility="collapsed",
        )
        name = st.text_input(
            t("dash_name"), value=cur_name or "", key="dsh_name", max_chars=32
        )
        if st.button(t("dash_save"), key="dsh_save", type="primary"):
            _apply_pick(pick, name if pick == cur else (cands.get(pick) or name), t)
            st.rerun()


def _setup_card(t, players: dict) -> None:
    """First open, no identity yet: pick yourself among the analyzed players, or type
 the SteamID64 when nothing was analyzed yet."""
    st.subheader(t("dash_title"))
    with st.container(border=True):
        st.markdown(f"**{t('dash_setup_title')}**")
        st.caption(t("dash_setup_hint"))
        c1, c2 = st.columns([3, 2])
        if players:
            sid = c1.selectbox(
                t("dash_pick"),
                list(players),
                format_func=lambda s: f"{players.get(s, s)} · …{s[-10:]}",
                key="dsh_pick",
            )
            name = c2.text_input(
                t("dash_name"), value=players.get(sid, ""), key="dsh_name", max_chars=32
            )
        else:
            sid = c1.text_input(t("dash_sid_label"), value="", key="dsh_sid", max_chars=17)
            name = c2.text_input(t("dash_name"), value="", key="dsh_name", max_chars=32)
        if st.button(t("dash_save"), key="dsh_save", type="primary"):
            _apply_pick(sid, name, t)
            st.rerun()
    err = st.session_state.pop("dsh_pick_err", None)
    if err:
        st.error(err)
    st.button(
        t("dash_go_matches"),
        key="dash_go_matches",
        icon=":material/sports_esports:",
        on_click=shell.go_page,
        args=("matches",),
        help=t("dash_go_matches_hint"),
    )


# --------------------------------------------------------------- URL filters
def _parse_range(raw) -> tuple | None:
    """'2026-11-01_2026-11-30' (?dfd) -> the dates; None when it does not parse."""
    try:
        days = tuple(date.fromisoformat(p) for p in str(raw or "").split("_") if p)
    except ValueError:
        return None
    return tuple(sorted(days[:2])) if days else None


def _load_url_filters() -> None:
    """Once per session: restore the Dashboard filters from a copied link."""
    if st.session_state.get("dsh_url_loaded"):
        return
    st.session_state["dsh_url_loaded"] = True
    q = st.query_params
    if q.get("dfs") in ("All", "CT", "T"):
        st.session_state["dsh_side"] = q["dfs"]
    if q.get("dfp") in _PERIODS:
        st.session_state["dsh_period"] = q["dfp"]
    for key, sk in (("dfm", "dsh_maps"), ("dfk", "dsh_kinds")):
        v = q.get(key)
        if v:
            st.session_state[sk] = [x for x in v.split(",") if x]
    rng = _parse_range(q.get("dfd"))
    if rng:
        st.session_state["dsh_range"] = rng
    me = q.get("dfme")
    if me and me.isdigit():
        st.session_state["dsh_player"] = me
    if q.get("dfw"):
        st.session_state["dsh_weapons"] = [x for x in q["dfw"].split(",") if x]
    if q.get("dfc"):
        st.session_state["dsh_classes"] = [
            x for x in q["dfc"].split(",") if x in _CLASSES
        ]
    if q.get("dft") in _DTYPES:
        st.session_state["dsh_dtype"] = q["dft"]
    if q.get("dfb"):
        st.session_state["dsh_bands"] = [x for x in q["dfb"].split(",") if x in _BAND_NAMES]
    if q.get("dfl") in ("0", "1"):
        st.session_state["dsh_nolow"] = q["dfl"] == "1"


def _sync_url_filters() -> None:
    """Keep the Dashboard filters shareable (?dfs&dfp&...)."""
    want: dict[str, str | None] = {
        "dfs": st.session_state.get("dsh_side", "All"),
        "dfp": st.session_state.get("dsh_period", "all"),
        "dfm": ",".join(st.session_state.get("dsh_maps") or ()) or None,
        "dfk": ",".join(st.session_state.get("dsh_kinds") or ()) or None,
        "dfw": ",".join(st.session_state.get("dsh_weapons") or ()) or None,
        "dfc": ",".join(st.session_state.get("dsh_classes") or ()) or None,
        "dft": st.session_state.get("dsh_dtype", "all"),
        "dfb": ",".join(st.session_state.get("dsh_bands") or ()) or None,
        "dfl": "1" if st.session_state.get("dsh_nolow", True) else "0",
    }
    rng = st.session_state.get("dsh_range")
    want["dfd"] = (
        "_".join(d.isoformat() for d in rng)
        if st.session_state.get("dsh_period") == "dates"
        and isinstance(rng, (tuple, list))
        and rng
        else None
    )
    want["dfme"] = st.session_state.get("dsh_player") or None
    for k, v in want.items():
        if v and v not in ("all", "All", "1"):
            if st.query_params.get(k) != v:
                st.query_params[k] = str(v)
        elif k in st.query_params:
            del st.query_params[k]


def _reset_filters() -> None:
    for k, d in (
        ("dsh_side", "All"),
        ("dsh_period", "all"),
        ("dsh_maps", []),
        ("dsh_kinds", []),
        ("dsh_weapons", []),
        ("dsh_classes", []),
        ("dsh_dtype", "all"),
        ("dsh_bands", []),
        ("dsh_nolow", True),
    ):
        st.session_state[k] = d
    st.session_state.pop("dsh_range", None)
    st.session_state.pop("dsh_recent", None)


# --------------------------------------------------------------------- data
def _fingerprint(entries: list[dict]) -> tuple:
    """The cache key's library part: every entry's id + state + the mtime of its cached
 summary, so adding a match or a queue recompute invalidates the aggregates."""
    return tuple(
        (
            e["id"],
            e.get("status"),
            core.matchstats.cache_mtime(store.demo_path(e)),
            e.get("mtime_ns"),
        )
        for e in entries
    )


@st.cache_data(show_spinner=False, max_entries=8)
def _frames(me_sid: str, fp: tuple, version: int, _entries):
    """The library as frames (cached on: player + library state + cache version)."""
    return core.aggregate.build_frames(_entries, me_sid, core.matchstats.cached_stats)


@st.cache_data(show_spinner=False, max_entries=64)
def _view_data(
    fp: tuple, me_sid: str, version: int, side: str, maps: tuple, kinds: tuple,
    last_n, d_from, d_to, weapons: tuple, classes: tuple, dtype: str,
    bands: tuple, nolow: bool, _frames_obj,
):
    """Everything the pages draw, under one filter set (cached on: the
 fingerprint, the player, the version and ALL the filters - so a filter change
 recomputes once and every block reads the same numbers)."""
    v = agg.apply_view(
        _frames_obj, side=side, maps=maps, kinds=kinds, last_n=last_n,
        date_from=d_from, date_to=d_to, weapons=weapons, classes=classes,
        dtype=dtype, bands=bands, nolow=nolow,
    )
    s = agg.summarize(v)
    more = {
        "clutch": agg.clutches(v), "mk": agg.multikills(v), "form": agg.form(v),
        "records": agg.records(v),
    }
    bench = store.read_benchmarks()
    data = dsg.build_tab_data(v, s, bench)
    return v, s, more, bench, data


def _sparks(v) -> tuple[dict[str, list], dict[str, list]]:
    """Per-match values and dates for tooltipped sparklines, oldest first."""
    values: dict[str, list] = {}
    dates: dict[str, list] = {}
    if not len(v.matches):
        return values, dates
    for mid in agg.METRICS:
        trend = agg.trend(v, mid, 1)
        valid = trend[trend["value"].notna()]
        values[mid] = [round(float(x), 3) for x in valid["value"]]
        dates[mid] = [
            pd.to_datetime(x).strftime("%d.%m.%y") if pd.notna(x) else "—"
            for x in valid["date"]
        ]
    return values, dates


# ------------------------------------------------------------------ the queue
def _analyze(demo_id: str, me_sid: str | None) -> str:
    """One queued match on the worker thread: parse it and cache the summary for the
 queue's player. "error" is never returned - it raises and the job reports it. No
 Streamlit state is touched here: the thread has no script context."""
    entry = store.get_demo(demo_id)
    if entry is None or entry.get("status") == "missing":
        return "skip"
    me_sid = str(me_sid or store.read_accounts().get("steam_id64") or "").strip()
    if not me_sid:
        return "noplayer"
    path = core.decompressed_demo(store.demo_path(entry), tag=entry["id"][:8])
    demo, _ = core.load_demo_cached(path)
    if me_sid not in set(demo.players["sid"]):
        return "noplayer"
    core.matchstats.ensure(demo, entry, me_sid)
    return "ok"


def _queue() -> aggqueue.StatsQueue:
    q = st.session_state.get("dsh_queue")
    if q is None:
        q = aggqueue.StatsQueue(_analyze)
        st.session_state["dsh_queue"] = q
    return q


def _queue_body() -> None:
    """The queue's status line (a fragment: redraws itself every second while it
 works). A job that finished asks for a full redraw - the aggregates change."""
    q = st.session_state.get("dsh_queue")
    if q is None:
        return
    q.touch()
    if st.session_state.get("dsh_sig") != q.signature():
        st.rerun(scope="app")
    counts = q.counts()
    running = counts["queued"] + counts["running"]
    if not running:
        if counts["error"]:
            st.warning(t_of("dash_q_errors", n=counts["error"]), icon=":material/warning:")
        return
    total = sum(counts.values())
    done = counts["done"] + counts["noplayer"] + counts["skip"]
    st.progress(
        min(1.0, (done + 0.5) / max(1, total)),
        text=t_of("dash_q_progress", done=done, total=total),
    )


_queue_live = st.fragment(_queue_body, run_every=1.0)
_queue_idle = st.fragment(_queue_body)


def _queue_panel(pending: list, entries: list[dict], me_sid: str) -> None:
    """Feed the pending matches to the queue and show how far it is (under
 the page header)."""
    q = st.session_state.get("dsh_queue")
    if pending and (q is None or not q.active()):
        q = _queue()
    if q is None:
        return
    q.set_player(me_sid)
    if pending:
        labels = {
            e["id"]: (
                map_display(e.get("map") or (e.get("match") or {}).get("map") or "")
                or e.get("name")
                or e["id"][:8]
            )
            for e in entries
        }
        for did in pending:
            q.add(did, labels.get(did, did[:8]))
    st.session_state["dsh_sig"] = q.signature()
    (_queue_live if q.active() else _queue_idle)()


def _p_label(v_: str) -> str:
    """A period option's label ('Last 5', '30 days', 'All', 'Dates')."""
    t = t_of
    return t("dash_p_last", n=int(v_)) if v_.isdigit() else t(f"dash_p_{v_}")


# ------------------------------------------------------------- filter bar
_PERIODS = ("5", "10", "20", "d7", "d30", "d90", "all", "dates")
_KINDS_FILTER = ("competitive", "premier", "faceit", "manual")
_CLASSES = ("rifle", "sniper", "smg", "pistol", "shotgun", "lmg", "other")
_DTYPES = ("all", "opening", "trades", "other")
_BAND_NAMES = ("close", "mid", "long")
_URL_KEYS = ("dfs", "dfp", "dfm", "dfk", "dfd", "dfme", "dfw", "dfc", "dft", "dfb", "dfl")


def _period_of(period: str) -> tuple:
    """(last_n, date_from, date_to) of a period pick ('dates': the picked range)."""
    if period.isdigit():
        return int(period), None, None
    if period in ("d7", "d30", "d90"):
        return None, date.today() - timedelta(days=int(period[1:])), None
    rng = st.session_state.get("dsh_range")
    if period == "dates" and isinstance(rng, (tuple, list)) and rng:
        days = sorted(rng)[:2]
        return None, days[0], days[-1]
    return None, None, None


def _filter_counts() -> int:
    """How many non-default page-level picks are on (the popover's badge)."""
    return sum(bool(x) for x in (
        st.session_state.get("dsh_maps"),
        st.session_state.get("dsh_kinds"),
        st.session_state.get("dsh_weapons"),
        st.session_state.get("dsh_classes"),
        st.session_state.get("dsh_dtype", "all") != "all",
        st.session_state.get("dsh_bands"),
        st.session_state.get("dsh_nolow", True) is False,
    ))


def _filter_chips(t, f: dict) -> str:
    """The chips of the ACTIVE page-level picks (one line, A17: this and the
 counts line are the only copies)."""
    parts = []
    if f["maps"]:
        parts.append(" · ".join(map_display(m) or m for m in f["maps"]))
    if f["kinds"]:
        parts.append(" · ".join(t(f"kind_{k}") for k in f["kinds"]))
    if f["weapons"]:
        parts.append(" · ".join(ufmt.weapon_name(w) for w in f["weapons"]))
    if f["classes"]:
        parts.append(" · ".join(t(f"wc_{c}") for c in f["classes"]))
    if f["dtype"] != "all":
        parts.append(t(f"dash_type_{f['dtype']}"))
    if f["bands"]:
        parts.append(" · ".join(t(f"flt_dist_{b}") for b in f["bands"]))
    if f["nolow"] is False:
        parts.append(t("dc_nolow"))
    return " | ".join(parts)


def _default_range(frames):
    """The date picker's initial value: the whole span of the cached matches."""
    if not len(frames.matches):
        return ()
    days = pd.to_datetime(frames.matches["played_at"]).dt.date
    return (days.min(), days.max())


def _page_filter_row(t, frames) -> dict:
    """The ONE filter row of every analysis page: the side, the period
 (with its date range when 'dates' is picked) and the 'Filters '
 popover with the rest."""
    f_maps = sorted({m for m in frames.matches["map"] if m}) if len(frames.matches) else []
    weapons = (
        sorted({w for w in frames.duels["w"] if w})
        if len(frames.duels) and "w" in frames.duels.columns
        else []
    )
    classes = [c for c in _CLASSES if c in set(frames.duels.get("c", []))]
    kinds = [k for k in _KINDS_FILTER if k in set(frames.matches["kind"])]
    if st.session_state.get("dsh_side") not in ("All", "CT", "T"):
        st.session_state["dsh_side"] = "All"
    if st.session_state.get("dsh_period") not in _PERIODS:
        st.session_state["dsh_period"] = "all"
    if st.session_state.get("dsh_dtype") not in _DTYPES:
        st.session_state["dsh_dtype"] = "all"

    n_on = _filter_counts()
    with st.container(horizontal=True, gap="small", vertical_alignment="center"):
        st.segmented_control(
            t("dash_side"),
            list(("All", "CT", "T")),
            format_func=lambda v_: t("all") if v_ == "All" else v_,
            key="dsh_side",
            persist_state="session",
            label_visibility="collapsed",
        )
        st.selectbox(
            t("dash_period"),
            list(_PERIODS),
            format_func=_p_label,
            key="dsh_period",
            label_visibility="collapsed",
            persist_state="session",
            width=170,
        )
        if st.session_state.get("dsh_period") == "dates":
            st.date_input(
                t("dash_dates"), value=_default_range(frames), key="dsh_range",
                format="DD.MM.YYYY", label_visibility="collapsed", width=230,
            )
        with st.popover(
            f"{t('dash_filters')} ({n_on})" if n_on else t("dash_filters"),
            icon=":material/tune:",
            width="content",
        ):
            if len(kinds) > 1 or st.session_state.get("dsh_kinds"):
                st.multiselect(
                    t("dash_kinds"),
                    kinds,
                    format_func=lambda k: t(f"kind_{k}"),
                    key="dsh_kinds",
                    placeholder=t("all"),
                    persist_state="session",
                )
            st.multiselect(
                t("dash_maps"),
                f_maps,
                format_func=lambda m: map_display(m) or m,
                key="dsh_maps",
                placeholder=t("all"),
                persist_state="session",
            )
            if weapons or st.session_state.get("dsh_weapons"):
                st.multiselect(
                    t("flt_weapons"),
                    weapons,
                    format_func=lambda w: ufmt.weapon_name(w),
                    key="dsh_weapons",
                    placeholder=t("all"),
                    persist_state="session",
                )
            if classes or st.session_state.get("dsh_classes"):
                st.multiselect(
                    t("flt_classes"),
                    classes,
                    format_func=lambda c: t(f"wc_{c}"),
                    key="dsh_classes",
                    placeholder=t("all"),
                    persist_state="session",
                )
            st.segmented_control(
                t("dc_dtype"),
                list(_DTYPES),
                format_func=lambda v_: t("all") if v_ == "all" else t(f"dash_type_{v_}"),
                key="dsh_dtype",
                persist_state="session",
            )
            st.multiselect(
                t("flt_dist"),
                list(_BAND_NAMES),
                format_func=lambda b: t(f"flt_dist_{b}"),
                key="dsh_bands",
                placeholder=t("flt_dist_any"),
                persist_state="session",
            )
            st.toggle(
                t("dc_nolow"),
                value=True,
                key="dsh_nolow",
                help=t("dc_nolow_help"),
                persist_state="session",
            )
            st.button(
                t("dash_reset"),
                key="dsh_reset",
                on_click=_reset_filters,
                icon=":material/filter_alt_off:",
                width="stretch",
                disabled=not n_on and st.session_state.get("dsh_side", "All") == "All",
            )
    period = st.session_state.get("dsh_period", "all")
    last_n, d_from, d_to = _period_of(period)
    return {
        "side": st.session_state.get("dsh_side", "All"),
        "period": period,
        "maps": tuple(st.session_state.get("dsh_maps") or ()),
        "kinds": tuple(st.session_state.get("dsh_kinds") or ()),
        "last_n": last_n,
        "d_from": d_from,
        "d_to": d_to,
        "weapons": tuple(st.session_state.get("dsh_weapons") or ()),
        "classes": tuple(st.session_state.get("dsh_classes") or ()),
        "dtype": st.session_state.get("dsh_dtype", "all"),
        "bands": tuple(st.session_state.get("dsh_bands") or ()),
        "nolow": bool(st.session_state.get("dsh_nolow", True)),
    }


def _counts_line(t, f: dict, n_matches: int, n_rounds: int, n_duels: int) -> str:
    """The one counts line: what is filtered and how much is left."""
    chips = _filter_chips(t, f)
    line = t("dc_counts", m=n_matches, r=n_rounds, d=n_duels)
    if chips:
        line += " · " + t("dc_filtered_by") + ": " + chips
    return line


# ----------------------------------------------------------------- the page
def page_header(t, frames, me_sid: str, disp_name: str):
    """The page's top row: the player picker, the library line (with the
 matches whose demo is gone) and the CSV slot."""
    line = t(
        "dash_player_line", name=disp_name or me_sid, n=len(frames.matches),
        sid=f"…{me_sid[-6:]}",
    )
    if len(frames.matches):
        dates = pd.to_datetime(frames.matches["played_at"]).dropna()
        if len(dates):
            line += " · " + t(
                "dash_date_span", start=dates.min().strftime("%d.%m.%y"),
                end=dates.max().strftime("%d.%m.%y"),
            )
    if frames.missing:
        line += f" · :material/warning: {t('dash_missing_n', n=len(frames.missing))}"
    initials = "".join(part[0] for part in (disp_name or me_sid).split()[:2]).upper() or "?"
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(
            f'<span class="aa-player-avatar">{html.escape(initials[:2])}</span>',
            unsafe_allow_html=True,
        )
        _profile_popover(t, frames.players, me_sid, disp_name)
        st.caption(line)
        st.space("stretch")
        return st.container(width="content")


def _export_button(t, v, s) -> None:
    """The CSV of the aggregates under the current filters: one row per match, then
 the totals of the summary block."""
    rows = v.matches
    csv = b""
    if len(rows):
        out = pd.DataFrame(
            {
                "map": rows["map"],
                "date": [
                    d.strftime("%Y-%m-%d %H:%M")
                    for d in pd.to_datetime(rows["played_at"])
                ],
                "result": rows["result"],
                "rounds": rows["rounds"],
                "kills": rows["kills"],
                "deaths": rows["deaths"],
                "kd": rows["kd"],
                "adr": rows["adr"],
                "hs_pct": rows["hs_pct"],
                "accuracy": rows["accuracy"],
                "open_win_pct": rows["open_win_pct"],
                "first_acc": rows["first_acc"],
                "aim_err": rows["aim_err"],
                "duration": rows["duration"],
                "trade_kills": rows["trade_kills"],
                "traded_deaths": rows["traded_deaths"],
                "side": v.side,
            }
        )
        csv = out.to_csv(index=False).encode("utf-8")
    totals = pd.DataFrame(
        [
            {
                "metric": k,
                "value": round(x, 3) if x is not None and not pd.isna(x) else "",
            }
            for k, x in s["cur"].items()
        ]
    )
    st.download_button(
        t("dash_export"),
        data=csv + b"\n" + totals.to_csv(index=False).encode("utf-8"),
        file_name=f"aimaudit_dashboard_{datetime.now():%Y%m%d_%H%M}.csv",
        mime="text/csv",
        help=t("dash_export_help"),
        icon=":material/download:",
        disabled=not len(rows),
        key="dsh_csv",
    )


def render_page(ctx, tab: str) -> None:
    """Draw one analysis page (tab: overview / shooting / ... / progress)."""
    t = ctx.t
    _load_url_filters()
    open_id = st.session_state.pop("dsh_open_id", None)
    if open_id:
        shell.go_match_page(open_id)
        return
    entries = store.list_demos()
    st.session_state["_dsh_entries"] = entries

    me_sid = str(st.session_state.get("dsh_player") or "").strip()
    accounts = store.read_accounts()
    if not me_sid:
        me_sid = str(accounts.get("steam_id64") or "").strip()
        if me_sid:
            st.session_state["dsh_player"] = me_sid

    if not me_sid:
        scan = _frames("", _fingerprint(entries), agg.STATS_VERSION, entries)
        _setup_card(t, scan.players)
        _sync_url_filters()
        return

    fp = _fingerprint(entries)
    frames = _frames(me_sid, fp, agg.STATS_VERSION, entries)
    disp_name = str(accounts.get("display_name") or "").strip() or (
        frames.players.get(me_sid) or ""
    )

    csv_slot = page_header(t, frames, me_sid, disp_name)
    _queue_panel(frames.pending, entries, me_sid)

    if not entries or not len(frames.matches):
        if not entries:
            st.info(t("dash_empty_lib"), icon=":material/folder_open:")
        elif frames.pending:
            st.info(t("dash_no_data"), icon=":material/hourglass_top:")
        else:
            st.warning(t("dash_player_no_matches"))
        st.button(
            t("dash_go_matches"),
            key="dash_go_matches",
            icon=":material/sports_esports:",
            on_click=shell.go_page,
            args=("matches",),
        )
        _sync_url_filters()
        return

    f = _page_filter_row(t, frames)
    v, s, more, bench, data = _view_data(
        fp, me_sid, agg.STATS_VERSION, f["side"], f["maps"], f["kinds"],
        f["last_n"], f["d_from"], f["d_to"], f["weapons"], f["classes"],
        f["dtype"], f["bands"], f["nolow"], frames,
    )

    n_rounds = int(sum(x for x in v.matches.get("rounds", []) if pd.notna(x)))
    shown = _counts_line(t, f, len(v.matches), n_rounds, len(v.duels))
    if 0 < len(v.matches) < 3:
        shown += " · " + t("dash_few", n=len(v.matches))
    if f["weapons"] or f["classes"] or f["dtype"] != "all" or f["bands"]:
        shown += " · " + t("dc_duel_scope_note")
    st.caption(shown)
    with csv_slot:
        _export_button(t, v, s)

    sparks, spark_dates = _sparks(v)
    d_ = SimpleNamespace(
        t=t, v=v, s=s, more=more, bench=bench, data=data,
        sparks=sparks, spark_dates=spark_dates, me_sid=me_sid,
    )
    st.session_state["dsh_dc"] = d_
    st.session_state["dsh_view"] = v

    if not len(v.matches):
        st.info(t("dash_no_filters"), icon=":material/filter_alt_off:")
        _sync_url_filters()
        return

    _TABS[tab].render(d_)
    _sync_url_filters()


def render(ctx) -> None:
    """The Dashboard (Overview) page."""
    render_page(ctx, "overview")
