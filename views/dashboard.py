"""The Dashboard page: cross-match aggregates for the saved player, over the cached
per-match summaries (core/matchstats) - the page itself never parses a demo. Matches
without a usable summary are recomputed on a background thread (aggqueue).

Structure: the header row (the player, the player switch, the CSV export), the
filter card (side / period / maps / source / weapon / weapon class / duel type /
distance band / low-confidence exclusion, mirrored into the URL), the counts line
(matches / rounds / duels under the filters), then ONE TAB AT A TIME out of eight
(Обзор / Стрельба / Дуэли / Движение / Гранаты / Импакт / Карты / Прогресс) in the
views.dash_* modules.

Not st.tabs: it executes EVERY tab body on every rerun, and this page draws 30+
Plotly figures; the segmented_control (the repo's own match-view pattern) renders
only the active tab, keeps every widget's session key (a switch never resets the
filters) and the heavy blocks below are fragments, so an in-tab switch redraws only
its own card. A FILTER change reruns the page and every block rebuilds from the
session state - the filters are the single source of truth.

Charts go through ui/charts.style_figure / views.dash_common, so the app palette
(theme/tokens.toml) rules here too."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pandas as pd
import streamlit as st

import aggqueue
import core
import core.aggregate as agg
import core.dashagg as dsg
import shell
import state
import store
from ui.format import map_name
from views import (
    dash_duels,
    dash_impact,
    dash_maps,
    dash_movement,
    dash_overview,
    dash_progress,
    dash_shooting,
    dash_utility,
)

# the summary tiles: three labelled rows (agg.METRICS ids; "n" is the match count) -
# the overall result, the aim, the round impact (the stat sites' split)
_TILE_GROUPS = (
    ("dash_g_overall", ":material/leaderboard:",
     ("n", "rating", "win_rate", "kd", "adr", "kast")),
    ("dash_g_aim", ":material/my_location:",
     ("hs_pct", "accuracy", "first_acc", "aim_err", "duration", "cs_pct")),
    ("dash_g_impact", ":material/bolt:",
     ("open_win_pct", "kpr", "mk_pct", "clutch_pct", "traded_pct", "round_win")),
)
# the form badges (W / L / T) of the Overview tab's form card
_RES_BADGE = {"win": ("green", "dash_res_w"), "loss": ("red", "dash_res_l"),
              "tie": ("gray", "dash_res_t")}
_REC_FMT = {"rating": "{:.2f}", "kills": "{:.0f}", "adr": "{:.0f}", "kast": "{:.0f}%",
            "hs_pct": "{:.0f}%", "win_streak": "{:.0f}"}


def _summary_tiles(t, d) -> None:
    """The three labelled tile rows of the Overview tab (kept from the old page:
    every tile with its delta and its sparkline)."""
    from views.dash_common import tile

    s, sparks = d.s, d.sparks
    has_prev = s["n_prev"] > 0
    for label, icon, mids in _TILE_GROUPS:
        st.markdown(f"{icon} **{t(label)}**")
        with st.grid(6, gap="small", min_column_width=120):
            for mid in mids:
                if mid == "n":
                    st.metric(
                        t("dash_matches"), str(s["n"]), help=t("dash_matches_help"),
                        border=True,
                    )
                    continue
                cur = s["cur"].get(mid)
                prev = (s["prev"].get(mid) if has_prev else None)
                tile(
                    t, mid, cur,
                    delta=(
                        float(cur) - float(prev)
                        if prev is not None and cur is not None
                        and not pd.isna(prev) and not pd.isna(cur)
                        else None
                    ),
                    spark=sparks.get(mid),
                    chart_type="bar" if mid == "win_rate" else "line",
                )
    if not has_prev and s["n"]:
        st.caption(t("dash_no_prev"))


def render_full_tiles(t, d) -> None:
    """(Kept for the Overview tab: the three full tile rows.)"""
    _summary_tiles(t, d)


# ------------------------------------------------------------- the constants
_SIDES = ("All", "CT", "T")
_PERIODS = ("5", "10", "20", "d7", "d30", "d90", "all", "dates")
_KINDS_FILTER = ("competitive", "premier", "faceit", "manual")
_CLASSES = ("rifle", "sniper", "smg", "pistol", "shotgun", "lmg", "other")
_DTYPES = ("all", "opening", "trades", "other")
_BAND_NAMES = ("close", "mid", "long")
_TABS = (
    "overview", "shooting", "duels", "movement", "utility", "impact", "maps",
    "progress",
)
_TAB_ICONS = {
    "overview": ":material/dashboard:",
    "shooting": ":material/gps_fixed:",
    "duels": ":material/swords:",
    "movement": ":material/directions_run:",
    "utility": ":material/local_fire_department:",
    "impact": ":material/bolt:",
    "maps": ":material/map:",
    "progress": ":material/trending_up:",
}
# the shareable view in plain query params; lists are comma-joined
_URL_KEYS = ("dfs", "dfp", "dfm", "dfk", "dfd", "dfme", "dfw", "dfc", "dft", "dfb", "dfl")


def t_of(key: str, **kw) -> str:
    """The run's translator inside fragments (ctx does not reach there)."""
    import i18n

    lang = state.LANG.get() or next(iter(i18n.LANGS))
    return i18n.make_t(lang)(key, **kw)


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
    """The header's identity popover: pick a known player or keep the typed one."""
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
        out = [d for d in str(raw or "").split("_") if d]
        from datetime import date as _date

        days = tuple(_date.fromisoformat(p) for p in out)
    except ValueError:
        return None
    return tuple(sorted(days[:2])) if days else None


def _load_url_filters() -> None:
    """Once per session: restore the Dashboard filters from a copied link."""
    if st.session_state.get("dsh_url_loaded"):
        return
    st.session_state["dsh_url_loaded"] = True
    q = st.query_params
    if q.get("dfs") in _SIDES:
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
    """Everything the eight tabs draw, under one filter set (cached on: the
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


def _sparks(v) -> dict:
    """The summary tiles' sparklines: every metric per match, oldest first (the match
    count has none)."""
    out: dict[str, list] = {}
    if not len(v.matches):
        return out
    for mid in agg.METRICS:
        vals = agg.trend(v, mid, 1)["value"]
        out[mid] = [round(float(x), 3) for x in vals if pd.notna(x)]
    return out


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
    q.touch()  # the page is still open: the queue keeps going (aggqueue.HEARTBEAT_S)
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
    """Feed the pending matches to the queue and show how far it is."""
    q = st.session_state.get("dsh_queue")
    if pending and (q is None or not q.active()):
        q = _queue()
    if q is None:
        return
    q.set_player(me_sid)
    if pending:
        labels = {
            e["id"]: (
                map_name(e.get("map") or (e.get("match") or {}).get("map") or "")
                or e.get("name")
                or e["id"][:8]
            )
            for e in entries
        }
        for did in pending:
            q.add(did, labels.get(did, did[:8]))
    st.session_state["dsh_sig"] = q.signature()
    (_queue_live if q.active() else _queue_idle)()


# ------------------------------------------------------------- filter bar
def _default_range(frames):
    """The date picker's initial value: the whole span of the cached matches."""
    if not len(frames.matches):
        return ()
    days = pd.to_datetime(frames.matches["played_at"]).dt.date
    return (days.min(), days.max())


def _filters_active() -> bool:
    return bool(
        st.session_state.get("dsh_side", "All") != "All"
        or st.session_state.get("dsh_period", "all") != "all"
        or st.session_state.get("dsh_maps")
        or st.session_state.get("dsh_kinds")
        or st.session_state.get("dsh_weapons")
        or st.session_state.get("dsh_classes")
        or st.session_state.get("dsh_dtype", "all") != "all"
        or st.session_state.get("dsh_bands")
        or st.session_state.get("dsh_nolow", True) is False
    )


def _period_of(t, period: str) -> tuple:
    """(last_n, date_from, date_to) of a period pick."""
    if period.isdigit():
        return int(period), None, None
    if period in ("d7", "d30", "d90"):
        days = int(period[1:])
        return None, date.today() - timedelta(days=days), None
    return None, None, None


def _filter_bar(t, frames) -> dict:
    """The filter card: the match-level picks (side / period / maps / source) and the
    duel-level picks (weapon / weapon class / duel type / distance band /
    low-confidence), one wrapping row of controls. Every control holds its session key
    (dsh_*); a change reruns the page and every block rebuilds from the new session
    state."""
    f_maps = sorted({m for m in frames.matches["map"] if m}) if len(frames.matches) else []
    f_kinds = [k for k in _KINDS_FILTER if k in set(frames.matches["kind"])] if len(
        frames.matches
    ) else []
    weapons = (
        sorted({w for w in frames.duels["w"] if w})
        if len(frames.duels) and "w" in frames.duels.columns
        else []
    )
    classes = [c for c in _CLASSES if c in set(frames.duels.get("c", []))]
    if st.session_state.get("dsh_side") not in _SIDES:
        st.session_state["dsh_side"] = "All"
    if st.session_state.get("dsh_period") not in _PERIODS:
        st.session_state["dsh_period"] = "all"
    if st.session_state.get("dsh_dtype") not in _DTYPES:
        st.session_state["dsh_dtype"] = "all"

    def _p_label(v_):
        return (
            t("dash_p_last", n=int(v_)) if v_.isdigit()
            else t(f"dash_p_{v_}")
        )

    with st.container(border=True, gap="small"):
        with st.container(horizontal=True, gap="small", vertical_alignment="bottom"):
            st.segmented_control(
                t("dash_side"),
                list(_SIDES),
                format_func=lambda v_: t("all") if v_ == "All" else v_,
                key="dsh_side",
                persist_state="session",
            )
            st.segmented_control(
                t("dash_period"),
                list(_PERIODS),
                format_func=_p_label,
                key="dsh_period",
                persist_state="session",
            )
            if st.session_state.get("dsh_period") == "dates":
                st.date_input(
                    t("dash_dates"), value=_default_range(frames), key="dsh_range",
                    format="DD.MM.YYYY", width=230,
                )
            st.multiselect(
                t("dash_maps"),
                f_maps,
                format_func=lambda m: map_name(m) or m,
                key="dsh_maps",
                placeholder=t("all"),
                persist_state="session",
            )
            if len(f_kinds) > 1 or st.session_state.get("dsh_kinds"):
                st.multiselect(
                    t("dash_kinds"),
                    f_kinds,
                    format_func=lambda k: t(f"kind_{k}"),
                    key="dsh_kinds",
                    placeholder=t("all"),
                    persist_state="session",
                )
            st.button(
                t("dash_reset"),
                key="dsh_reset",
                on_click=_reset_filters,
                icon=":material/filter_alt_off:",
                disabled=not _filters_active(),
            )
        with st.container(horizontal=True, gap="small", vertical_alignment="bottom"):
            if weapons or st.session_state.get("dsh_weapons"):
                st.multiselect(
                    t("flt_weapons"),
                    weapons,
                    format_func=lambda w: str(w).title(),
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
        slot = st.empty()
    rng = st.session_state.get("dsh_range")
    d_from = d_to = None
    if st.session_state.get("dsh_period") == "dates" and isinstance(rng, (tuple, list)):
        days = sorted(rng)[:2]
        if days:
            d_from, d_to = days[0], days[-1]
    period = st.session_state.get("dsh_period", "all")
    last_n, p_from, p_to = _period_of(t, period)
    if p_from is not None:
        d_from = p_from
    return {
        "side": st.session_state.get("dsh_side", "All"),
        "period": st.session_state.get("dsh_period", "all"),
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
        "slot": slot,
    }


def _active_filter_line(t, f: dict, n_matches: int, n_rounds: int, n_duels: int) -> str:
    """The line above every tab: what is filtered and how much is left."""
    parts = []
    if f["side"] != "All":
        parts.append(f["side"])
    if f["period"] != "all":
        parts.append(t(f"dash_p_{f['period']}"))
    if f["maps"]:
        parts.append(" · ".join(map_name(m) or m for m in f["maps"]))
    if f["kinds"]:
        parts.append(" · ".join(t(f"kind_{k}") for k in f["kinds"]))
    if f["weapons"]:
        parts.append(" · ".join(w.title() for w in f["weapons"]))
    if f["classes"]:
        parts.append(" · ".join(t(f"wc_{c}") for c in f["classes"]))
    if f["dtype"] != "all":
        parts.append(t(f"dash_type_{f['dtype']}"))
    if f["bands"]:
        parts.append(" · ".join(t(f"flt_dist_{b}") for b in f["bands"]))
    line = t(
        "dc_counts", m=n_matches, r=n_rounds, d=n_duels
    )
    if parts:
        line += " · " + t("dc_filtered_by") + ": " + " | ".join(parts)
    return line


# ----------------------------------------------------------------- the page
def render(ctx) -> None:
    """Draw the Dashboard page."""
    t = ctx.t
    _load_url_filters()
    # a Recent-matches row click (the table's callback) leaves for that match
    open_id = st.session_state.pop("dsh_open_id", None)
    if open_id:
        shell.go_match_page(open_id)
    entries = store.list_demos()

    # the player: the session pick, else the accounts' SteamID64
    me_sid = str(st.session_state.get("dsh_player") or "").strip()
    accounts = store.read_accounts()
    if not me_sid:
        me_sid = str(accounts.get("steam_id64") or "").strip()
        if me_sid:
            st.session_state["dsh_player"] = me_sid

    if not me_sid:
        # nobody yet: the scan still names the players seen in the caches
        scan = _frames("", _fingerprint(entries), agg.STATS_VERSION, entries)
        _setup_card(t, scan.players)
        _sync_url_filters()
        return

    fp = _fingerprint(entries)
    frames = _frames(me_sid, fp, agg.STATS_VERSION, entries)
    disp_name = str(accounts.get("display_name") or "").strip() or (
        frames.players.get(me_sid) or ""
    )

    csv_slot = _header(t, frames, me_sid, disp_name)

    if frames.missing:
        st.info(t("dash_missing_n", n=len(frames.missing)), icon=":material/warning:")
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

    f = _filter_bar(t, frames)
    v, s, more, bench, data = _view_data(
        fp, me_sid, agg.STATS_VERSION, f["side"], f["maps"], f["kinds"],
        f["last_n"], f["d_from"], f["d_to"], f["weapons"], f["classes"],
        f["dtype"], f["bands"], f["nolow"], frames,
    )
    # the tab fragments read the context (and the view) from the session state
    dc = SimpleNamespace(
        t=t, v=v, s=s, more=more, bench=bench, data=data,
        sparks=_sparks(v), me_sid=me_sid,
    )
    st.session_state["dsh_dc"] = dc
    st.session_state["dsh_view"] = v

    n_rounds = int(sum(x for x in v.matches.get("rounds", []) if pd.notna(x)))
    shown = _active_filter_line(t, f, len(v.matches), n_rounds, len(v.duels))
    if 0 < len(v.matches) < 3:
        shown += " · " + t("dash_few", n=len(v.matches))
    if f["weapons"] or f["classes"] or f["dtype"] != "all" or f["bands"]:
        shown += " · " + t("dc_duel_scope_note")
    f["slot"].caption(shown)
    with csv_slot:
        _export_button(t, v, s)

    if not len(v.matches):
        st.info(t("dash_no_filters"), icon=":material/filter_alt_off:")
        _sync_url_filters()
        return

    _tabs_bar(t)
    tab = st.session_state.get("dsh_tab", "overview")
    mod = {
        "overview": dash_overview,
        "shooting": dash_shooting,
        "duels": dash_duels,
        "movement": dash_movement,
        "utility": dash_utility,
        "impact": dash_impact,
        "maps": dash_maps,
        "progress": dash_progress,
    }[tab]
    mod.render(dc)
    _sync_url_filters()


def _tabs_bar(t) -> None:
    """The eight tabs (segmented_control, the match view's own pattern: only the
    active body renders; st.tabs would draw them all on every rerun)."""
    if st.session_state.get("dsh_tab") not in _TABS:
        st.session_state["dsh_tab"] = "overview"
    st.segmented_control(
        t("nav_pages"),
        list(_TABS),
        format_func=lambda x: f"{_TAB_ICONS[x]} {t(f'dt_{x}')}",
        key="dsh_tab",
        label_visibility="collapsed",
        persist_state="session",
    )


def _header(t, frames, me_sid: str, disp_name: str):
    """The title row: who the page follows, the player switch and the CSV slot (filled
    once the filtered view exists)."""
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        with st.container(gap=None, width="content"):
            st.subheader(t("dash_title"), anchor=False)
            st.caption(
                t(
                    "dash_player_line",
                    name=disp_name or me_sid,
                    n=len(frames.matches),
                    sid=f"…{me_sid[-6:]}",
                )
            )
        st.space("stretch")
        slot = st.container(width="content")
        _profile_popover(t, frames.players, me_sid, disp_name)
    return slot


# ---------------------------------------------------------------- export block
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
