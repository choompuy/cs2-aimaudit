"""The Dashboard page: cross-match aggregates for the saved player, over the cached
per-match summaries (core/matchstats) - the page itself never parses a demo. Matches
without a usable summary are recomputed on a background thread (aggqueue).

The blocks, in order: the title row (the player, the player switch, the CSV export),
the filter card (side / period / maps / source, mirrored into the URL), the summary
tiles (delta against the previous window of the same size, per-match sparkline), the
insights next to the best/worst card, the trend next to the distribution, one
breakdown at a time (map / side / weapon / distance / duel type) and the recent
matches (a row click opens the match). Every table is the app's own grid (ui/table.py,
columns in ui/tables.toml), never st.dataframe.

The trend, distribution and breakdown cards are @st.fragment blocks, so their own
switches redraw only that card; any FILTER change reruns the page and every block
rebuilds from the session state - the filters are the single source of truth.
Charts go through ui/charts.style_figure, so the app palette (theme/tokens.toml) rules
here too."""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import aggqueue
import core
import core.aggregate as agg
import shell
import state
import store
import theme
from ui.charts import PAL, style_figure
from ui.format import map_name

# ------------------------------------------------------------- the constants
_SIDES = ("All", "CT", "T")
_PERIODS = ("5", "10", "20", "all", "dates")
_KINDS_FILTER = ("competitive", "premier", "faceit", "manual")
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
# tile labels shorter than the metric's full name (the help keeps the full story)
_TILE_SHORT = {"aim_err": "dash_short_err", "duration": "dash_short_dur"}
_DIST_COLS = ("err", "dur", "spd", "d")

# the shareable view in plain query params; lists are comma-joined
_URL_KEYS = ("dfs", "dfp", "dfm", "dfk", "dfd", "dfme")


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


def _sync_url_filters() -> None:
    """Keep the Dashboard filters shareable (?dfs&dfp&dfm&dfk&dfd&dfme)."""
    want: dict[str, str | None] = {
        "dfs": st.session_state.get("dsh_side", "All"),
        "dfp": st.session_state.get("dsh_period", "all"),
        "dfm": ",".join(st.session_state.get("dsh_maps") or ()) or None,
        "dfk": ",".join(st.session_state.get("dsh_kinds") or ()) or None,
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
        if v and v not in ("all", "All"):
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
    last_n, d_from, d_to, _frames_obj,
):
    """The whole Dashboard's numbers under one filter set (cached on: the fingerprint,
    the player, the version and the filters - so a filter change recomputes once and
    every block reads the same numbers)."""
    v = agg.apply_view(
        _frames_obj, side=side, maps=maps, kinds=kinds, last_n=last_n,
        date_from=d_from, date_to=d_to,
    )
    s = agg.summarize(v)
    more = {
        "clutch": agg.clutches(v), "mk": agg.multikills(v), "form": agg.form(v),
        "records": agg.records(v),
    }
    return v, s, agg.insights(v, s), agg.best_worst(v), _sparks(v), more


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


# ------------------------------------------------------------ format helpers
def _fmt(mid: str, v) -> str:
    """A metric value with its unit ('1.24', '48%', '3.1°'); '—' when unknown."""
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "—"
    m = agg.METRICS.get(mid)
    if m is None:
        return f"{v:.0f}"
    return m["fmt"].format(float(v)) + m["unit"]


def _metric_label(mid: str, t) -> str:
    if mid == "n":
        return t("dash_matches")
    return t(agg.METRICS[mid]["label"])


def _kw_str(kw: dict, t) -> dict:
    """An insight's kwargs as display strings (translated maps / sides / bands,
    metric-formatted numbers)."""
    mid = kw.get("metric")
    out = dict(kw)
    if mid is not None:
        out["metric"] = _metric_label(mid, t)
        for k in ("cur", "prev"):
            if k in out:
                out[k] = _fmt(mid, out[k])
        if "delta" in out:
            d = float(out["delta"])
            out["delta"] = ("+" if d > 0 else "−") + _fmt(mid, abs(d))
    if "map" in out:
        out["map"] = map_name(str(out["map"])) or str(out["map"])
    if "band" in out:
        out["band"] = t(f"flt_dist_{out['band']}")
    if "weapon" in out:
        out["weapon"] = str(out["weapon"]).title()
    for k in ("kd", "rate"):
        if k in out and out[k] is not None and not pd.isna(out[k]):
            out[k] = f"{float(out[k]):.2f}" + ("%" if k == "rate" else "")
    return out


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

    filters = _filter_bar(t, frames)
    v, s, ins, bw, sparks, more = _view_data(
        fp, me_sid, agg.STATS_VERSION, filters["side"], filters["maps"],
        filters["kinds"], filters["last_n"], filters["d_from"], filters["d_to"],
        frames,
    )
    # the fragments read the view from the session state (they do not rerun the page)
    st.session_state["dsh_view"] = v
    shown = t("dash_shown", x=len(v.matches), y=v.n_selected or len(frames.matches))
    if 0 < len(v.matches) < 3:
        shown += " · " + t("dash_few", n=len(v.matches))
    filters["slot"].caption(shown)
    with csv_slot:
        _export_button(t, v, s)

    if not len(v.matches):
        st.info(t("dash_no_filters"), icon=":material/filter_alt_off:")
        _sync_url_filters()
        return

    _summary_block(t, s, sparks)
    c_fo, c_cl, c_mk = st.columns(3, gap="small")
    with c_fo:
        _form_block(t, more["form"], more["records"])
    with c_cl:
        _clutch_block(t, more["clutch"])
    with c_mk:
        _mk_block(t, more["mk"])
    c_ins, c_bw = st.columns([3, 2], gap="small")
    with c_ins:
        _insights_block(t, ins)
    with c_bw:
        _bw_block(t, bw)
    c_tr, c_di = st.columns([3, 2], gap="small")
    with c_tr:
        _trend_block()
    with c_di:
        _dist_block()
    _breakdown_block()
    _recent_block(t, v)
    _sync_url_filters()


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
    )


def _filter_bar(t, frames) -> dict:
    """The filter card: one wrapping row of controls and the "x of y matches" line.
    Every control holds its session key (dsh_*); a change reruns the page and every
    block rebuilds from the new session state."""
    maps = sorted({m for m in frames.matches["map"] if m}) if len(frames.matches) else []
    kinds = [k for k in _KINDS_FILTER if k in set(frames.matches["kind"])] if len(
        frames.matches
    ) else []
    if st.session_state.get("dsh_side") not in _SIDES:
        st.session_state["dsh_side"] = "All"
    if st.session_state.get("dsh_period") not in _PERIODS:
        st.session_state["dsh_period"] = "all"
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
                format_func=lambda v_: (
                    t("dash_p_last", n=int(v_)) if v_.isdigit() else t(f"dash_p_{v_}")
                ),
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
                maps,
                format_func=lambda m: map_name(m) or m,
                key="dsh_maps",
                placeholder=t("all"),
                persist_state="session",
            )
            if len(kinds) > 1 or st.session_state.get("dsh_kinds"):
                st.multiselect(
                    t("dash_kinds"),
                    kinds,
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
        slot = st.empty()
    rng = st.session_state.get("dsh_range")
    d_from = d_to = None
    if st.session_state.get("dsh_period") == "dates" and isinstance(rng, (tuple, list)):
        days = sorted(rng)[:2]
        if days:
            d_from, d_to = days[0], days[-1]
    period = st.session_state.get("dsh_period", "all")
    return {
        "side": st.session_state.get("dsh_side", "All"),
        "maps": tuple(st.session_state.get("dsh_maps") or ()),
        "kinds": tuple(st.session_state.get("dsh_kinds") or ()),
        "last_n": int(period) if period.isdigit() else None,
        "d_from": d_from,
        "d_to": d_to,
        "slot": slot,
    }


# ------------------------------------------------------------- summary block
def _tile(t, mid: str, s: dict, has_prev: bool, sparks: dict) -> None:
    m = agg.METRICS.get(mid)
    cur = s["cur"].get(mid) if m else s.get("n")
    prev = (s["prev"].get(mid) if m else None) if has_prev else None
    d = None
    if prev is not None and cur is not None and not pd.isna(prev) and not pd.isna(cur):
        d = float(cur) - float(prev)
    delta = None
    if d is not None and m is not None:
        delta = (
            ("+" if d > 0 else "−") + m["fmt"].format(abs(d)) + m["unit"]
            if abs(d) > 1e-9
            else 0
        )
    help_txt = (
        (t(m["help"]) + " " + t("dash_tile_help")) if m else t("dash_matches_help")
    )
    spark = sparks.get(mid)
    st.metric(
        t(_TILE_SHORT[mid]) if mid in _TILE_SHORT else _metric_label(mid, t),
        _fmt(mid, cur) if m else str(cur),
        delta=delta,
        delta_color="normal" if (m or {}).get("best", "high") == "high" else "inverse",
        delta_description=t("dash_vs_prev", n=s["n_prev"]) if delta is not None else None,
        help=help_txt,
        border=True,
        height="stretch",
        chart_data=spark if spark and len(spark) > 1 else None,
        # a won/lost match is 100 / 0: bars read better than a jagged line
        chart_type="bar" if mid == "win_rate" else "line",
    )


def _summary_block(t, s: dict, sparks: dict) -> None:
    """Bordered st.metric tiles in a grid: the value, the delta against the previous
    window of the same size (lower-is-better metrics invert its colour) and the
    per-match sparkline of the view."""
    has_prev = s["n_prev"] > 0
    for label, icon, mids in _TILE_GROUPS:
        st.markdown(f"{icon} **{t(label)}**")
        with st.grid(6, gap="small", min_column_width=120):
            for mid in mids:
                _tile(t, mid, s, has_prev, sparks)
    if not has_prev and s["n"]:
        st.caption(t("dash_no_prev"))


# ------------------------------------------------- form, clutches, multi-kills
_RES_BADGE = {"win": ("green", "dash_res_w"), "loss": ("red", "dash_res_l"),
              "tie": ("gray", "dash_res_t")}
_REC_FMT = {"rating": "{:.2f}", "kills": "{:.0f}", "adr": "{:.0f}", "kast": "{:.0f}%",
            "hs_pct": "{:.0f}%", "win_streak": "{:.0f}"}


def _form_block(t, form: dict, records: list) -> None:
    """The recent form (the last results as badges, W-L-T, the current streak) and the
    personal bests of the view, each with where and when."""
    with st.container(border=True, height="stretch"):
        st.markdown(f"**{t('dash_form')}**")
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
        if not records:
            return
        st.markdown(f"**{t('dash_records')}**")
        for r in records:
            val = _REC_FMT[r["id"]].format(r["value"])
            where = ""
            if r["map"] is not None:
                when = pd.to_datetime(r["played_at"]).strftime("%d.%m.%y")
                where = f" · {map_name(r['map']) or r['map']} · {when}"
            st.markdown(f"{t('dash_rec_' + r['id'])}: **{val}**{where}")


def _clutch_block(t, rows: pd.DataFrame) -> None:
    """1v1..1v5: attempts, wins and the win share (the app's table)."""
    from ui import schema

    with st.container(border=True, height="stretch"):
        st.markdown(f"**{t('dash_clutches')}**", help=t("dash_clutches_help"))
        att, won = int(rows["att"].sum()), int(rows["won"].sum())
        if not att:
            st.caption(t("dash_clutch_none"))
            return
        schema.table(
            "dash_clutch",
            {
                "dlabel": [f"1v{x}" for x in rows["x"]],
                "cwa": [f"{int(w)} / {int(a)}" for w, a in zip(rows["won"], rows["att"],
                                                                 strict=True)],
                "catt": _num_list(rows["att"]),
                "cpct": _num_list(rows["pct"]),
            },
            key="dsh_tbl_clutch",
        )
        st.caption(t("dash_clutch_total", won=won, att=att, pct=f"{100.0 * won / att:.0f}"))


def _mk_block(t, mk: dict) -> None:
    """The rounds with 1-5 kills: how many, and the share of all rounds played."""
    from ui import schema

    with st.container(border=True, height="stretch"):
        st.markdown(f"**{t('dash_mk')}**", help=t("dash_mk_help"))
        rounds = mk["rounds"]
        if not rounds:
            st.caption(t("dash_trend_empty"))
            return
        ks = list(range(1, 6))
        schema.table(
            "dash_mk",
            {
                "dlabel": [t("dash_ace") if k == 5 else f"{k}K" for k in ks],
                "mkn": [float(mk["k"][k]) for k in ks],
                "mkshare": [100.0 * mk["k"][k] / rounds for k in ks],
            },
            key="dsh_tbl_mk",
        )
        st.caption(t("dash_mk_rounds", n=rounds))


# ------------------------------------------------------------ insights block
def _insights_block(t, ins: list) -> None:
    """The automatic findings in one card: a coloured verdict line, the what-to-train
    line with its n; the below-threshold candidates gather greyed at the bottom
    (core.aggregate's rules)."""
    with st.container(border=True, height="stretch"):
        st.markdown(f"**{t('dash_insights')}**")
        if not ins:
            st.caption(t("dash_ins_none"))
            return
        lows = []
        for one in ins:
            kw = _kw_str(one["kw"], t)
            if one["low"]:
                lows.append(t(one["key"], **kw) + " " + t("dash_low_n", n=one["kw"].get("n")))
                continue
            good = bool(one.get("good"))
            icon = ":material/trending_up:" if good else ":material/trending_down:"
            st.markdown(f":{'green' if good else 'red'}[{icon}] {t(one['key'], **kw)}")
            # the literal prefix keeps the dash_hint_* family greppable (tests)
            suffix = "_good" if good else "_bad"
            hint = t("dash_hint_" + one["kind"] + suffix,
                     **_kw_str(one.get("hint_kw") or {}, t))
            st.caption(f"{t('dash_train')} {hint} · n={one['kw'].get('n')}")
        for line in lows:
            st.caption(f":material/hourglass_empty: {line}")


# -------------------------------------------------------- best / worst block
def _bw_badge(t, key: str, cell, good: bool) -> str:
    if cell is None:
        return ":gray-badge[—]"
    lab = cell["label"]
    if key == "map":
        lab = map_name(lab) or lab
    elif key == "weapon":
        lab = str(lab).title()
    n = t("dash_dist_n", n=cell["n"]) if key == "weapon" else t("dash_w_matches", n=cell["n"])
    color, icon = ("green", "arrow_upward") if good else ("red", "arrow_downward")
    return f":{color}-badge[:material/{icon}: {lab} · K/D {cell['value']:.2f} · {n}]"


def _bw_block(t, bw: dict) -> None:
    """Best and worst map, side and weapon by K/D, as one badge pair per row."""
    with st.container(border=True, height="stretch"):
        st.markdown(f"**{t('dash_bw')}**")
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
            st.markdown(
                _bw_badge(t, key, best, True) + " " + _bw_badge(t, key, worst, False)
            )
        st.caption(t("dash_bw_note", nm=agg.MIN_N_MATCHES, nd=agg.MIN_N_DUELS))


# --------------------------------------------------------------- trend block
@st.fragment
def _trend_block() -> None:
    """The per-match line: the value, its rolling mean and the window's min-max
    corridor. A fragment: the metric and window switches redraw only this card."""
    t = t_of
    view = st.session_state.get("dsh_view")
    with st.container(border=True, height="stretch"):
        mids = list(agg.METRICS)
        with st.container(horizontal=True, gap="small", vertical_alignment="center"):
            st.markdown(f"**{t('dash_trend')}**", width="content")
            st.space("stretch")
            st.selectbox(
                t("dash_trend_metric"),
                mids,
                format_func=lambda m: t(agg.METRICS[m]["label"]),
                index=mids.index("rating") if "rating" in mids else 0,
                key="dsh_trend_metric",
                label_visibility="collapsed",
                persist_state="session",
                width=220,
            )
            st.selectbox(
                t("dash_trend_window"),
                (3, 5, 10, 20),
                index=1,
                format_func=lambda w: t("dash_w_matches", n=w),
                key="dsh_trend_window",
                label_visibility="collapsed",
                persist_state="session",
                help=t("dash_trend_window"),
                width=150,
            )
        if view is None or not len(view.matches):
            st.caption(t("dash_trend_empty"))
            return
        mid = st.session_state.get("dsh_trend_metric", "rating")
        win = int(st.session_state.get("dsh_trend_window", 5))
        tr = agg.trend(view, mid, win)
        if not len(tr) or tr["value"].isna().all():
            st.caption(t("dash_trend_empty"))
            return
        st.plotly_chart(
            _trend_figure(t, tr, mid, win), width="stretch", key="dsh_trend_chart"
        )


def _trend_figure(t, tr: pd.DataFrame, mid: str, win: int) -> go.Figure:
    m = agg.METRICS[mid]
    label = t(m["label"])
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(  # the spread corridor of the window
            x=list(tr["i"]) + list(tr["i"])[::-1],
            y=list(tr["hi"]) + list(tr["lo"])[::-1],
            fill="toself",
            fillcolor=theme.hexa(PAL["ctx"], 0.15),
            line=dict(width=0),
            hoverinfo="skip",
            name=t("dash_trend_corridor", n=win),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=tr["i"], y=tr["roll"], mode="lines",
            line=dict(color=PAL["good"], width=2),
            name=t("dash_trend_line", n=win),
            hovertemplate=f"{t('dash_trend_line', n=win)}: %{{y:.2f}}<extra></extra>",
        )
    )
    show_text = len(tr) <= 15
    fig.add_trace(
        go.Scatter(
            x=tr["i"], y=tr["value"],
            mode="markers+text" if show_text else "markers",
            marker=dict(color=PAL["you"], size=8),
            text=[map_name(m_) or str(m_) for m_ in tr["map"]],
            textposition="top center",
            textfont=dict(size=10, color=PAL["ctx"]),
            name=t("dash_trend_pts"),
            customdata=list(zip(
                [map_name(m_) or str(m_) for m_ in tr["map"]], tr["date"], tr["result"],
                strict=True,
            )),
            hovertemplate=(
                "%{customdata[0]}<br>" + t("dash_trend_hover")
                + f"<br>{label}: %{{y:.2f}}{m['unit']}<extra></extra>"
            ),
        )
    )
    style_figure(
        fig, height=300,
        x_title=t("dash_trend_x"),
        y_title=label + (f", {m['unit']}" if m["unit"] else ""),
    )
    fig.update_xaxes(dtick=1 if len(tr) <= 20 else None)
    return fig


# --------------------------------------------------------- distribution block
_DIST_LABELS = {"err": "m_err", "dur": "m_dur", "spd": "m_speed", "d": "col_distance"}
_DIST_UNITS = {"err": "°", "dur": "s", "spd": "u/s", "d": "u"}


@st.fragment
def _dist_block() -> None:
    """The histogram of one duel-level metric: the median line, the mean dashed and
    the p25-p75 band; the numbers sit in the caption, not on the chart. A fragment:
    the metric switch redraws only this card."""
    t = t_of
    view = st.session_state.get("dsh_view")
    with st.container(border=True, height="stretch"):
        with st.container(horizontal=True, gap="small", vertical_alignment="center"):
            st.markdown(f"**{t('dash_dist')}**", width="content")
            st.space("stretch")
            st.selectbox(
                t("dash_dist_metric"),
                list(_DIST_COLS),
                format_func=lambda c: t(_DIST_LABELS[c]),
                key="dsh_dist_col",
                label_visibility="collapsed",
                persist_state="session",
                width=220,
            )
        if view is None or not len(view.duels):
            st.caption(t("dash_dist_empty"))
            return
        col = st.session_state.get("dsh_dist_col", "err")
        d = agg.distribution(view, col)
        if not d["n"]:
            st.caption(t("dash_dist_empty"))
            return
        unit = _DIST_UNITS[col]
        label = t(_DIST_LABELS[col])
        # a long tail squeezes the bulk into one bar: the bars stop at the 97th
        # percentile (the caption's numbers still cover every duel)
        hi = float(np.percentile(d["values"], 97))
        vals = [x for x in d["values"] if x <= hi] if hi > d["p75"] else d["values"]
        fig = go.Figure()
        fig.add_vrect(
            x0=d["p25"], x1=d["p75"], fillcolor=theme.hexa(PAL["good"], 0.12),
            line_width=0,
        )
        fig.add_trace(
            go.Histogram(
                x=vals, nbinsx=max(8, min(40, int(len(vals) ** 0.5) * 2)),
                marker=dict(color=theme.hexa(PAL["you"], 0.6),
                            line=dict(color=PAL["you"], width=1)),
                name=t("dash_dist_n", n=d["n"]),
                hovertemplate=f"%{{x:.1f}}{unit} · %{{y}}<extra></extra>",
                showlegend=False,
            )
        )
        fig.add_vline(x=d["median"], line=dict(color=PAL["good"], width=2))
        fig.add_vline(x=d["mean"], line=dict(color=PAL["ctx"], width=2, dash="dash"))
        style_figure(
            fig, height=300,
            x_title=f"{label}, {unit}", y_title=t("dash_dist_y"),
        )

        st.plotly_chart(fig, width="stretch", key="dsh_dist_chart")
        st.caption(
            t(
                "dash_dist_stats", n=d["n"], med=_f(d["median"]) + unit,
                mean=_f(d["mean"]) + unit, p25=_f(d["p25"]), p75=_f(d["p75"]) + unit,
            )
        )


def _f(v) -> str:
    return f"{v:.2f}" if v is not None and not pd.isna(v) else "—"


# ----------------------------------------------------------- breakdowns block
_BREAKS = ("map", "side", "weapon", "band", "type")


def _low_label(label: str, low: bool, t) -> str:
    return f"{label} · {t('dash_low_tag')}" if low else label


def _num_list(col) -> list:
    return [None if pd.isna(x) else float(x) for x in col]


def _break_rows(t, v, which: str):
    """(table id, rows, icons, note) of one breakdown, or None when it is empty."""
    from ui import icons

    if which == "map":
        rows = agg.by_map(v)
        if not len(rows):
            return None
        low = [int(n) < agg.MIN_N_MATCHES for n in rows["n"]]
        return "dash_maps", {
            "dlabel": [_low_label(map_name(m) or m, lo, t)
                       for m, lo in zip(rows["map"], low, strict=True)],
            "dmatches": _num_list(rows["n"]),
            "win_rate": _num_list(rows["win_rate"]),
            "rating": _num_list(rows["rating"]),
            "kdr": _num_list(rows["kd"]),
            "adr": _num_list(rows["adr"]),
            "kast": _num_list(rows["kast"]),
            "ct_round_win": _num_list(rows["ct_round_win"]),
            "t_round_win": _num_list(rows["t_round_win"]),
            "open_rate": _num_list(rows["open_win_pct"]),
            "low_raw": ["low" if lo else "" for lo in low],
        }, None, None
    if which == "side":
        rows = agg.by_side(v)
        if not len(rows):
            return None
        return "dash_sides", {
            "dlabel": list(rows["side"]),
            "side_raw": list(rows["side"]),
            "drounds": _num_list(rows["rounds"]),
            "round_win": _num_list(rows["round_win"]),
            "rating": _num_list(rows["rating"]),
            "kdr": _num_list(rows["kd"]),
            "adr": _num_list(rows["adr"]),
            "kast": _num_list(rows["kast"]),
            "clutch_wa": [
                f"{int(w)}/{int(a)}" if a else "—"
                for w, a in zip(rows["clutch_won"], rows["clutch_att"], strict=True)
            ],
            "clutch_sort": [
                w / a if a else None
                for w, a in zip(rows["clutch_won"], rows["clutch_att"], strict=True)
            ],
            "cs_pct": _num_list(rows["cs_pct"]),
            "open_rate": _num_list(rows["open_win_pct"]),
        }, None, None
    if which == "weapon":
        rows = agg.by_weapon(v)
        if not len(rows):
            return None
        low = [int(n) < agg.MIN_N_DUELS for n in rows["duels"]]
        vals, labels, icn = icons.weapon_cells(list(rows["weapon"]))
        return "dash_weapons", {
            "weapon": vals,
            "weapon_disp": [_low_label(lab, lo, t)
                            for lab, lo in zip(labels, low, strict=True)],
            "dduels": _num_list(rows["duels"]),
            "kdr": _num_list(rows["kd"]),
            "hs_kills": _num_list(rows["hs_pct"]),
            "dfirst": _num_list(rows["first_pct"]),
            "open_rate": _num_list(rows["open_win_pct"]),
            "accuracy": _num_list(rows["accuracy"]),
            "low_raw": ["low" if lo else "" for lo in low],
        }, icn, None
    if which == "band":
        rows = agg.by_band(v)
        if not len(rows):
            return None
        low = [int(n) < agg.MIN_N_DUELS for n in rows["duels"]]
        return "dash_bands", {
            "dlabel": [_low_label(t(f"flt_dist_{b}"), lo, t)
                       for b, lo in zip(rows["band"], low, strict=True)],
            "dduels": _num_list(rows["duels"]),
            "kdr": _num_list(rows["kd"]),
            "hs_kills": _num_list(rows["hs_pct"]),
            "open_rate": _num_list(rows["open_win_pct"]),
            "aim_err": _num_list(rows["err_med"]),
            "duration": _num_list(rows["dur_med"]),
            "low_raw": ["low" if lo else "" for lo in low],
        }, None, "dash_band_note"
    rows = agg.by_duel_type(v)
    low = [
        tp != "trades" and int(n) < agg.MIN_N_DUELS
        for tp, n in zip(rows["type"], rows["duels"], strict=True)
    ]
    return "dash_types", {
        "dlabel": [_low_label(t(f"dash_type_{tp}"), lo, t)
                   for tp, lo in zip(rows["type"], low, strict=True)],
        "dduels": _num_list(rows["duels"]),
        "kdr": _num_list(rows["kd"]),
        "hs_kills": _num_list(rows["hs_pct"]),
        "open_rate": _num_list(rows["open_win_pct"]),
        "dtraded": _num_list(rows["traded"]),
        "low_raw": ["low" if lo else "" for lo in low],
    }, None, "dash_type_note"


@st.fragment
def _breakdown_block() -> None:
    """One breakdown at a time (map / side / weapon / distance / duel type) in the app's
    own table: sortable, the rates graded by their norms, the counts as bars. A
    fragment: the switch redraws only this card."""
    t = t_of
    view = st.session_state.get("dsh_view")
    with st.container(border=True):
        with st.container(horizontal=True, gap="small", vertical_alignment="center"):
            st.markdown(f"**{t('dash_breakdowns')}**", width="content")
            st.space("stretch")
            if st.session_state.get("dsh_break") not in _BREAKS:
                st.session_state["dsh_break"] = "map"
            st.segmented_control(
                t("dash_breakdowns"),
                list(_BREAKS),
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
        from ui import schema

        schema.table(table_id, rows, key=f"dsh_tbl_{which}", icons=icn)
        if which != "side":
            st.caption(
                t("dash_break_note", tag=t("dash_low_tag"), nm=agg.MIN_N_MATCHES,
                  nd=agg.MIN_N_DUELS)
            )
        if note:
            st.caption(t(note))


# ------------------------------------------------------ recent matches block
def _recent_block(t, v) -> None:
    """The recent matches in the app's own table, newest first; a row click opens that
    match (the callback hands the id over, the next run switches the page)."""
    from ui import schema

    with st.container(border=True):
        st.markdown(f"**{t('dash_recent')}**")
        rows = v.matches.iloc[::-1].reset_index(drop=True)  # newest first
        # K/D the way the app counts it (deaths cap at 1 - a clean sheet is not a NaN)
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
            "mdate": [d.strftime("%d.%m.%y %H:%M") for d in dates],
            "date_sort": [-d.timestamp() for d in dates],
            "mscore": [_score(sc, r) for sc, r in zip(rows["score"], rows["result"],
                                                       strict=True)],
            "result_raw": [str(r or "") for r in rows["result"]],
            "kda": [
                f"{_i(k)} / {_i(d)} / {_i(a)}"
                for k, d, a in zip(rows["kills"], rows["deaths"], rows["assists"],
                                   strict=True)
            ],
            "kda_sort": _num_list(rows["kills"]),
            "rating": _num_list(rating),
            "adr": _num_list(rows["adr"]),
            "kast": _num_list(kast),
            "hs_kills": _num_list(rows["hs_pct"]),
            "aim_err": _num_list(rows["aim_err"]),
            "duration": _num_list(rows["duration"]),
            "demo_id": ids,
        }

        def _open(i: int) -> None:
            if 0 <= int(i) < len(ids):
                st.session_state["dsh_open_id"] = ids[int(i)]

        schema.table("dash_recent", cells, key="dsh_recent", on_click=_open, row_keys=ids)
        st.caption(t("dash_recent_note"))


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
