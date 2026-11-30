"""Cached core calls and Ctx, the run state the shell fills and every view reads."""

from dataclasses import dataclass

import pandas as pd
import streamlit as st

import core

# the translator of the _say() progress labels, set once per run
t = None


def set_t(translator):
    """Remember the run's translator (called right after make_t)."""
    global t
    t = translator


_status = {"box": None}


def _say(step, **kw):
    """Progress updates from core.load_demo -> the loading bar (ui.loading)."""
    box = _status["box"]
    if box is None:
        return
    if step == "players":
        box.update(label=t("step_players"), value=0.1)
    elif step == "events":
        box.update(label=t("step_events"), value=0.25)
    elif step == "ticks":
        box.update(label=t("step_ticks", n=kw.get("n", 0)), value=0.45)


@st.cache_resource(show_spinner=False)
def get_demo(path: str, mtime: float) -> core.Demo:
    demo, _from_cache = core.load_demo_cached(path, progress=_say)
    return demo


@st.cache_data(show_spinner=False)
def get_round_replay(path: str, mtime: float, round_no: int):
    """Tick data of the WHOLE round for the 2D replay (ui/roundrep.py)."""
    return core.round_replay_data(get_demo(path, mtime), round_no)


@st.cache_data(show_spinner=False)
def get_round_outcomes(path: str, mtime: float) -> dict:
    """How every round ended (winner + reason; the demo's round_end, else
    read from the bomb events and the kills - core.round_outcomes)."""
    return core.round_outcomes(get_demo(path, mtime))


# keyed on the demo file and the thresholds
@st.cache_data(show_spinner=False)
def get_shots(path: str, mtime: float, thr: int, safe_dist: int, strict_dist: int):
    return core.add_stop_quality(
        core.add_risk(_base_shots(path, mtime).copy(), thr, safe_dist, strict_dist), thr
    )


@st.cache_resource(show_spinner=False)
def _base_shots(path: str, mtime: float):
    """core.shots_table once per demo (get_shots and get_hurts both need it). Shared, not
    copied: callers must not mutate it."""
    return core.shots_table(get_demo(path, mtime))


@st.cache_data(show_spinner=False)
def get_hurts(path: str, mtime: float):
    return core.hurts_table(get_demo(path, mtime), _base_shots(path, mtime))


@st.cache_data(show_spinner=False)
def get_duels(path: str, mtime: float, window_s: float):
    demo = get_demo(path, mtime)
    return core.build_duels(demo, window_s)


# ------------------------------------------------------------------- Ctx
@dataclass
class Ctx:
    """The run-shared state, grouped by the shell function that fills it."""

    prev_view = None  # (match, tab) the last run drew (app.main / app._match)
    drawn_match = None  # the match this run's match view drew (app._match)
    # sidebar(ctx)
    t = None  # the run's translator
    thr = None  # stop-quality threshold
    window_s = None  # duel window, seconds
    safe_dist = None  # close-range band
    strict_dist = None  # long-range band
    # open_demo(ctx)
    state = None  # persistent state.json dict
    status = None  # the loading bar (ui.loading.Loading) while a demo loads
    entry = None  # the library entry of the open demo
    demo = None  # core.Demo
    path = None  # unpacked demo path (cache key part)
    mtime = None  # its mtime (cache key part)
    shots = None  # unfiltered shots table
    hurts = None  # unfiltered hits (core.hurts_table)
    duels_all = None  # unfiltered duels table
    # context_bar(ctx)
    me = None  # the selected player sid
    name_of = None  # sid -> name
    # filters_ui.render(ctx)
    filters = None  # core.Filters built from the panel
    shots_f = None  # filtered frames
    duels_f = None
    hurts_f = None
    res_sel = None  # kill/death filter (duels pages)
    # match_shell(ctx)
    back_row = None  # the containers context_bar(ctx) adds to
    title_slot = None  # redrawn when the score becomes known
    tabs_row = None
    tab = None  # the active match tab (overview / shooting / ...)
    # page_metrics(ctx)
    summary = None
    my_duels = None
    openings = None
    impact = None


def _filters_key(f) -> tuple:
    """A stable, hashable picture of core.Filters (sets sorted) for the cache key."""
    return tuple(
        (k, tuple(sorted(v)) if isinstance(v, (set, frozenset)) else v)
        for k, v in sorted(vars(f).items())
    )


@st.cache_data(show_spinner=False, max_entries=64)
def _page_tables(
    path, mtime, thr, safe_dist, strict_dist, window_s, fkey, me, res_key,
    _demo, _duels_f, _shots_f, _hurts_f, _filters,
):
    """summary / my_duels / openings / impact. The frames (underscored: not hashed) are a
    pure function of the keyed arguments: the demo version, the thresholds, the filter
    and the player - so a click that changes none of them costs nothing."""
    demo, duels_f, shots_f, hurts_f, filters = _demo, _duels_f, _shots_f, _hurts_f, _filters
    res_sel = set(res_key)
    impact = core.impact_stats(demo, f=filters)
    summary = core.player_summary(
        demo, duels_f, shots_f, thr, safe_dist, strict_dist, hurts=hurts_f, f=filters
    )

    my_duels = core.duels_for(duels_f, me, filters.side) if len(duels_f) else pd.DataFrame()
    # the kill/death filter is per player: the Overview keeps both
    if res_sel and len(my_duels):
        my_duels = my_duels[my_duels["result"].isin(res_sel)]
    # follows the Side and Rounds filters like the K/D, not weapon / distance; the
    # openings table shows both teams and stays unfiltered
    openings = get_openings(path, mtime)
    return summary, my_duels, openings, impact


@st.cache_data(show_spinner=False)
def get_openings(path: str, mtime: float):
    """Both teams, unfiltered: depends on the demo only."""
    return core.openings_table(get_demo(path, mtime))


def page_metrics(ctx) -> None:
    """The per-run tables every page reads (cached: see _page_tables)."""
    summary, my_duels, openings, impact = _page_tables(
        ctx.path, ctx.mtime, ctx.thr, ctx.safe_dist, ctx.strict_dist, ctx.window_s,
        _filters_key(ctx.filters), ctx.me, tuple(sorted(ctx.res_sel or ())),
        ctx.demo, ctx.duels_f, ctx.shots_f, ctx.hurts_f, ctx.filters,
    )
    if ctx.status is not None:
        ctx.status.update(label=ctx.t("loaded"), state="complete")

    ctx.summary = summary
    ctx.my_duels = my_duels
    ctx.openings = openings
    ctx.impact = impact


# Shared, not copied (st.cache_resource): what these return is READ-ONLY for the
# callers. pandas copy-on-write keeps every derived frame (a slice, a filter) apart.
@st.cache_resource(show_spinner=False, max_entries=32)
def _filtered(path, mtime, thr, safe_dist, strict_dist, window_s, fkey,
              _shots, _duels, _hurts, _filters):
    """core.apply_filters once per demo version, thresholds and filter: the frames
    (underscored: not hashed) are a pure function of the keyed arguments."""
    return core.apply_filters(_shots, _duels, _hurts, _filters)


def filtered(ctx, filters):
    """(shots_f, duels_f, hurts_f) of ctx's frames under `filters` (cached, read-only)."""
    return _filtered(
        ctx.path, ctx.mtime, ctx.thr, ctx.safe_dist, ctx.strict_dist, ctx.window_s,
        _filters_key(filters), ctx.shots, ctx.duels_all, ctx.hurts, filters,
    )


def view_key(ctx) -> tuple:
    """Everything the page frames (ctx.shots_f, my_duels, impact, ...) are a function of:
    the demo version, the thresholds, the filter, the result pick and the player."""
    return (
        ctx.path, ctx.mtime, ctx.thr, ctx.safe_dist, ctx.strict_dist, ctx.window_s,
        _filters_key(ctx.filters), tuple(sorted(ctx.res_sel or ())), ctx.me,
    )


@st.cache_resource(show_spinner=False, max_entries=64)
def _memo(name, key, extra, _fn, _ctx):
    return _fn(_ctx)


def memo(ctx, name: str, fn, *extra):
    """fn(ctx), computed once per view_key(ctx) + `extra` (hashable: whatever else fn
    reads, e.g. the picked weapons or the language). `name` tells the callers apart.
    Shared, not copied: the result is READ-ONLY."""
    return _memo(name, view_key(ctx), extra, fn, ctx)
