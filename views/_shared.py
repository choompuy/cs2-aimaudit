"""Small helpers shared by the pages."""

from __future__ import annotations

import streamlit as st

from sources import model as sm


def steam_cfg(accounts: dict) -> sm.SteamConfig:
    return sm.SteamConfig(
        steam_id64=accounts.get("steam_id64") or "",
        replays_dir=accounts.get("replays_dir") or "",
    )


def error_text(t, e) -> str:
    """A (key, kwargs) ProviderError pair as text, falling back to the bare key when
    the stored kwargs do not fit the current locale."""
    key, kw = e
    try:
        return t(key, **kw)
    except (KeyError, ValueError, IndexError):
        return t(key)


def show_error(t, e) -> None:
    """Render a (key, kwargs) ProviderError pair in place."""
    if e is not None:
        st.error(error_text(t, e))


def toast(msg: str, kind: str = "error") -> None:
    """A one-shot notice as a toast: a box at the top of the page pushed the whole page
    down, and back up on the next click. Errors stay until closed."""
    icon = {
        "error": ":material/error:",
        "warning": ":material/warning:",
        "success": ":material/check_circle:",
    }.get(kind)
    st.toast(msg, icon=icon, duration="infinite" if kind == "error" else "long")
