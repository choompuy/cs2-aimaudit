"""The Settings page: analysis sliders, accounts and the Steam helper, library and storage,
privacy and the about line."""

from __future__ import annotations

import functools
import os
import subprocess

import streamlit as st

import shell
import sources
import sources.http
import sources.steam
import store
import ui.format
from sources import model as sm
from views import _shared


def render(ctx) -> None:
    """Draw the Settings page."""
    t = ctx.t
    st.subheader(t("set_title"))
    _analysis(t)
    _accounts(t)
    _library(t)
    _privacy(t)


def _analysis(t) -> None:
    """The advanced tuning sliders."""
    with st.container(border=True):
        st.markdown(f"**{t('settings_box')}**")
        st.slider(
            t("thr_label"), 0, 250, 40, help=t("thr_help"), key="thr",
            persist_state="session",
        )
        st.slider(
            t("win_label"), 1.0, 6.0, 3.0, 0.5, help=t("win_help"), key="window_s",
            persist_state="session",
        )
        st.slider(
            t("safe_dist_label"),
            100,
            2000,
            500,
            50,
            help=t("safe_dist_help"),
            key="safe_dist",
            persist_state="session",
        )
        st.slider(
            t("strict_dist_label"),
            500,
            4000,
            1500,
            100,
            help=t("strict_dist_help"),
            key="strict_dist",
            persist_state="session",
        )
        st.button(
            t("reset_defaults"), on_click=_reset_analysis, key="btn_reset_set"
        )


def _reset_analysis() -> None:
    # pop, don't assign: a session value next to a widget default trips a warning
    for k in shell.ANALYSIS_DEFAULTS:
        st.session_state.pop(k, None)


def _accounts(t) -> None:
    """SteamID64, the replays folder, the share-code import and the Steam
    helper - everything account-related."""
    with st.container(border=True):
        st.markdown(f"**{t('set_accounts')}**")
        accounts = store.read_accounts()
        st.text_input(
            t("mt_steamid"),
            value=accounts.get("steam_id64") or "",
            key="mt_steamid",
            help=t("mt_steamid_hint"),
        )
        st.text_input(
            t("mt_replays"),
            value=accounts.get("replays_dir") or "",
            key="mt_replays",
            help=t("mt_replays_hint"),
        )
        _share_code(t)
        _helper(t)
        # save what the fields hold (a typed value persists on its rerun)
        _persist_accounts()


def _persist_accounts() -> dict:
    """Save what the account widgets hold, then return the live values."""
    accounts = store.read_accounts()
    updates = {}
    for field, key in (
        ("steam_id64", "mt_steamid"),
        ("replays_dir", "mt_replays"),
    ):
        v = st.session_state.get(key)
        if v is not None and v != accounts.get(field):
            updates[field] = v
    if updates:
        accounts.update(updates)
        accounts.setdefault("version", 1)
        store.write_accounts(accounts)
    return accounts


def _share_code(t) -> None:
    """The share-code field, its button and what the last try came to, right under
    them: added (which match, and where it is now), already there, or the error."""
    with st.container(horizontal=True, gap="small", vertical_alignment="bottom"):
        st.text_input(
            t("mt_share_code"), value="", key="mt_share_code", help=t("mt_share_hint"),
            placeholder="CSGO-xxxxx-xxxxx-xxxxx-xxxxx-xxxxx",
        )
        st.button(
            t("mt_share_add"), key="mt_share_add", on_click=_add_by_share_code, args=(t,),
            icon=":material/add:",
        )
    res = st.session_state.pop("mt_share_res", None)
    if res is not None:
        _share_result(t, res)


def _remember_code(code: str, rec, when: str) -> None:
    accounts = store.read_accounts()
    codes = [c for c in accounts.get("share_codes") or [] if c.get("match_id") != rec.match_id]
    codes.append(
        {"code": code, "match_id": rec.match_id, "map": rec.map_name or "", "date": when}
    )
    accounts["share_codes"] = codes
    accounts.setdefault("version", 1)
    store.write_accounts(accounts)


def _share_result(t, res) -> None:
    kind, msg = res
    if kind == "ok":
        with st.container(horizontal=True, gap="small", vertical_alignment="center"):
            st.success(msg, icon=":material/check_circle:")
            st.button(
                t("mt_share_open"), key="mt_share_open", icon=":material/arrow_forward:",
                on_click=shell.go_page, args=("matches",),
            )
    elif kind == "same":
        st.info(msg, icon=":material/info:")
    else:
        st.error(msg, icon=":material/error:")


def _add_by_share_code(t) -> None:
    """The button's callback: a callback may empty the field once the code is in."""
    code = (st.session_state.get("mt_share_code") or "").strip()
    if not code:
        st.session_state["mt_share_res"] = ("err", t("mt_share_empty"))
        return
    accounts = _persist_accounts()
    have = next(
        (c for c in accounts.get("share_codes") or [] if c.get("code", "") == code),
        None,
    )
    if have is not None and any(
        r.match_id == have.get("match_id") for r in sources.read_cache("steam")
    ):
        # no network for a code that is in already: say so
        name = " · ".join(
            x for x in (ui.format.map_name(have.get("map")) or have.get("map"), have.get("date")) if x
        )
        st.session_state["mt_share_code"] = ""
        st.session_state["mt_share_res"] = ("same", t("mt_share_have", name=name))
        return
    cfg = _shared.steam_cfg(accounts)
    try:
        rec = sources.steam.SteamProvider(
            cfg, transport=sources.http.HttpTransport()
        ).match_by_share_code(code)
    except sm.ProviderError as e:
        st.session_state["mt_share_res"] = ("err", _shared.error_text(t, (e.key, e.kw)))
        return
    old = sources.read_cache("steam")
    known = any(r.match_id == rec.match_id for r in old)
    records = [r for r in old if r.match_id != rec.match_id]
    records.insert(0, rec)
    sources.write_cache("steam", records)
    when = rec.played_at.astimezone().strftime("%d.%m.%Y") if rec.played_at else ""
    _remember_code(code, rec, when)
    name = " · ".join(
        x for x in (ui.format.map_name(rec.map_name) or rec.match_id, when) if x
    )
    st.session_state["mt_share_code"] = ""
    st.session_state["mt_share_res"] = (
        ("same", t("mt_share_same", name=name)) if known
        else ("ok", t("mt_share_done", name=name))
    )


def _helper(t) -> None:
    """The Steam helper (boiler-writter) install card."""
    if sources.steam.helper_installed():
        st.caption(t("mt_helper_installed_note", path=store.tools_dir()))
        return
    with st.container(border=True):
        st.markdown(f"**{t('mt_helper_title')}**")
        st.caption(t("mt_helper_what"))
        st.caption(
            t(
                "mt_helper_version",
                version=sources.steam.HELPER_VERSION,
                sha=sources.steam.HELPER_SHA256[:16] + "…",
            )
        )
        if st.button(t("mt_helper_install"), key="mt_helper_install", type="primary"):
            _install_helper(t)
        st.caption(t("mt_helper_side_note"))


def _install_helper(t) -> None:
    # no byte counts to show: a spinner, not a bar
    try:
        with st.spinner(t("mt_helper_installing")):
            sources.steam.install_helper(sources.http.HttpTransport())
    except sm.ProviderError as e:
        _shared.show_error(t, (e.key, e.kw))
        return
    st.toast(t("mt_helper_done"))


def _library(t) -> None:
    """The storage panel."""
    with st.container(border=True):
        st.markdown(f"**{t('lib_manage')}**")
        shell.library_panel(t, store.list_demos())


def _privacy(t) -> None:
    with st.container(border=True):
        st.markdown(f"**{t('set_privacy')}**")
        st.caption(t("set_privacy_text"))
        if os.environ.get("AIMAUDIT_OFFLINE"):
            st.caption(t("set_offline_on"))
        else:
            st.caption(t("set_offline_off"))
        st.caption(
            f"CS2-AimAudit · {_app_version()} · {t('footer_privacy')} · "
            f"[{t('footer_issues')}](https://github.com/choompuy/cs2-aimaudit/issues)"
        )


@functools.lru_cache(maxsize=1)
def _app_version() -> str:
    """Short commit of the running checkout ('dev' outside a repo)."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        )
        return out.stdout.strip() or "dev"
    except (OSError, subprocess.SubprocessError):
        # no git on PATH / not a repo / the call timed out: the line still renders
        return "dev"
