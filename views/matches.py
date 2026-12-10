"""The Matches page: every match of every source in one table. The network runs only on
explicit presses; opening the page reads local caches."""

from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, timedelta, timezone

import streamlit as st

import core
import downloads
import nativedialog
import shell
import state
import store
import sources
import sources.http
import sources.inbox
import sources.steam
from core.roundstats import rating1
from sources import model as sm
from ui.fmt import map_display
from views import _shared

_PERIODS = ("all", "7", "30", "90", "custom")
_RESULTS = ("all", "win", "loss", "tie")
# how many rows the table draws before the "Show more" button
PAGE_ROWS = 25


def _all_records() -> list[sm.MatchRecord]:
    """Every cached provider list (Steam today), newest first."""
    out: list[sm.MatchRecord] = []
    for p in sorted(store.read_matches_cache().get("providers") or {}):
        out.extend(sources.read_cache(p))
    return _sorted(out)


def _sorted(records: list[sm.MatchRecord]) -> list[sm.MatchRecord]:
    """By date, newest first; undated records keep to the end."""
    return sources.sorted_records(records)


# ------------------------------------------------------------- URL filters
def _load_url_filters() -> None:
    """Once per session: restore the list filters from a copied link."""
    if st.session_state.get("mflt_url_loaded"):
        return
    st.session_state["mflt_url_loaded"] = True
    q = st.query_params
    if q.get("fp") in _PERIODS:
        st.session_state["mflt_period"] = q["fp"]
    rng = _parse_range(q.get("fd"))
    if rng:
        st.session_state["mflt_range"] = rng
    if q.get("fres") in _RESULTS:
        st.session_state["mflt_result"] = q["fres"]
    for key, sk in (("fmap", "mflt_map"), ("fkind", "mflt_kind")):
        v = q.get(key)
        if v and v != "all":
            st.session_state[sk] = v


def _parse_range(raw) -> tuple[date, ...] | None:
    """'2026-11-01_2026-11-30' (?fd) -> the dates; None when it does not parse."""
    try:
        out = tuple(date.fromisoformat(p) for p in str(raw or "").split("_") if p)
    except ValueError:
        return None
    return out[:2] if out else None


def _sync_url_filters() -> None:
    """Keep the list filters shareable (?fp&fmap&fkind&fres)."""
    want = {
        "fp": st.session_state.get("mflt_period", "all"),
        "fmap": st.session_state.get("mflt_map", "all"),
        "fkind": st.session_state.get("mflt_kind", "all"),
        "fres": st.session_state.get("mflt_result", "all"),
    }
    rng = st.session_state.get("mflt_range")
    want["fd"] = (
        "_".join(d.isoformat() for d in rng)
        if want["fp"] == "custom" and isinstance(rng, (tuple, list)) and rng
        else None
    )
    for k, v in want.items():
        if v and v != "all":
            if st.query_params.get(k) != v:
                st.query_params[k] = v
        elif k in st.query_params:
            del st.query_params[k]


# -------------------------------------------------------------- demo adding
def _after_pick(paths, t) -> None:
    """Link the chosen files (a native dialog gave their real paths) and
    open the last one as the match."""
    if paths is None:
        state.PICK_ERR.set(t("lib_no_dialog"))
        return
    added, errs = [], []
    for p in paths:
        try:
            added.append(store.add_link(p))
        except (ValueError, OSError) as e:
            errs.append(str(e))
    if added:
        shell.go_match(added[-1]["id"])
        st.session_state["_added"] = (
            added[-1]["name"] if len(added) == 1 else t("lib_n_added", n=len(added))
        )
    if errs:
        state.PICK_ERR.set("  ".join(errs))


def _pick_file(t) -> None:
    _after_pick(
        nativedialog.pick_files(
            t("lib_pick_file"), t("lib_dialog_demos"), t("lib_dialog_all")
        ),
        t,
    )


def _add_match(t) -> None:
    """One button: the native file dialog links the demos by their path -
    nothing is copied (an upload would only duplicate the file)."""
    st.button(
        t("mt_add"),
        key="mt_add",
        on_click=_pick_file,
        args=(t,),
        help=t("lib_pick_help"),
        icon=":material/add_circle:",
        width="content",
    )


# ------------------------------------------------------------------ refresh
def _refresh(t) -> None:
    """
    Steam's game coordinator only gives the last 8 games, so a refresh ADDS to the
    list: the games of earlier refreshes stay (a fresh record replaces its old copy).
    The replays folder is read anew each time: a file gone from it leaves the list.
    """
    accounts = store.read_accounts()
    errs = {}
    cfg = _shared.steam_cfg(accounts)
    try:
        records = sources.list_matches("steam", cfg)
        known = {r.match_id for r in records}
        for rec in sources.inbox.replays_records(cfg.replays_dir):
            if rec.match_id not in known:
                records.append(rec)
                known.add(rec.match_id)
        records += [
            r
            for r in sources.read_cache("steam")
            if r.match_id not in known and r.demo != sm.DemoState.MANUAL
        ]
        sources.write_cache("steam", _sorted(records))
    except sm.ProviderError as e:
        errs["steam"] = (e.key, e.kw)
    st.session_state["mt_errs"] = errs


# ----------------------------------------------------------------- actions
def _open_match(demo_id: str) -> None:
    shell.go_match(demo_id)


def _import_cb(rec: sm.MatchRecord, path: str) -> None:
    try:
        entry = sources.import_local(rec, path)
    except (OSError, ValueError) as e:
        st.session_state["mt_import_err"] = str(e)
        return
    shell.go_match(entry["id"])


def _show_import_error(t) -> None:
    if "mt_import_err" in st.session_state:
        _shared.toast(t("lib_save_failed", err=st.session_state.pop("mt_import_err")))


def _analyze_entry(entry: dict, accounts: dict) -> None:
    """Parse a finished download and cache its summary for the resolved 'me'. Never raises:
    one broken demo must not stop a multi-download."""
    try:
        entry = store.get_demo(entry["id"]) or entry
        path = core.decompressed_demo(store.demo_path(entry), tag=entry["id"][:8])
        demo, _ = core.load_demo_cached(path)
        me_sid = core.matchstats.resolve_me(demo, entry, accounts)
        if me_sid is not None:
            core.matchstats.ensure(demo, entry, me_sid)
    except Exception:  # noqa: BLE001 - a broken demo is reported by open, not here
        pass


# ------------------------------------------------------------ download queue
def _fetch_one(rec, progress, cancel) -> dict:
    """One download, on the queue's thread (the accounts are read when it starts)."""
    cfg = _shared.steam_cfg(store.read_accounts())
    return sources.fetch_demo(rec, cfg, progress=progress, cancel=cancel)


def _analyze_one(entry: dict) -> None:
    _analyze_entry(entry, store.read_accounts())


def queue() -> downloads.DownloadQueue:
    """This browser session's download queue (made on first use)."""
    q = st.session_state.get("dl_queue")
    if q is None:
        q = downloads.DownloadQueue(_fetch_one, _analyze_one)
        st.session_state["dl_queue"] = q
    return q


def _job_of(row: core.MatchRow):
    """The row's queue job while it waits or runs (None otherwise)."""
    q = st.session_state.get("dl_queue")
    job = q.get(row.key) if q is not None else None
    return job if job is not None and job.state in downloads.ACTIVE else None


def _wants_download(row: core.MatchRow) -> bool:
    """A provider row whose demo can be fetched right now."""
    return (
        row.entry is None
        and row.rec is not None
        and not core.manual_demo_ready(row.rec)
        and row.rec.demo in (sm.DemoState.READY, sm.DemoState.EXPIRED)
    )


def action_of(t, row: core.MatchRow) -> str:
    """The Action cell: what a click on this row does."""
    job = _job_of(row)
    if job is not None:
        return t(f"mt_dl_{job.state}")
    if row.entry is not None:
        if row.missing:
            return t("act_locate")
        # the click opens the match, which computes the summary
        return t("mt_open") if row.stats else t("act_analyze")
    if row.rec is None:
        return "—"
    if core.manual_demo_ready(row.rec):
        return t("mt_import")
    if _wants_download(row):
        return t("mt_download")
    return "—"


def _row_action(t, row: core.MatchRow) -> None:
    """A row click: open the match when the demo is there, else the row's
    own action (an explicit press, so downloads may run)."""
    if row.entry is not None:
        if row.missing:
            shell.locate_demo(t, row.demo_id)  # a linked demo that moved
        else:
            _open_match(row.demo_id)
            st.rerun()  # the callback only set the state; show the match now
        return
    if row.rec is None:
        return
    if core.manual_demo_ready(row.rec):
        _import_cb(row.rec, str(row.rec.demo_ref))
        st.rerun()
        return
    if _wants_download(row):
        # into the queue: the download runs on its own thread, the page stays usable
        # and the row turns into "Open" once the demo is downloaded and analyzed
        if store.find_by_match(row.rec.provider, row.rec.match_id) is not None:
            st.toast(t("mt_dl_exists"))
            return
        if not queue().add(row.key, row.rec, _map_disp(row.map_name), _rel_date(row.played_at, t)):
            st.toast(t("mt_dl_in_queue"))


# ------------------------------------------------------------- row helpers
def _map_disp(name: str | None) -> str:
    """'de_mirage' -> 'Mirage'; unknown names stay as they are."""
    return map_display(name) or "—"


def _rel_date(when: datetime | None, t) -> str:
    if when is None:
        return "—"
    now = datetime.now().astimezone()
    w = when if when.tzinfo else when.replace(tzinfo=timezone.utc)
    d = now - w
    if d < timedelta(minutes=1):
        return t("rd_now")
    if d < timedelta(hours=1):
        return t("rd_min_ago", n=int(d.total_seconds() // 60))
    if d < timedelta(hours=24):
        return t("rd_h_ago", n=int(d.total_seconds() // 3600))
    if d < timedelta(hours=48):
        return t("rd_yesterday")
    return w.astimezone().strftime("%d.%m.%y")


def _score_disp(row: core.MatchRow, t) -> str:
    if row.score is None:
        return ""
    a, b = row.score
    letter = {
        "win": t("res_l_win"),
        "loss": t("res_l_loss"),
        "tie": t("res_l_tie"),
    }.get(row.result or "", "")
    return f"{a}:{b} {letter}".strip()


def _stat(row: core.MatchRow, key: str):
    return (row.stats or {}).get(key)


def _rating(row: core.MatchRow):
    """Rating 1.0 of the match from its cached round facts (None without them)."""
    s = row.stats or {}
    mk = s.get("mk")
    if s.get("kills") is None or s.get("died_rounds") is None or not mk:
        return None
    r = rating1(s["kills"], s["died_rounds"], s.get("rounds"), mk[1:6])
    return None if r is None else round(r, 2)


def _kast(row: core.MatchRow):
    """KAST % of the match (None without the round facts)."""
    s = row.stats or {}
    n, k = s.get("rounds"), s.get("kast_rounds")
    return round(k / n * 100, 1) if n and k is not None else None


def _kind_disp(kind: str, t) -> str:
    """The Source cell: the match pool (competitive / premier / faceit /
    manual upload) - a kind without its own string still reads sensibly."""
    key = f"kind_{kind}"
    label = t(key)
    return label if label != key else kind.capitalize()


# ------------------------------------------------------------------ filters
def _limit_reset() -> None:
    st.session_state["mt_limit"] = PAGE_ROWS


def _mflt_reset() -> None:
    for k, d in (
        ("mflt_period", "all"),
        ("mflt_map", "all"),
        ("mflt_kind", "all"),
        ("mflt_result", "all"),
    ):
        st.session_state[k] = d
    st.session_state.pop("mflt_range", None)
    _limit_reset()


def _keep(row: core.MatchRow, now: datetime) -> bool:
    period = st.session_state.get("mflt_period", "all")
    if period != "all":
        if row.played_at is None:
            return False
        w = (
            row.played_at
            if row.played_at.tzinfo
            else row.played_at.replace(tzinfo=timezone.utc)
        )
        if period == "custom":
            # the picker's dates are local days; one date picked so far: from it on
            rng = st.session_state.get("mflt_range") or ()
            day = w.astimezone(now.tzinfo).date()
            if len(rng) >= 1 and day < rng[0]:
                return False
            if len(rng) >= 2 and day > rng[1]:
                return False
        elif now - w > timedelta(days=int(period)):
            return False
    mp = st.session_state.get("mflt_map", "all")
    if mp != "all" and row.map_name != mp:
        return False
    res = st.session_state.get("mflt_result", "all")
    if res != "all" and row.result != res:
        return False
    kd = st.session_state.get("mflt_kind", "all")
    if kd != "all" and row.kind != kd:
        return False
    return True


def _range_input(t, rows: list[core.MatchRow], now: datetime) -> None:
    """The custom period: a date range, from the oldest game to today at first."""
    today = now.date()
    days = [r.played_at.astimezone(now.tzinfo).date() for r in rows if r.played_at]
    first = min(days, default=today)
    rng = st.session_state.get("mflt_range")
    if not isinstance(rng, (tuple, list)) or not rng:
        st.session_state["mflt_range"] = (first, today)
    st.date_input(
        t("mflt_range"),
        min_value=min(first, *(rng or (first,))),
        max_value=today,
        key="mflt_range",
        on_change=_limit_reset,
        format="DD.MM.YYYY",
    )


def _filters(t, rows: list[core.MatchRow], now: datetime) -> list[core.MatchRow]:
    maps = sorted({r.map_name for r in rows if r.map_name})
    present = {r.kind for r in rows}
    kinds = [k for k in core.KINDS if k in present]
    # a stale session / URL selection that this library does not have
    if st.session_state.get("mflt_map") not in ["all"] + maps:
        st.session_state["mflt_map"] = "all"
    if st.session_state.get("mflt_kind") not in ["all"] + kinds:
        st.session_state["mflt_kind"] = "all"
    if st.session_state.get("mflt_period") not in _PERIODS:
        st.session_state["mflt_period"] = "all"
    if st.session_state.get("mflt_result") not in _RESULTS:
        st.session_state["mflt_result"] = "all"
    with st.container(horizontal=True, gap="small", vertical_alignment="bottom"):
        st.segmented_control(
            t("mflt_period"),
            list(_PERIODS),
            format_func=lambda v: t(f"mflt_p_{v}"),
            key="mflt_period",
            on_change=_limit_reset,
            persist_state="session",
        )
        if st.session_state.get("mflt_period") == "custom":
            _range_input(t, rows, now)
        st.segmented_control(
            t("mflt_result"),
            list(_RESULTS),
            format_func=lambda v: t("all") if v == "all" else t(f"mt_result_{v}"),
            key="mflt_result",
            on_change=_limit_reset,
            persist_state="session",
        )
        st.selectbox(
            t("mflt_map"),
            ["all"] + maps,
            format_func=lambda m: t("all") if m == "all" else _map_disp(m),
            key="mflt_map",
            on_change=_limit_reset,
            persist_state="session",
        )
        st.selectbox(
            t("mflt_mode"),
            ["all"] + kinds,
            format_func=lambda k: t("all") if k == "all" else t(f"kind_{k}"),
            key="mflt_kind",
            on_change=_limit_reset,
            persist_state="session",
        )
        st.button(t("mflt_reset"), key="mflt_reset", on_click=_mflt_reset)
    return [r for r in rows if _keep(r, now)]


# ------------------------------------------------------------------- table
def _leaves(row: core.MatchRow) -> bool:
    """A click on this row opens a match (the page is left)."""
    if row.entry is not None:
        return not row.missing
    return row.rec is not None and core.manual_demo_ready(row.rec)


def _table(t, rows: list[core.MatchRow], empty: str = "") -> None:
    q = st.session_state.get("dl_queue")
    busy = q is not None and q.active()
    # the rows as drawn: a click names its row by position, and the list may change
    # under it (a queued download lands between the draw and the click)
    drawn = [r.key for r in rows]

    def _row_click(i: int) -> None:
        # a trigger callback runs before the script: render executes the action
        st.session_state["mt_action_row"] = int(i)
        if 0 <= int(i) < len(drawn):
            st.session_state["mt_action_key"] = drawn[int(i)]

    cells = {
        "mmap": [_map_disp(r.map_name) for r in rows],
        "mdate": [_rel_date(r.played_at, t) for r in rows],
        "mscore": [_score_disp(r, t) for r in rows],
        "result_raw": [r.result or "" for r in rows],
        "mkills": [_stat(r, "kills") for r in rows],
        "mdeaths": [_stat(r, "deaths") for r in rows],
        "rating": [_rating(r) for r in rows],
        "adr": [_stat(r, "adr") for r in rows],
        "kast": [_kast(r) for r in rows],
        "macc": [_stat(r, "accuracy") for r in rows],
        "msrc": [_kind_disp(r.kind, t) for r in rows],
        "src_raw": [r.kind for r in rows],
        "mact": [action_of(t, r) for r in rows],
        # a text column sorts ascending first: negative timestamps = newest first
        "date_sort": [-r.played_at.timestamp() if r.played_at else None for r in rows],
    }
    from ui import schema

    schema.table(
        "matches",
        cells,
        key="mt_grid",
        on_click=_row_click,
        empty=empty,
        row_keys=[r.key for r in rows],
        confirm=[t("dl_leave_warn") if busy and _leaves(r) else None for r in rows],
    )


def _start_card(t) -> None:
    """Nothing here yet: the same three-step card the empty library always
    showed (get a demo / add it / read the report)."""
    with st.container(border=True):
        st.subheader(t("start_title"))
        s1, s2, s3 = st.columns(3)
        s1.markdown(f"**1 · {t('start_1')}**")
        s1.caption(t("start_1_t"))
        s2.markdown(f"**2 · {t('start_2')}**")
        s2.caption(t("start_2_t"))
        s3.markdown(f"**3 · {t('start_3')}**")
        s3.caption(t("start_3_t"))
        st.caption(t("start_matches_hint"))
        with st.expander(t("demo_how_title")):
            st.markdown(t("demo_how"))


# ------------------------------------------------------------------- page
def _notices(t) -> None:
    """The one-shot notices a previous run left in session state: import
    errors, freed space, pick warnings, added/downloaded toasts."""
    _show_import_error(t)
    errs = st.session_state.pop("mt_errs", None) or {}
    if errs.get("steam") is not None:
        _shared.toast(_shared.error_text(t, errs["steam"]))
    if "_freed" in st.session_state:
        _shared.toast(
            t("lib_freed", size=store.human_size(st.session_state.pop("_freed"))),
            "success",
        )
    _pe = state.PICK_ERR.pop()
    if _pe is not None:
        _shared.toast(_pe, "warning")
    if "_added" in st.session_state:
        st.toast(t("lib_added", name=st.session_state.pop("_added")))
    q = st.session_state.get("dl_queue")
    for kind, job in q.pop_events() if q is not None else ():
        if kind == "done":
            _shared.toast(t("mt_dl_done", name=_job_name(job)), "success")
        else:
            msg = t("dl_q_failed", name=_job_name(job))
            if job.error:
                msg += " — " + _shared.error_text(t, job.error)
            _shared.toast(msg)


def _title_row(t) -> None:
    """The title row: heading, Refresh / setup and Add match on the right."""
    with st.container(horizontal=True, gap="small", vertical_alignment="center"):
        st.subheader(t("mt_title"))
        if not sources.steam.helper_installed():
            st.button(
                t("mt_configure"),
                key="mt_configure",
                icon=":material/settings:",
                on_click=shell.go_page,
                args=("settings",),
                width="content",
            )
        st.button(
            t("mt_refresh"),
            key="mt_refresh",
            icon=":material/refresh:",
            help=t("mt_refresh_help"),
            width="content",
        )
        _add_match(t)


# ------------------------------------------------------------ queue panel
# A dock at the bottom right of the window (theme/overrides.css, .st-key-dl_dock): it
# stays in sight however long the list is. Collapsed, its header says how far the
# queue is and a thin bar shows it; open, one row per match: the map, the date and
# the state, each in its own column.
def _job_name(job) -> str:
    return f"{job.label} · {job.note}" if job.note else job.label


def _job_frac(job) -> float:
    """How far one job is (0..1): the download is most of it, the analysis the rest."""
    if job.state == "downloading" and job.total:
        return 0.9 * min(1.0, job.done / job.total)
    if job.state == "analyzing":
        return 0.95
    return 1.0 if job.state in ("done", "error", "cancelled") else 0.0


def _job_state(t, job) -> tuple[str, str, str]:
    """(state class, state text, tooltip) of one row."""
    if job.state == "downloading":
        if job.total:
            pct = int(100 * min(1.0, job.done / job.total))
            size = f"{store.human_size(job.done)} / {store.human_size(job.total)}"
            return "run", f"{pct}% · {size}", t("mt_dl_downloading")
        return "run", store.human_size(job.done), t("mt_dl_downloading")
    if job.state == "analyzing":
        return "run", t("mt_dl_analyzing"), ""
    if job.state == "queued":
        return "wait", t("mt_dl_queued"), ""
    if job.state == "done":
        return "ok", t("dl_q_ready"), job.name
    if job.state == "cancelled":
        return "off", t("dl_q_cancelled"), ""
    return "bad", t("dl_q_error"), _shared.error_text(t, job.error) if job.error else ""


def _job_row(t, job) -> None:
    """One match of the dock: map, date and state in columns; a downloaded one has an
    Open button in the state's place (it leaves the page: the leave guard asks while
    the rest still downloads)."""
    cls, text, tip = _job_state(t, job)
    can_open = job.state == "done" and bool(job.demo_id)
    bar = ""
    if job.state in ("downloading", "analyzing"):
        bar = (
            f'<div class="aa-dl-bar"><i style="width:{100 * _job_frac(job):.1f}%">'
            "</i></div>"
        )
    state_cell = (
        "" if can_open
        else f'<span class="aa-dl-st" title="{html.escape(tip)}">{html.escape(text)}</span>'
    )
    key = re.sub(r"\W", "_", job.key)
    with st.container(
        horizontal=True, gap="small", vertical_alignment="center", key=f"dl_row_{key}"
    ):
        st.html(
            f'<div class="aa-dl-row aa-dl-{cls}{" aa-dl-open" if can_open else ""}">'
            f'<span class="aa-dl-map">{html.escape(job.label)}</span>'
            f'<span class="aa-dl-date">{html.escape(job.note)}</span>'
            f"{state_cell}{bar}</div>"
        )
        if can_open and st.button(
            t("dl_q_open"),
            key=f"dl_open_{key}",
            icon=":material/arrow_forward:",
            icon_position="right",
            type="tertiary",
        ):
            shell.go_match(job.demo_id)
            st.rerun(scope="app")


def _queue_body(t) -> None:
    q = st.session_state.get("dl_queue")
    if q is None:
        return
    q.touch()  # the page is still open: the queue keeps going (downloads.HEARTBEAT_S)
    # a job changed state: the table's Action cells need a full redraw
    if st.session_state.get("_dl_sig") != q.signature():
        st.rerun(scope="app")
    jobs = q.jobs()
    if not jobs:
        return
    active = q.active()
    total = len(jobs)
    waiting = sum(j.state in downloads.ACTIVE for j in jobs)
    ready = sum(j.state == "done" for j in jobs)
    failed = sum(j.state == "error" for j in jobs)
    frac = sum(_job_frac(j) for j in jobs) / total
    if active:
        head = t("dl_q_head", done=total - waiting, total=total)
    elif failed:
        head = t("dl_q_head_failed", ok=ready, bad=failed)
    else:
        head = t("dl_q_head_idle", n=ready)
    with st.container(key="dl_dock"):
        on = " on" if active else ""
        st.html(f'<div class="aa-dl-total{on}"><i style="width:{100 * frac:.1f}%"></i></div>')
        with st.expander(
            head,
            expanded=False,
            key="dl_q_exp",
            icon=":material/downloading:" if active else ":material/download_done:",
        ):
            if active:
                st.caption(t("dl_q_left"))
            with st.container(gap=None, key="dl_rows"):
                for job in jobs:
                    _job_row(t, job)
            if active:
                st.button(
                    t("dl_q_stop"),
                    key="dl_q_stop",
                    icon=":material/stop_circle:",
                    on_click=q.cancel,
                    width="stretch",
                )
            else:
                st.button(
                    t("dl_q_clear"),
                    key="dl_q_clear",
                    icon=":material/close:",
                    on_click=q.clear_finished,
                    width="stretch",
                )


# Two fragments over one body: while the queue works the panel redraws itself every
# second (the bars) without rerunning the page; idle, it waits for a click.
_queue_live = st.fragment(_queue_body, run_every=1.0)
_queue_idle = st.fragment(_queue_body)


def _queue_panel(t) -> None:
    """The download dock (bottom right), live while the queue works."""
    q = st.session_state.get("dl_queue")
    if q is None:
        return
    st.session_state["_dl_sig"] = q.signature()
    (_queue_live if q.active() else _queue_idle)(t)


# The leave guard: while the queue works, closing or reloading the tab asks first
# (the browser's own dialog: its text is the browser's), and so does a page link of
# the rail (a confirm with our text). The table asks on its own for the rows that
# open a match (ui/table.js, the "confirm" payload). Saying yes drops the flag, so
# the page left behind never asks twice; app.main stops the queue on that page.
_GUARD = """<script>
(() => {
  const w = window;
  w.__aaDl = { active: %(active)s, msg: %(msg)s };
  // a delete button's question, by its key (the st-key- class): the longest prefix wins
  w.__aaAsk = %(ask)s;
  if (w.__aaDlHooked) return;
  w.__aaDlHooked = true;
  w.addEventListener("beforeunload", (e) => {
    if (w.__aaDl.active) { e.preventDefault(); e.returnValue = ""; }
  });
  // deletes: the browser's own confirm(), no extra "Yes, delete" step on the page
  document.addEventListener("click", (e) => {
    if (!e.target.closest) return;
    const btn = e.target.closest("button");
    const box = btn && btn.closest('[class*="st-key-"]');
    if (!box) return;
    const key = [...box.classList].find((c) => c.startsWith("st-key-"));
    if (!key) return;
    const k = key.slice(7);
    let best = null;
    for (const p in w.__aaAsk) if (k.startsWith(p) && (!best || p.length > best.length)) best = p;
    if (best && !w.confirm(w.__aaAsk[best])) { e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);
  document.addEventListener("click", (e) => {
    if (!w.__aaDl.active || !e.target.closest) return;
    const a = e.target.closest('[data-testid="stSidebar"] a[href], [class*="st-key-dl_open_"] button');
    if (!a) return;
    if (!w.confirm(w.__aaDl.msg)) { e.preventDefault(); e.stopImmediatePropagation(); }
    else w.__aaDl.active = false;
  }, true);
})();
</script>"""


def leave_guard(t) -> None:
    """Draw the guard (app.main, in the sidebar: one place on every page): the leave
    warning while the queue works, and the browser's question before a delete."""
    q = st.session_state.get("dl_queue")
    active = q is not None and q.active()
    ask = {
        "del_": t("md_del_q"),
        "rm_": t("md_del_q_link"),
        "lib_remove_missing": t("md_del_q_link"),
        "mt_clear": t("mt_clear_q", n=len(store.list_demos())),
    }
    st.html(
        _GUARD
        % {
            "active": "true" if active else "false",
            "msg": json.dumps(t("dl_leave_warn")),
            "ask": json.dumps(ask, ensure_ascii=False),
        },
        unsafe_allow_javascript=True,
    )


def render(ctx) -> None:
    t = ctx.t
    _load_url_filters()
    accounts = store.read_accounts()
    if st.session_state.get("mt_refresh"):
        _refresh(t)
    _notices(t)
    _title_row(t)

    rows = core.build_rows(
        _all_records(), store.list_demos(), stats_of=core.matchstats.cached_stats
    )
    if not rows:
        # the same table chrome with its empty state, then the how-to card
        _table(t, [], empty=t("no_file"))
        _start_card(t)
        _queue_panel(t)
        _sync_url_filters()
        return

    now = datetime.now().astimezone()
    kept = _filters(t, rows, now)
    limit = st.session_state.get("mt_limit") or PAGE_ROWS
    page_rows = kept[:limit]
    st.caption(t("mflt_shown", x=len(page_rows), y=len(rows)))
    # before the table draws: a queued download already shows as "In queue"
    i = st.session_state.pop("mt_action_row", None)
    key = st.session_state.pop("mt_action_key", None)
    hit = next((r for r in rows if r.key == key), None) if key is not None else None
    if hit is None and i is not None and 0 <= i < len(page_rows):
        hit = page_rows[i]  # no key (a test sets the position alone)
    if hit is not None:
        _row_action(t, hit)
    _table(t, page_rows, empty=t("mflt_empty"))
    if len(kept) > len(page_rows):
        st.button(
            t("mt_more", n=len(kept) - len(page_rows)),
            key="mt_more",
            icon=":material/expand_more:",
            on_click=lambda: st.session_state.update(
                mt_limit=st.session_state.get("mt_limit", PAGE_ROWS) + PAGE_ROWS
            ),
        )
    _queue_panel(t)
    _sync_url_filters()
